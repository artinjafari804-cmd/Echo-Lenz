import subprocess,sys
from pathlib import Path
root=Path(__file__).resolve().parents[2]
for name in ['loader_charts_v53.py','matches_v53.py','upgrade_v53.py']:
 print('CHECK '+name,flush=True)
 result=subprocess.run([sys.executable,str(root/'scripts/qa'/name)],cwd=root)
 if result.returncode:raise SystemExit(result.returncode)
print('PASS release 53 browser checks',flush=True)
