"""Verify try-on routing and the offline project-chat fallback."""
import base64
from io import BytesIO
import os
from pathlib import Path
import sys
from unittest.mock import patch

from PIL import Image
import requests

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import server

sample = BytesIO()
Image.new('RGB', (24, 24), '#3d6f9c').save(sample, 'PNG')
image = 'data:image/png;base64,' + base64.b64encode(sample.getvalue()).decode()


class Generated:
    ok = True

    def json(self):
        return {'candidates': [{'content': {'parts': [{'inlineData': {'mimeType': 'image/png', 'data': image.split(',', 1)[1]}}]}}]}


with patch.dict(os.environ, {'FAL_KEY':'must-not-be-used','POLLINATIONS_API_KEY':'test','GEMINI_API_KEY':'must-not-be-used'}):
    with patch.object(server.pollinations_images, 'generate', return_value={'image':image,'provider':'pollinations_gpt_image_2'}) as generate, patch.object(server.fal_images,'generate',side_effect=AssertionError('fal must not run')):
        result=server.compose_image({'images':[image,image],'prompt':'This child should wear this dress'})
        assert result['provider']=='pollinations_gpt_image_2'
        assert result['intent']=='try_on'
        assert len(generate.call_args.args[1])==2
        assert 'virtual clothing try-on' in generate.call_args.args[0]
    with patch.object(server.pollinations_images,'generate',side_effect=ValueError('pollinations_http_402')):
        try:
            server.compose_image({'images':[image,image],'prompt':'Place the car on the house'})
        except ValueError as error:
            assert str(error)=='pollinations_http_402'
        else:
            raise AssertionError('Provider failure must reach the UI')
    
with patch.dict(os.environ, {'CLOUDFLARE_API_TOKEN': 'test', 'OPENROUTER_API_KEY': 'test'}):
    with patch.object(server.requests, 'post', side_effect=requests.ConnectionError('offline')):
        result = server.chat({'message': 'Who is on the team?'})
        assert result['provider'] == 'local_guide'
        assert 'Individual member names' in result['answer']

print('Try-on routing and local project chat passed.')
