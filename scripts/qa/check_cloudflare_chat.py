"""Check chat request shape and response parsing without a live API token."""
import importlib.util
import os
from pathlib import Path
from unittest.mock import patch

server_path = Path(__file__).resolve().parents[1] / 'server.py'
spec = importlib.util.spec_from_file_location('echo_lenz_server_chat_check', server_path)
server = importlib.util.module_from_spec(spec)
spec.loader.exec_module(server)


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {'success': True, 'result': {'response': 'Echo Lenz compares images.'}}


with patch.dict(os.environ, {'CLOUDFLARE_API_TOKEN': 'test-token',
                             'CLOUDFLARE_ACCOUNT_ID': 'cb316fe1a3c0c4e934cd4364d3235ef0'}, clear=False):
    with patch.object(server.requests, 'post', return_value=FakeResponse()) as post:
        answer = server.chat({'message': 'What does it do?',
                              'history': [{'role': 'user', 'text': 'Hello'},
                                          {'role': 'model', 'text': 'Hi'}]})
        assert answer == {'answer': 'Echo Lenz compares images.', 'provider': 'cloudflare'}
        args, kwargs = post.call_args
        assert args[0].endswith('/ai/run/@cf/meta/llama-3.1-8b-instruct-fp8')
        assert kwargs['json']['messages'][2] == {'role': 'assistant', 'content': 'Hi'}
        assert kwargs['json']['messages'][-1] == {'role': 'user', 'content': 'What does it do?'}
        assert kwargs['headers']['Authorization'] == 'Bearer test-token'

class BackupResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return {'choices': [{'message': {'content': 'The backup chat works.'}}]}


with patch.dict(os.environ, {'CLOUDFLARE_API_TOKEN': 'test-token',
                             'OPENROUTER_API_KEY': 'backup-test-token'}, clear=False):
    with patch.object(server.requests, 'post', side_effect=[__import__('requests').HTTPError('401'), BackupResponse()]) as post:
        answer = server.chat({'message': 'Tell me about the project'})
        assert answer == {'answer': 'The backup chat works.', 'provider': 'openrouter'}
        assert post.call_count == 2
        assert post.call_args.args[0] == 'https://openrouter.ai/api/v1/chat/completions'

print('Cloudflare and fallback chat request and response passed.')
