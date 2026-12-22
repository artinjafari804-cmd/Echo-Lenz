import base64,io,os,sys,unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

stream=io.BytesIO();Image.new('RGB',(16,16),'blue').save(stream,'PNG')
encoded=base64.b64encode(stream.getvalue()).decode()
image='data:image/png;base64,'+encoded

class Response:
    ok=True
    def json(self):
        return {'candidates':[{'content':{'parts':[{'inlineData':{'mimeType':'image/png','data':encoded}}]}}]}

class DirectGeminiTests(unittest.TestCase):
    def test_direct_google_request_contains_both_references(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test','GEMINI_IMAGE_MODEL':'gemini-test-image'}),patch.object(server.gemini_images.requests,'post',return_value=Response()) as post:
            result=server.gemini_images.generate('Compose',[image,image])
        self.assertIn('generativelanguage.googleapis.com',post.call_args.args[0])
        self.assertEqual(len(post.call_args.kwargs['json']['contents'][0]['parts']),3)
        self.assertEqual(result['image'],image)
        self.assertEqual(result['provider'],'gemini')

    def test_gemini_routing_does_not_require_pollinations(self):
        with patch.dict(os.environ,{'COMPOSE_PROVIDER':'gemini','POLLINATIONS_API_KEY':''}),patch.object(server.gemini_images,'generate',return_value={'image':image,'provider':'gemini'}) as generate,patch.object(server.pollinations_images,'generate') as other:
            result=server.compose_image({'images':[image,image],'prompt':'Put the car above the house'})
        generate.assert_called_once()
        other.assert_not_called()
        self.assertEqual(result['intent'],'scene')

    def test_image_model_must_be_explicitly_configured(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test','GEMINI_IMAGE_MODEL':''}),patch.object(server.gemini_images.requests,'post') as post:
            with self.assertRaisesRegex(ValueError,'gemini_image_model_unconfigured'):
                server.gemini_images.generate('Compose',[image,image])
        post.assert_not_called()

    def test_face_edit_can_use_google_with_the_original_photo(self):
        traits={'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'curly','hairColor':'#5b342b'}
        with patch.dict(os.environ,{'FACE_PROVIDER':'gemini','POLLINATIONS_API_KEY':''}),patch.object(server.gemini_images,'generate',return_value={'image':image,'provider':'gemini'}) as generate,patch.object(server.pollinations_images,'generate') as other:
            server.face_portrait({'features':traits,'image':image})
        self.assertEqual(generate.call_args.args[1],[image])
        self.assertIn('Edit the supplied photographic portrait',generate.call_args.args[0])
        other.assert_not_called()

    def test_text_only_reply_is_not_reported_as_an_image(self):
        class TextResponse:
            ok=True
            def json(self):return {'candidates':[{'content':{'parts':[{'text':'No image'}]}}]}
        with patch.dict(os.environ,{'GEMINI_API_KEY':'test','GEMINI_IMAGE_MODEL':'gemini-test-image'}),patch.object(server.gemini_images.requests,'post',return_value=TextResponse()):
            with self.assertRaisesRegex(ValueError,'gemini_no_image_returned'):
                server.gemini_images.generate('Compose',[image,image])

if __name__=='__main__':unittest.main()
