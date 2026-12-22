"""Create a separate portable submission. Never remove or modify the source project."""
from pathlib import Path
import shutil,re,json,importlib.metadata as md
SRC=Path(__file__).resolve().parents[1];DEST=SRC.parent/'Echo Lenz - Submission'
if DEST.exists():raise SystemExit('Submission folder already exists; refusing to overwrite it.')
DEST.mkdir()
def copy(src,dst):
 dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(src,dst)
for folder in ['site','models','data']:
 for p in (SRC/folder).rglob('*'):
  if not p.is_file() or '__pycache__' in p.parts or p.suffix in {'.pyc','.log'}:continue
  rel=p.relative_to(SRC)
  if folder=='data' and p.name in {'execution-report.json','failures.json','validation.json','retrieval.json','build-state.json'}:continue
  target=DEST/rel
  if 'local-clip' in rel.parts and 'weights' in rel.parts:target=DEST/'models/weights/openclip'/p.name
  if 'local-dinov2' in rel.parts and 'weights' in rel.parts:target=DEST/'models/weights/dinov2'/p.name
  copy(p,target)
runtime=[
 'visual-similarity-analysis/visual_similarity.py','visual-similarity-analysis/local_segmentation.py','visual-similarity-analysis/msightflow_segmentation.py',
 'retrieval-diagnostics/controlled-integration/experimental_search.py','retrieval-diagnostics/candidate-aware-latency-optimization/candidate_aware_fast.py',
 'retrieval-diagnostics/openclip-improvement-audit/targeted-selector-regression-correction/targeted_selector_correction.py',
 'retrieval-diagnostics/openclip-improvement-audit/annotation-optimization-regression-audit/annotation_index.py']
base='retrieval-diagnostics/openclip-improvement-audit/bbox-second-view-experiment/'
runtime += [base+n for n in ['bbox_second_view.py','bbox_second_view_sha256_resolver.py','bbox_second_view_sha256_request.py','bbox_second_view_request_experiment.py','sha256-second-view-integration/jpeg-sha256-manifest.json']]
runtime += ['visual-similarity-analysis/weights/'+p.name for p in (SRC/'reports/visual-similarity-analysis/weights').iterdir() if p.is_file()]
for rel in runtime:copy(SRC/'reports'/rel,DEST/'models/runtime'/rel)
for name in ['server.py','launch.py']:copy(SRC/'scripts'/name,DEST/'scripts'/name)
# Relocate executable model helpers and pretrained checkpoints. Keep dataset paths relative.
for p in DEST.rglob('*.py'):
 s=p.read_text(encoding='utf8')
 for q in ['"',"'"]:
  s=s.replace('/ '+q+'reports'+q,'/ '+q+'models'+q+' / '+q+'runtime'+q).replace('/'+q+'reports'+q,'/'+q+'models'+q+'/'+q+'runtime'+q)
 if 'runtime' in p.parts:
  s=re.sub(r'(?m)^(\s*)(ROOT|root) = Path\(__file__\)\.resolve\(\)\.parents\[\d+\]',r'\1\2 = next(p for p in Path(__file__).resolve().parents if (p / "site" / "index.html").is_file() and (p / "models" / "openclip_local.py").is_file())',s)
 s=s.replace('CHECKPOINT = STORE / "weights" / "open_clip_pytorch_model.bin"','CHECKPOINT = ROOT / "models" / "weights" / "openclip" / "open_clip_pytorch_model.bin"')
 s=s.replace("str(STORE/'weights')","str(ROOT/'models/weights/dinov2')")
 s=s.replace('echo-lenz-idea-2026-11-23-v55','echo-lenz-submission-2026-11-23-v56').replace('?v=idea-v55','?v=submission-v56')
 if p.name=='server.py':s=s.replace("for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines() if (ROOT / '.env').exists() else []:","CONFIG = Path(os.environ.get('ECHO_LENZ_ENV_FILE', str(ROOT / '.env')))\nfor line in CONFIG.read_text(encoding='utf-8-sig').splitlines() if CONFIG.exists() else []:")
 p.write_text(s,encoding='utf8')
p=DEST/'site/index.html';s=p.read_text(encoding='utf8').replace('echo-lenz-idea-2026-11-23-v55','echo-lenz-submission-2026-11-23-v56').replace('data-interface-build="55"','data-interface-build="56"');p.write_text(s,encoding='utf8')
# Credentials are intentionally not copied. Non-secret defaults work offline.
env='API_PORT=8767\nUPLOAD_PROVIDER=ephemeral\nCAPTION_PROVIDER=remote\nPOLLINATIONS_VISION_MODEL=openai/gpt-5.4-nano\nPOLLINATIONS_IMAGE_MODEL=black-forest-labs/flux.2-klein-4b\n'
for key in ['SEARCHAPI_API_KEY','SERPAPI_API_KEY','FREEIMAGE_HOST_API_KEY','IMGBB_API_KEY','POLLINATIONS_API_KEY','CLOUDFLARE_ACCOUNT_ID','CLOUDFLARE_API_TOKEN','OPENROUTER_API_KEY']:env+=key+'=\n'
(DEST/'.env.example').write_text(env,encoding='utf8')
(DEST/'START.cmd').write_text('''@echo off
setlocal
cd /d "%~dp0"
if not exist ".env" copy /y ".env.example" ".env" >nul
set "ECHO_PY=python"
if exist ".venv\\Scripts\\python.exe" set "ECHO_PY=%~dp0.venv\\Scripts\\python.exe"
"%ECHO_PY%" scripts\\launch.py %*
if errorlevel 1 (
 echo Read read.me for setup and troubleshooting.
 pause
 exit /b 1
)
''',encoding='ascii')
(DEST/'INSTALL.cmd').write_text('''@echo off
setlocal
cd /d "%~dp0"
python -m venv .venv
if errorlevel 1 goto failed
".venv\\Scripts\\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto failed
echo Installed. Open START.cmd.
pause
exit /b 0
:failed
echo Installation failed. Read the error above and read.me.
pause
exit /b 1
''',encoding='ascii')
packages=['requests','numpy','Pillow','torch','torchvision','open_clip_torch','opencv-python','ultralytics','transformers','safetensors','psutil']
requirements='--extra-index-url https://download.pytorch.org/whl/cpu\n'
for name in packages:requirements+=name+'=='+md.version(name)+'\n'
(DEST/'requirements.txt').write_text(requirements,encoding='utf8')
stats={'counts':dict.fromkeys(['nature','fashion','industry','living','food','other'],0),'total':0}
(DEST/'data/site_search_stats.json').write_text(json.dumps(stats),encoding='utf8')
copy(SRC/'docs/submission-audit/results.json',DEST/'docs/validation/live-services.json')
for name in ['validation-v55.txt','validation-v53.txt','face-live-v53.json','live-browser-v55.json','matches-validation-v53.json','ui-validation-v53.json','audio-validation-v51.json','loader-charts-validation-v53.json']:
 copy(SRC/'docs'/name,DEST/'docs/validation'/name)
for name in ['open_clip_torch','ultralytics','transformers']:
 dist=md.distribution(name)
 for file in dist.files or []:
  if 'license' in str(file).lower() and file.name.lower().startswith(('license','copying')):copy(Path(dist.locate_file(file)),DEST/'docs/licenses'/name/file.name)
print('Prepared portable source and data:',DEST,flush=True)
