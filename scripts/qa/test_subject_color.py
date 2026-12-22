import unittest,sys
from pathlib import Path
from io import BytesIO
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'reports/visual-similarity-analysis'))
from visual_similarity import LocalColorClient,color_similarity
class SubjectColor(unittest.TestCase):
 def photo(self,bg,subject):
  a=np.zeros((100,100,3),dtype='uint8');a[:]=bg;a[35:65,35:65]=subject;stream=BytesIO();Image.fromarray(a).save(stream,'PNG');return stream.getvalue()
 def test_background_does_not_change_subject_measurement(self):
  client=LocalColorClient();mask=np.zeros((100,100),bool);mask[35:65,35:65]=True
  a=self.photo([0,0,0],[220,20,30]);b=self.photo([255,255,255],[220,20,30])
  self.assertEqual(color_similarity(client.subject_palette(a,mask),client.subject_palette(b,mask)),100)
  self.assertLess(color_similarity(client.palette(a),client.palette(b)),70)
 def test_different_subject_colors_lower_score(self):
  client=LocalColorClient();mask=np.zeros((100,100),bool);mask[35:65,35:65]=True
  a=self.photo([20,50,80],[220,20,30]);b=self.photo([20,50,80],[20,30,220])
  self.assertLess(color_similarity(client.subject_palette(a,mask),client.subject_palette(b,mask)),70)
if __name__=='__main__':unittest.main()
