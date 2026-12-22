import sys,base64,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'scripts'));import server
IMAGE='data:image/jpeg;base64,'+base64.b64encode(b'jpeg-test-bytes').decode()
PAYLOAD={'image':IMAGE,'mode':'full','provider':'searchapi','consent':True}
class SearchRecoveryTests(unittest.TestCase):
 def setUp(self):server._UPLOAD_RETRY_AT=0
 def test_upload_failure_recovers_and_is_not_retried_immediately(self):
  with patch.object(server.model,'upload_image',side_effect=RuntimeError('upload_failed')) as upload,patch.object(server,'description_search',return_value=([{'title':'fish'}],'searchapi')) as fallback,patch.object(server.model,'collect_photos',return_value=[]):
   for _ in range(2):self.assertEqual(server.search(PAYLOAD)['search_method'],'related_topic')
   self.assertEqual(upload.call_count,1);self.assertEqual(fallback.call_count,2)
 def test_lens_failure_deletes_upload_before_fallback(self):
  with patch.object(server.model,'upload_image',return_value='https://example.com/image'),patch.object(server,'visual_matches_with_fallback',side_effect=ValueError('no_visual_matches')),patch.object(server.model,'delete_uploaded_image') as delete,patch.object(server,'description_search',return_value=([],'searchapi')),patch.object(server.model,'collect_photos',return_value=[]):
   self.assertEqual(server.search(PAYLOAD)['search_method'],'related_topic');delete.assert_called_once()
 def test_successful_reverse_search_preserves_method(self):
  with patch.object(server.model,'upload_image',return_value='https://example.com/image'),patch.object(server,'visual_matches_with_fallback',return_value=([],'searchapi')),patch.object(server.model,'delete_uploaded_image'),patch.object(server,'description_search') as fallback,patch.object(server.model,'collect_photos',return_value=[]):
   self.assertEqual(server.search(PAYLOAD)['search_method'],'visual_matches');fallback.assert_not_called()
 def test_no_upload_without_consent(self):
  with patch.object(server.model,'upload_image') as upload:
   with self.assertRaises(ValueError):server.search({**PAYLOAD,'consent':False})
   upload.assert_not_called()
if __name__=='__main__':unittest.main()
