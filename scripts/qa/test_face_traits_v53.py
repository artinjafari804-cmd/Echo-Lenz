import sys, unittest, io
from PIL import Image
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'models'))
import face_traits as ft
FEATURES={'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'long','hairColor':'#211b29'}
def photo(urls):
 image=Image.new('RGB',(16,16),'red' if urls[0].endswith('0') else 'blue');out=io.BytesIO();image.save(out,'JPEG');return out.getvalue()
def observation(**changes):
 data={'id':0,'single_adult_face':True,'skin':'light','matches':{k:True for k in FEATURES if k!='skin'}};data.update(changes);return data
class FaceTraitTests(unittest.TestCase):
 def setUp(self):ft._CACHE.clear()
 def test_different_or_unclear_skin_never_passes(self):
  for tone in ['tan','brown','deep','unknown',None]:self.assertIsNone(ft.decision(observation(skin=tone),FEATURES))
 def test_visible_contradiction_rejects(self):
  for key in FEATURES:
   if key!='skin':self.assertIsNone(ft.decision(observation(matches={**observation()['matches'],key:False}),FEATURES))
 def test_uncertain_detail_is_not_fabricated(self):
  checked=ft.decision(observation(matches={**observation()['matches'],'nose':None}),FEATURES)
  self.assertEqual(checked['confirmed_count'],8);self.assertEqual(checked['uncertain'],['nose']);self.assertAlmostEqual(checked['index'],88.9)
 def test_blurry_or_group_does_not_pass(self):
  self.assertIsNone(ft.decision(observation(single_adult_face=False),FEATURES))
  self.assertIsNone(ft.decision(observation(matches={}),FEATURES))
 def test_invalid_features_rejected(self):
  for change in [{'skin':[]},{'skin':'any'},{'nose':None}]:
   with self.assertRaises(ValueError):ft.validate({**FEATURES,**change})
 def test_filter_preserves_only_verified_candidates(self):
  rows=[{'title':'matching','media_url':'https://example.com/0'},{'title':'different skin','media_url':'https://example.com/1'}]
  def verifier(images,features):return [observation(id=index,skin='light' if index==0 else 'deep') for index,raw in images]
  result,meta=ft.filter_rows(rows,FEATURES,photo,verifier)
  self.assertEqual([r['title'] for r in result],['matching']);self.assertTrue(meta['strict_skin']);self.assertTrue(result[0]['thumbnail_url'].startswith('data:image/jpeg;base64,'));self.assertEqual(result[0]['media_url'],result[0]['thumbnail_url'])
 def test_failed_verification_has_no_unchecked_fallback(self):
  def failure(*args):raise RuntimeError('unavailable')
  with self.assertRaisesRegex(ValueError,'face_filter_unavailable'):ft.filter_rows([{'media_url':'https://example.com/a'}],FEATURES,photo,failure)
if __name__=='__main__':unittest.main()
