"""Run the prepared browser checks sequentially without additional API spending."""
import subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
for name in ['loader_charts_v50.py','face_studio_v49.py','upgrade_v49.py']:
 print('CHECK '+name,flush=True)
 result=subprocess.run([sys.executable,str(root/'scripts/qa'/name)],cwd=root)
 if result.returncode:raise SystemExit(result.returncode)
print('PASS browser release checks',flush=True)
