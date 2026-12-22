"""Verify compatible index reuse and content-addressed comparison caching."""
import io
import sys
from pathlib import Path
from unittest.mock import patch
import numpy as np
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import server
stream=io.BytesIO()
Image.new('RGB',(24,24),'green').save(stream,'PNG')
raw=stream.getvalue()
payload={'query':'a bird','targets':[
 {'key':'local','source':'internal','image_id':'4fddfe2560cf0975'},
 {'key':'web','source':'internet','image_urls':['https://example.com/bird.png']}]}
visual=server._visual_module()
server._SEMANTIC_EMBEDDINGS.clear()
with patch.object(server.openclip,'_embed_text',return_value=np.array([1.,0.])),      patch.object(server.openclip,'indexed_vector',return_value=np.array([1.,0.])) as indexed,      patch.object(visual,'download_first_available',return_value=raw),      patch.object(server.openclip,'encode_images',return_value=np.array([[.8,.6]])) as encode:
 first=server.semantic_similarity(payload)
 second=server.semantic_similarity(payload)
 assert first==second
 assert first['results'][0]['overall']==100
 assert first['results'][1]['overall']==80
 assert encode.call_count==1,'Repeated image must reuse its embedding'
 assert indexed.call_count==2,'Local result must reuse the compatible index'
print('Scores unchanged across repeated requests. Cached web image encoded once; local image never re-encoded.')
