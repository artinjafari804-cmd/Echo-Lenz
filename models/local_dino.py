"""Offline DINOv2 Small visual descriptors; never mixes incompatible vectors."""
import io,json,threading
from pathlib import Path
import numpy as np
from PIL import Image,ImageOps
ROOT=Path(__file__).resolve().parents[1];STORE=ROOT/'data/local-dinov2';LOCK=threading.RLock();MODEL=None;TRANSFORM=None

def load():
 global MODEL,TRANSFORM
 with LOCK:
  if MODEL is None:
   import torch
   from transformers import AutoModel
   from torchvision import transforms
   torch.set_num_threads(4)
   MODEL=AutoModel.from_pretrained(str(STORE/'weights'),local_files_only=True,use_safetensors=True).eval().to('cpu')
   TRANSFORM=transforms.Compose([transforms.Resize(256,interpolation=transforms.InterpolationMode.BICUBIC),transforms.CenterCrop(224),transforms.ToTensor(),transforms.Normalize([.485,.456,.406],[.229,.224,.225])])
 return MODEL,TRANSFORM

def prepare(raw):
 _,transform=load()
 with Image.open(io.BytesIO(raw)) as image:return transform(ImageOps.exif_transpose(image).convert('RGB'))

def encode_batch(tensors):
 import torch
 model,_=load()
 with LOCK,torch.inference_mode():
  output=model(pixel_values=torch.stack(tensors)).last_hidden_state[:,0]
  output=output/output.norm(dim=-1,keepdim=True).clamp_min(1e-12)
  return output.float().cpu().numpy()

def encode(raw):return encode_batch([prepare(raw)])[0]
_INDEX=None;_IDS=None;_APPROVED=None

def rerank(raw,rows):
    """Reorder accepted candidates only; do not invent scores or expand the set."""
    global _INDEX,_IDS,_APPROVED
    if len(rows)<2:return rows
    with LOCK:
        if _INDEX is None:
            _APPROVED=json.loads((STORE/'approved-fusion.json').read_text(encoding='utf8'))
            ids=json.loads((STORE/'ids.json').read_text(encoding='utf8'))
            _INDEX=np.load(STORE/'candidate.npy',mmap_mode='r');_IDS={id:i for i,id in enumerate(ids)}
            if _INDEX.shape!=(len(ids),384):raise ValueError('visual_index_shape')
    if any(row.get('image_id') not in _IDS for row in rows):return rows
    descriptor=encode(raw)
    visual=np.asarray(_INDEX[[_IDS[row['image_id']] for row in rows]]@descriptor)
    alpha=_APPROVED['config']['alpha']
    scores=alpha*np.array([float(row['score']) for row in rows])+(1-alpha)*visual
    order=np.argsort(-scores,kind='stable')
    return [{**rows[int(i)],'visual_descriptor_similarity':round(float(visual[i]),5),'retrieval_method':'clip_semantic_then_dinov2_appearance'} for i in order]
