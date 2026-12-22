"""Verified Maps places and optional real route estimates. No guessed coordinates."""
import math,time,threading
from collections import OrderedDict
from urllib.parse import urlencode
import requests
_LOCK=threading.Lock();_CACHE=OrderedDict()

def coordinates(lat,lon):
 if any(isinstance(v,bool) or not isinstance(v,(int,float)) or not math.isfinite(v) for v in (lat,lon)) or not -90<=lat<=90 or not -180<=lon<=180:raise ValueError('invalid_coordinates')
 return float(lat),float(lon)

def distance_m(lat,lon,a,b):
 dlat=math.radians(a-lat);dlon=math.radians(b-lon)
 h=math.sin(dlat/2)**2+math.cos(math.radians(lat))*math.cos(math.radians(a))*math.sin(dlon/2)**2
 return 6371000*2*math.asin(math.sqrt(min(1,max(0,h))))

def maps_url(name,lat,lon,place_id=''):
 params={'api':'1','query':f'{lat},{lon}'}
 if place_id:params['query_place_id']=place_id
 return 'https://www.google.com/maps/search/?'+urlencode(params)

def _language(payload):return payload.get('language') if payload.get('language') in ('en','ar','fr','hi','zh','es','de') else 'en'

def nearby(payload,key,getter=None):
 query=payload.get('query');lat,lon=coordinates(payload.get('latitude'),payload.get('longitude'))
 if not isinstance(query,str) or not 1<=len(query.strip())<=180:raise ValueError('invalid_query')
 if not key:raise ValueError('missing_credentials')
 automatic='radius_m' not in payload
 radius=5000 if automatic else payload['radius_m']
 if isinstance(radius,bool) or not isinstance(radius,int) or not 250<=radius<=25000:raise ValueError('invalid_radius')
 language=_language(payload);cachekey=(query.strip().casefold(),lat,lon,radius,language,automatic)
 if getter is None:
  with _LOCK:
   cached=_CACHE.get(cachekey)
   if cached and time.monotonic()-cached[0]<120:return cached[1]
 getter=getter or requests.get;places={};physical=set();complete=True
 # Keep nearby candidates first. Widen only when the first area lacks six matches.
 plan=[(radius,1),(radius,2)]+([(25000,1)] if automatic else [])
 deadline=time.monotonic()+55;searched_radius=radius;empty_radius=None
 for search_radius,page in plan:
  if empty_radius==search_radius:continue
  if search_radius>radius and len(places)>=6:break
  remaining=deadline-time.monotonic()
  if remaining<2:complete=False;break
  connect=min(8,max(.5,remaining/3));read=min(25,max(.5,remaining-connect-1))
  try:
   response=getter('https://www.searchapi.io/api/v1/search',headers={'Authorization':'Bearer '+str(key)},params={'engine':'google_maps','q':query.strip(),'ll':f'@{lat},{lon},{search_radius}m','hl':language,'page':page},timeout=(connect,read))
   response.raise_for_status();data=response.json()
   if not isinstance(data,dict) or data.get('error'):raise ValueError('provider_error')
  except (requests.RequestException,ValueError):
   if search_radius==radius and page==1:raise
   complete=False;break
  rows=data.get('local_results',[])
  if not isinstance(rows,list):raise ValueError('invalid_places_response')
  for row in rows:
   if not isinstance(row,dict):continue
   gps=row.get('gps_coordinates') or {}
   try:a,b=coordinates(gps.get('latitude'),gps.get('longitude'))
   except (ValueError,AttributeError):continue
   name=str(row.get('title') or '').strip()[:220]
   if not name:continue
   meters=distance_m(lat,lon,a,b)
   if meters>search_radius:continue
   place_id=str(row.get('place_id') or '')[:300]
   identity=place_id or (name.casefold(),round(a,5),round(b,5))
   same_location=(' '.join(name.casefold().split()),round(a,5),round(b,5))
   if identity in places or same_location in physical:continue
   physical.add(same_location)
   places[identity]={'name':name,'address':str(row.get('address') or '')[:400],'latitude':a,'longitude':b,'distance_m':round(meters,1),'distance_km':round(meters/1000,3),'place_id':place_id,'maps_url':maps_url(name,a,b,place_id),'type':str(row.get('type') or '')[:100],'rating':row.get('rating') if isinstance(row.get('rating'),(int,float)) else None,'open_state':str(row.get('open_state') or '')[:100]}
  searched_radius=search_radius
  if not rows:empty_radius=search_radius
 result={'provider':'searchapi_maps','places':sorted(places.values(),key=lambda r:(r['distance_m'],r['name'].casefold(),r['place_id']))[:6],'radius_m':searched_radius,'search_area':'automatic' if automatic else 'requested','distance_type':'straight_line','complete':complete,'checked_at':int(time.time())}
 with _LOCK:
  _CACHE[cachekey]=(time.monotonic(),result)
  while len(_CACHE)>32:_CACHE.popitem(last=False)
 return result

def route(payload,key,getter=None):
 lat,lon=coordinates(payload.get('latitude'),payload.get('longitude'));a,b=coordinates(payload.get('destination_latitude'),payload.get('destination_longitude'))
 if not key:raise ValueError('missing_credentials')
 mode=payload.get('travel_mode','walking')
 if mode not in ('walking','driving'):raise ValueError('invalid_travel_mode')
 response=(getter or requests.get)('https://www.searchapi.io/api/v1/search',headers={'Authorization':'Bearer '+str(key)},params={'engine':'google_maps_directions','from':f'{lat},{lon}','to':f'{a},{b}','travel_mode':mode,'distance_units':'km','hl':_language(payload)},timeout=(8,35));response.raise_for_status();data=response.json()
 if not isinstance(data,dict) or data.get('error'):raise ValueError('provider_error')
 options=[row for row in data.get('directions',[]) if isinstance(row,dict) and str(row.get('travel_mode','')).casefold()==mode]
 options=[row for row in options if all(isinstance(row.get(k),(int,float)) and not isinstance(row.get(k),bool) and math.isfinite(row[k]) and row[k]>=0 for k in ('distance','duration'))]
 if not options:raise ValueError('route_unavailable')
 best=min(options,key=lambda row:row['duration'])
 params={'api':'1','origin':f'{lat},{lon}','destination':f'{a},{b}','travelmode':mode}
 if isinstance(payload.get('place_id'),str) and payload['place_id']:params['destination_place_id']=payload['place_id'][:300]
 return {'provider':'searchapi_maps','travel_mode':mode,'distance_m':best['distance'],'duration_s':best['duration'],'maps_url':'https://www.google.com/maps/dir/?'+urlencode(params),'estimated':True,'checked_at':int(time.time())}
