import sys,unittest,base64,io,os
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

stream=io.BytesIO()
Image.new('RGB',(16,16),'blue').save(stream,'PNG')
encoded=base64.b64encode(stream.getvalue()).decode()
image='data:image/png;base64,'+encoded

class RoutingTests(unittest.TestCase):
 def test_blend_uses_dedicated_model_and_both_references(self):
  with patch.dict(os.environ,{'POLLINATIONS_API_KEY':'test','POLLINATIONS_COMPOSE_MODEL':'microsoft/mai-image-2.7-flash'}),patch.object(server.pollinations_images,'generate',return_value={'image':image}) as generate:
   result=server.compose_image({'images':[image,image],'prompt':'Put the car above the house'})
  self.assertEqual(generate.call_args.kwargs['model'],'microsoft/mai-image-2.7-flash')
  self.assertEqual(generate.call_args.args[1],[image,image])
  self.assertEqual(result['intent'],'scene')

 def test_bridge_passes_model_and_references_to_provider(self):
  class Response:
   ok=True
   def json(self):return {'data':[{'b64_json':encoded}]}
  with patch.dict(os.environ,{'POLLINATIONS_API_KEY':'test','POLLINATIONS_IMAGE_MODEL':'original-model'}),patch.object(server.pollinations_images.requests,'post',return_value=Response()) as post:
   result=server.pollinations_images.generate('Compose',[image,image],model='microsoft/mai-image-2.7-flash')
  body=post.call_args.kwargs['json']
  self.assertEqual(body['model'],'microsoft/mai-image-2.7-flash')
  self.assertEqual(body['image'],[image,image])
  self.assertEqual(result['model'],body['model'])

 def test_other_image_generation_keeps_original_model(self):
  class Response:
   ok=True
   def json(self):return {'data':[{'b64_json':encoded}]}
  with patch.dict(os.environ,{'POLLINATIONS_API_KEY':'test','POLLINATIONS_IMAGE_MODEL':'original-model'}),patch.object(server.pollinations_images.requests,'post',return_value=Response()) as post:
   server.pollinations_images.generate('Portrait',[image])
  self.assertEqual(post.call_args.kwargs['json']['model'],'original-model')

if __name__=='__main__':unittest.main()
