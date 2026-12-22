"""Verify that the chart API returns measured percentages for a real photo."""
import base64
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts'))
import server

photo = ROOT / 'data/open_images/images/validation/4fddfe2560cf0975.jpg'
query = 'data:image/jpeg;base64,' + base64.b64encode(photo.read_bytes()).decode('ascii')
result = server.experimental_visual_similarity({
    'mode': 'image', 'image': query, 'segmentation_provider': 'local',
    'targets': [{'key': 'internal:car', 'source': 'internal', 'image_id': '4fddfe2560cf0975'}],
})
score = result['results'][0]
assert all(isinstance(score[name], (int, float)) and 0 <= score[name] <= 100
           for name in ('color', 'shape', 'size', 'overall'))
assert score['overall'] >= 99
print({name: score[name] for name in ('color', 'shape', 'size', 'overall')})

different = server.experimental_visual_similarity({
    'mode': 'image', 'image': query, 'segmentation_provider': 'local',
    'targets': [{'key': 'internal:house', 'source': 'internal', 'image_id': '11f399f4aa46b261'}],
})['results'][0]
assert different['color'] < score['color'], different
assert different['overall'] is None and different['overall_reason'] == 'not_enough_metrics'
print('different photo:', {name: different[name] for name in ('color', 'shape', 'size', 'overall', 'overall_reason')})
