import sys, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'models'))
import nearby_places as places
class Reply:
 def __init__(self,rows):self.rows=rows
 def raise_for_status(self):pass
 def json(self):return {'local_results':self.rows}
def row(name,lon,identity=''):
 return {'title':name,'place_id':identity,'gps_coordinates':{'latitude':0,'longitude':lon}}
class AutomaticLocationTests(unittest.TestCase):
 def setUp(self):places._CACHE.clear()
 def test_sparse_area_expands_deduplicates_and_sorts(self):
  calls=[]
  def get(url,**kw):
   calls.append(kw['params'])
   if kw['params']['ll'].endswith(',5000m'):return Reply([row('Near',.001,'A'),row('Duplicate ID',.001,'A'),row('invalid',1)])
   return Reply([row('Far',.1,'B'),row('Near',.001,'changed-provider-id'),row('Middle',.05,'C'),row('Outside',.5,'D')])
  result=places.nearby({'query':'restaurants','latitude':0,'longitude':0},'test',getter=get)
  self.assertEqual([r['name'] for r in result['places']],['Near','Middle','Far'])
  self.assertEqual(len(calls),3);self.assertEqual(result['search_area'],'automatic');self.assertEqual(result['radius_m'],25000)
 def test_dense_area_keeps_nearest_six_without_expansion(self):
  calls=[]
  def get(url,**kw):
   calls.append(kw['params']);return Reply([row(str(i),i*.001,str(i)) for i in range(8,0,-1)])
  result=places.nearby({'query':'shops','latitude':0,'longitude':0},'test',getter=get)
  self.assertEqual([r['name'] for r in result['places']],list('123456'))
  self.assertEqual(len(calls),2);self.assertEqual(result['radius_m'],5000)
 def test_manual_radius_still_honored(self):
  calls=[]
  def get(url,**kw):calls.append(kw['params']);return Reply([row('Out',.1)])
  result=places.nearby({'query':'cafe','latitude':0,'longitude':0,'radius_m':1000},'test',getter=get)
  self.assertEqual(result['places'],[]);self.assertEqual(len(calls),2);self.assertEqual(result['search_area'],'requested')
 def test_cache_reuses_provider_response(self):
  with patch.object(places.requests,'get',return_value=Reply([])) as get:
   first=places.nearby({'query':'cafe','latitude':0,'longitude':0},'test')
   second=places.nearby({'query':'cafe','latitude':0,'longitude':0},'test')
   self.assertEqual(first,second);self.assertEqual(get.call_count,2)
 def test_second_page_failure_preserves_first_page(self):
  def get(url,**kw):
   if kw['params']['page']==2:raise places.requests.Timeout()
   return Reply([row('Available place',.001,'A')])
  result=places.nearby({'query':'cafe','latitude':0,'longitude':0},'test',getter=get)
  self.assertFalse(result['complete']);self.assertEqual(len(result['places']),1)
if __name__=='__main__':unittest.main()
