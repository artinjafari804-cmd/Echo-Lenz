"""Read available Google models using this project's configured key; never print it."""
import json,sys
from pathlib import Path
import requests
root=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(root/'scripts'))
import server
key=(server.os.environ.get('GEMINI_API_KEY') or server.os.environ.get('GOOGLE_API_KEY') or server.os.environ.get('GEMINI_CAPTION_API_KEY') or '').strip()
if not key:raise SystemExit('Gemini key not configured')
try:
    r=requests.get('https://generativelanguage.googleapis.com/v1beta/models',headers={'x-goog-api-key':key},timeout=(5,18))
    print('Gemini HTTP:',r.status_code,flush=True)
    print('Response type:',r.headers.get('Content-Type','unknown'),flush=True)
    try:
        d=r.json()
    except ValueError:
        print('Google model discovery did not return JSON; no model has been activated.',flush=True)
        raise SystemExit(2)
    if r.ok:
        names=[m['name'] for m in d.get('models',[]) if 'generateContent' in m.get('supportedGenerationMethods',[])]
        (root/'tmp/gemini-available-models.json').write_text(json.dumps(names),encoding='utf8')
        print('Image models:',json.dumps([name for name in names if 'image' in name.lower()]),flush=True)
    else:
        error=d.get('error',{})
        print('Status:',error.get('status'),'message:',str(error.get('message','')).replace(key,'[hidden]')[:350],flush=True)
except requests.RequestException as exc:
    print('Network:',type(exc).__name__,flush=True)
