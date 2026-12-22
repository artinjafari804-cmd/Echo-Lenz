import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'models'))
import nearby_places as places
class Reply:
 def __init__(self,body):self.body=body
 def raise_for_status(self):pass
 def json(self):return self.body
class LocationTests(unittest.TestCase):
 def test_coordinates_reject_invalid(self):
  for pair in [(True,1),(float('nan'),0),(91,0),(0,181),(None,0)]:
   with self.assertRaises(ValueError):places.coordinates(*pair)
 def test_zero_and_known_distance(self):
  self.assertEqual(places.distance_m(0,0,0,0),0)
  self.assertAlmostEqual(places.distance_m(0,0,0,.01),1111.95,delta=1)
 def test_radius_dedup_and_order(self):
  calls=[]
  def get(url,**kw):
   calls.append(kw['params']);return Reply({'local_results':[{'title':'near','place_id':'A','gps_coordinates':{'latitude':0,'longitude':.001}},{'title':'far','place_id':'B','gps_coordinates':{'latitude':0,'longitude':.1}},{'title':'invalid','gps_coordinates':{'latitude':False,'longitude':0}}]})
  result=places.nearby({'query':'restaurant','latitude':0,'longitude':0,'radius_m':1000},'test',getter=get)
  self.assertEqual(len(result['places']),1);self.assertEqual(result['places'][0]['place_id'],'A');self.assertIn('query_place_id=A',result['places'][0]['maps_url']);self.assertEqual(calls[0]['ll'],'@0.0,0.0,1000m')
 def test_route_uses_actual_distance_duration(self):
  def get(url,**kw):
   self.assertEqual(kw['params']['distance_units'],'km');return Reply({'directions':[{'travel_mode':'Driving','distance':1000,'duration':100},{'travel_mode':'Walking','distance':1500,'duration':1100}]})
  result=places.route({'latitude':0,'longitude':0,'destination_latitude':.01,'destination_longitude':.01,'place_id':'test','travel_mode':'walking'},'key',getter=get)
  self.assertEqual(result['distance_m'],1500);self.assertEqual(result['duration_s'],1100);self.assertIn('destination_place_id=test',result['maps_url'])
 def test_route_missing_values_is_not_simulated(self):
  with self.assertRaises(ValueError):places.route({'latitude':0,'longitude':0,'destination_latitude':1,'destination_longitude':1},'key',getter=lambda *a,**k:Reply({'directions':[]}))
if __name__=='__main__':unittest.main()
