from pathlib import Path
import sys,base64,json
root=Path.cwd();sys.path.insert(0,str(root/'scripts'));import server
raw=(root/'data/open_images/images/validation/284279846a791a0d.jpg').read_bytes();image='data:image/jpeg;base64,'+base64.b64encode(raw).decode()
r=server.experimental_visual_similarity({'mode':'image','image':image,'segmentation_provider':'local','targets':[{'key':'fish:'+id,'source':'internal','image_id':id} for id in ['284279846a791a0d','890b8d9460711d8d','bc2b707659ef1fb9','71a4dd0497fe28e6']]})
for row in r['results']:
 assert all(isinstance(row[k],(int,float)) for k in ['color','shape','size']);assert row['color_scope']=='subject';print(row['key'],row['color'],row['shape'],row['size'],flush=True)
(root/'docs/fish-metrics-v47.json').write_text(json.dumps(r,indent=2),encoding='utf8')
