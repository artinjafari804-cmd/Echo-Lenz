import sys,unittest,base64,io
from pathlib import Path
from unittest.mock import patch
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server

features={'gender':'woman','face':'oval','skin':'#f3c4a4','eyes':'almond','brows':'soft','nose':'small','mouth':'soft','hair':'curly','hairColor':'#5b342b','eyeColor':'green','hairTexture':'curly','expression':'gentle smile'}
out=io.BytesIO();Image.new('RGB',(16,16),'blue').save(out,'PNG')
photo='data:image/png;base64,'+base64.b64encode(out.getvalue()).decode()

class PhotoAndChatTests(unittest.TestCase):
 def test_existing_photo_is_sent_for_editing_with_selected_traits(self):
  with patch.dict(server.os.environ,{'POLLINATIONS_API_KEY':'test'}),patch.object(server.pollinations_images,'generate',return_value={'image':photo}) as generate:
   server.face_portrait({'features':features,'image':photo})
  self.assertEqual(generate.call_args.args[1],[photo])
  self.assertIn('Edit the supplied photographic portrait',generate.call_args.args[0])
  self.assertIn('ringlets',generate.call_args.args[0])
  self.assertIn('eyeColor = green',generate.call_args.args[0])

 def test_initial_generation_also_uses_photo_reference(self):
  with patch.dict(server.os.environ,{'POLLINATIONS_API_KEY':'test'}),patch.object(server.pollinations_images,'generate',return_value={'image':photo}) as generate:
   server.face_portrait({'features':features})
  self.assertTrue(generate.call_args.args[1][0].startswith('data:image/jpeg;base64,'))

 def test_cloudflare_takes_priority_over_pollinations(self):
  class Response:
   def raise_for_status(self):pass
   def json(self):return {'success':True,'result':{'response':'Cloudflare answer'}}
  with patch.object(server,'cloudflare_token',return_value='test'),patch.dict(server.os.environ,{'CLOUDFLARE_ACCOUNT_ID':'a'*32,'CLOUDFLARE_AI_MODEL':'@cf/meta/llama-3.1-8b-instruct-fp8','POLLINATIONS_API_KEY':'test'}),patch.object(server.requests,'post',return_value=Response()),patch.object(server.pollinations_vision,'chat') as pollinations:
   result=server.chat({'message':'Hello'})
  self.assertEqual(result['provider'],'cloudflare')
  pollinations.assert_not_called()

if __name__=='__main__':unittest.main()
