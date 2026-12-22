import sys
import io
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import server
from PIL import Image

ft = server.face_traits
BASE = {'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'long','hairColor':'#211b29'}


class DetailSearchTests(unittest.TestCase):
    def setUp(self):
        server._WEB_SEARCH_CACHE.clear()

    def test_optional_fields_preserve_old_requests(self):
        self.assertEqual(ft.validate(BASE), BASE)
        self.assertEqual(ft.validate({**BASE,'eyeColor':'any'}), BASE)
        with self.assertRaises(ValueError):
            ft.validate({**BASE,'eyeColor':'not-a-color'})

    def test_conflicting_requests_are_rejected(self):
        for changes in ({'mouth':'smile','expression':'neutral'},{'hair':'curly','hairTexture':'straight'}):
            with self.assertRaises(ValueError):
                ft.validate({**BASE,**changes})
        self.assertEqual(ft.validate({**BASE,'mouth':'full','expression':'gentle smile'})['mouth'],'full')

    def test_duplicate_ids_and_non_boolean_decisions_are_not_accepted(self):
        good={'id':8,'single_adult_face':True,'skin':'light','matches':{key:True for key in BASE if key!='skin'}}
        malformed={**good,'id':9,'matches':{**good['matches'],'eyes':'true'}}
        entries=[good,{**good,'id':8},malformed,{**good,'id':10}]
        cleaned=ft.checked_observations(entries,BASE,[8,9,10])
        self.assertEqual([entry['id'] for entry in cleaned],[10])
        self.assertEqual(ft.checked_observations([{**good,'id':True}],BASE,[1]),[])

    def test_missing_details_remain_unknown_and_wrong_image_ids_are_removed(self):
        features={**BASE,'eyeColor':'green'}
        observation={'id':3,'single_adult_face':True,'skin':'light','matches':{key:True for key in BASE if key!='skin'}}
        result=ft.checked_observations([observation,{**observation,'id':99}],features,[3])
        self.assertEqual(len(result),1)
        self.assertIsNone(result[0]['matches']['eyeColor'])
        self.assertIsNone(ft.decision(result[0],features))

    def test_details_are_checked_without_inventing_evidence(self):
        features = {**BASE,'eyeColor':'green','hairTexture':'wavy','expression':'neutral'}
        observation = {'single_adult_face':True,'skin':'light','matches':{k:True for k in BASE if k!='skin'}}
        self.assertIsNone(ft.decision(observation, features))
        observation['matches'].update(eyeColor=True,hairTexture=True,expression=True)
        result = ft.decision(observation, features)
        self.assertEqual(result['trait_count'],12)
        self.assertEqual(result['uncertain'],[])
        observation['matches']['eyeColor'] = False
        self.assertIsNone(ft.decision(observation, features))

    def test_queries_include_details_and_complementary_core(self):
        precise, core = ft.search_queries({**BASE,'eyeColor':'green','hairTexture':'wavy'})
        self.assertIn('green eyes', precise)
        self.assertIn('wavy hair texture', precise)
        self.assertNotIn('green eyes', core)

    def test_search_merges_queries_and_keeps_verified_only(self):
        a={'title':'a','media_url':'https://example.com/a'}
        b={'title':'b','media_url':'https://example.com/b'}
        c={'title':'c','media_url':'https://example.com/c'}
        with patch.object(server,'_internet_text_results',side_effect=[([a,b],'searchapi',None),([a,c],'searchapi',None)]), patch.object(server,'_visual_module'), patch.object(ft,'filter_rows',return_value=([c],{'applied':True})) as verify:
            result=server.internet_text_search({'query':'portrait','provider':'searchapi','face_features':BASE})
        candidates=verify.call_args.args[0]
        self.assertEqual(len(candidates),3)
        self.assertEqual(result['results'],[c])
        self.assertEqual(result['face_filter']['query_variants'],2)

    def test_cache_reuses_results_without_mutation_and_expires(self):
        with patch.object(server,'google_images_with_fallback',return_value=([{}],'searchapi')) as fetch, patch.object(server,'public_result_rows',return_value=[{'title':'original'}]), patch.object(server.time,'monotonic',return_value=100):
            rows,_,_=server._internet_text_results('Blue car','searchapi',6)
            rows[0]['title']='changed'
            self.assertEqual(server._internet_text_results('blue  car','searchapi',6)[0][0]['title'],'original')
            self.assertEqual(fetch.call_count,1)
        with patch.object(server.time,'monotonic',return_value=281), patch.object(server,'google_images_with_fallback',return_value=([{}],'searchapi')) as fetch, patch.object(server,'public_result_rows',return_value=[{'title':'fresh'}]):
            self.assertEqual(server._internet_text_results('blue car','searchapi',6)[0][0]['title'],'fresh')
            fetch.assert_called_once()

    def test_generation_receives_new_traits(self):
        with patch.object(server.pollinations_images,'generate',return_value={'image':'test'}) as generate, patch.dict(server.os.environ,{'POLLINATIONS_API_KEY':'test'}):
            server.face_portrait({'features':{**BASE,'eyeColor':'green','expression':'neutral'}})
        self.assertIn('iris color: green',generate.call_args.args[0])
        self.assertIn('facial expression: neutral',generate.call_args.args[0])
        self.assertEqual(len(generate.call_args.args),1,'A fixed demo photograph must not override selected traits')

    def test_failed_batch_does_not_discard_verified_other_batch(self):
        ft._CACHE.clear()
        rows=[{'media_url':'https://example.com/'+str(i)} for i in range(8)]
        def download(urls):
            out=io.BytesIO()
            Image.new('RGB',(32,32),(int(urls[0].rsplit('/',1)[1])*25,40,80)).save(out,'JPEG')
            return out.getvalue()
        def verify(images,features):
            if images[0][0]>=4:
                raise RuntimeError('one batch offline')
            return [{'id':index,'single_adult_face':True,'skin':'light','matches':{k:True for k in BASE if k!='skin'}} for index,_ in images]
        rows,meta=ft.filter_rows(rows,BASE,download,verify)
        self.assertEqual(len(rows),4)
        self.assertEqual(meta['tested'],4)
        self.assertEqual(meta['unverified'],4)

    def test_vision_credit_error_is_preserved_for_interface(self):
        ft._CACHE.clear()
        out=io.BytesIO()
        Image.new('RGB',(32,32),'red').save(out,'JPEG')
        response=server.requests.Response()
        response.status_code=402
        def unavailable(*args):
            raise server.requests.HTTPError(response=response)
        with self.assertRaisesRegex(ValueError,'face_filter_credit'):
            ft.filter_rows([{'media_url':'https://example.com/photo'}],BASE,lambda urls:out.getvalue(),unavailable)
        with patch.object(server,'_internet_text_results',return_value=([{'media_url':'https://example.com/photo'}],'searchapi',None)), patch.object(server,'_visual_module'), patch.object(ft,'filter_rows',side_effect=ValueError('face_filter_credit')):
            result=server.internet_text_search({'query':'portrait','face_features':BASE})
        self.assertEqual(result['error'],'face_filter_credit')
        self.assertEqual(result['results'],[])

    def test_repeat_search_reuses_photo_and_verification_but_new_key_rechecks(self):
        ft._CACHE.clear()
        ft._PHOTO_CACHE.clear()
        out=io.BytesIO()
        Image.new('RGB',(32,32),'green').save(out,'JPEG')
        observation={'id':0,'single_adult_face':True,'skin':'light','matches':{key:True for key in BASE if key!='skin'}}
        with patch.object(ft,'verify',return_value=[observation]) as verify, patch.dict(ft.os.environ,{'POLLINATIONS_API_KEY':'first'}):
            from unittest.mock import Mock
            download=Mock(return_value=out.getvalue())
            for _ in range(2):
                result,_=ft.filter_rows([{'media_url':'https://example.com/repeated'}],BASE,download)
                self.assertEqual(len(result),1)
            self.assertEqual(verify.call_count,1)
            self.assertEqual(download.call_count,1)
            with patch.dict(ft.os.environ,{'POLLINATIONS_API_KEY':'replacement'}):
                ft.filter_rows([{'media_url':'https://example.com/repeated'}],BASE,download)
            self.assertEqual(verify.call_count,2)
            self.assertEqual(download.call_count,1)


if __name__ == '__main__':
    unittest.main()
