"""Server-side Pollinations vision analysis with explicit category output."""
import base64
import io
import json
import os
import requests
from PIL import Image,ImageOps

def analyze(raw):
    key=os.environ.get('POLLINATIONS_API_KEY','').strip()
    if not key:raise ValueError('pollinations_key_missing')
    with Image.open(io.BytesIO(raw)) as opened:
        image=ImageOps.exif_transpose(opened).convert('RGB')
        image.thumbnail((1024,1024))
        stream=io.BytesIO()
        image.save(stream,'JPEG',quality=90)
    data='data:image/jpeg;base64,'+base64.b64encode(stream.getvalue()).decode()
    prompt=(
        'Describe only what is visibly present in this image. Do not infer from file names or URLs. '
        'Return a JSON object with category chosen from nature,fashion,industry,living,food,other, '
        'service_query as a short business/category query ONLY if the main subject is a restaurant, shop, hotel, gas station or other service place (otherwise an empty string, especially for people/animals/food with an incidental shop background), subject as a short English noun phrase, and captions containing concise accurate descriptions '
        'under exactly these language keys: en,ar,fr,hi,zh,es,de. '
        'Live fish, animals, people and plants belong to living, not industry. Prepared meals, edible food and beverages belong to food. A car near an animal does not make the animal industry. Choose the main visible subject. '
        'A clear landscape belongs to nature. An unclear subject belongs to other. '
        'Distinguish fish from machinery and underwater backgrounds. Do not claim identities, '
        'precise species or measurements unless clearly observable. No Markdown.'
    )
    response=requests.post('https://gen.pollinations.ai/v1/chat/completions',
        headers={'Authorization':'Bearer '+key},
        json={'model':os.environ.get('POLLINATIONS_VISION_MODEL','openai/gpt-5.4-nano'),
              'messages':[{'role':'user','content':[{'type':'text','text':prompt},
                   {'type':'image_url','image_url':{'url':data}}]}],
              'max_tokens':1600,'temperature':0.1,'response_format':{'type':'json_object'}},
        timeout=(8,45))
    if not response.ok:raise ValueError('pollinations_vision_http_'+str(response.status_code))
    text=response.json()['choices'][0]['message']['content']
    result=json.loads(text)
    # A provider's unexpected label must not discard otherwise valid captions
    # and its service query. Unknown categories remain explicitly unclassified.
    category = str(result.get('category', '')).strip().lower()
    result['category'] = category if category in {'nature','fashion','industry','living','food','other'} else 'other'
    captions=result.get('captions')
    if not isinstance(captions,dict) or any(not isinstance(captions.get(lang),str) or not captions[lang].strip() for lang in ['en','ar','fr','hi','zh','es','de']):
        raise ValueError('vision_captions_invalid')
    return {'captions':{lang:value.strip()[:700] for lang,value in captions.items()},
            'category':result['category'],'subject':str(result.get('subject',''))[:100],
            'provider':'pollinations_vision','service_query':str(result.get('service_query',''))[:100]}


def chat(messages):
    key=os.environ.get('POLLINATIONS_API_KEY','').strip()
    if not key:raise ValueError('pollinations_key_missing')
    response=requests.post('https://gen.pollinations.ai/v1/chat/completions',
        headers={'Authorization':'Bearer '+key},
        json={'model':os.environ.get('POLLINATIONS_VISION_MODEL','openai/gpt-5.4-nano'),
              'messages':messages,'max_tokens':700},timeout=(3,15))
    response.raise_for_status()
    answer=response.json()['choices'][0]['message']['content']
    if not isinstance(answer,str) or not answer.strip():raise ValueError('empty_answer')
    return answer.strip()
