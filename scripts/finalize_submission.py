from pathlib import Path
import hashlib,json,shutil,zipfile,re,importlib.metadata as md
ROOT=Path(__file__).resolve().parents[2];P=(ROOT/'Echo Lenz - Submission').resolve()
assert P.parent==ROOT.resolve() and (P/'START.cmd').is_file()
# Only derived files in our new submission are cleaned. Original files are untouched.
unused=P/'models/local_composer.py'
if unused.exists():unused.unlink()
art=P/'docs/validation/ui-artifacts';art.mkdir(exist_ok=True)
for f in (P/'docs').iterdir():
 if f.is_file() and f.name!='project-guide.txt':shutil.move(str(f),str(art/f.name))
pdf=P/'tmp/pdfs/echo-report-v53.pdf'
if pdf.exists():shutil.copy2(pdf,art/pdf.name)
for d in list(P.rglob('__pycache__'))+[P/'tmp']:
 if d.exists():
  assert d.resolve().is_relative_to(P);shutil.rmtree(d)
(P/'tests/requirements.txt').write_text('playwright=='+md.version('playwright')+'\n',encoding='utf8')
(P/'data/site_search_stats.json').write_text(json.dumps({'counts':dict.fromkeys(['nature','fashion','industry','living','food','other'],0),'total':0}),encoding='utf8')
guide=(P/'docs/project-guide.txt').read_text(encoding='utf8')
source=[f for f in P.rglob('*') if f.is_file() and f.suffix.lower() in {'.py','.js','.css','.html','.cmd'} and not f.is_relative_to(art)]
source += [P/'.env.example',P/'requirements.txt',P/'tests/requirements.txt']
source=sorted(set(source))
with (P/'read.me').open('w',encoding='utf-8-sig') as out:
 out.write(guide+'\n\n=== COMPLETE EXECUTABLE SOURCE APPENDIX / متن کامل کدها ===\n')
 for f in source:out.write('\n\n===== FILE: '+f.relative_to(P).as_posix()+' =====\n'+f.read_text(encoding='utf8')+'\n')
excluded=lambda f:any(x in {'logs','tmp','__pycache__','.venv'} for x in f.relative_to(P).parts) or f.name=='.env' or f.suffix=='.pyc'
files=sorted(f for f in P.rglob('*') if f.is_file() and not excluded(f) and f.name!='MANIFEST.sha256')
secrets=[]
for line in (ROOT/'echo lenz idea/.env').read_text(encoding='utf-8-sig').splitlines():
 if '=' in line:
  k,v=line.split('=',1);v=v.strip().strip('"').strip("'")
  if len(v)>=12 and ('KEY' in k or 'TOKEN' in k or 'SECRET' in k):secrets.append(v.encode())
text_ext={'.py','.js','.css','.html','.cmd','.me','.txt','.json','.jsonl','.example'}
for f in files:
 if f.suffix.lower() in text_ext:
  raw=f.read_bytes()
  assert not any(secret in raw for secret in secrets),'Private credential found in '+str(f.relative_to(P))
print('Secret scan passed. Creating checksums for',len(files),'files.',flush=True)
with (P/'MANIFEST.sha256').open('w',encoding='utf8') as out:
 for i,f in enumerate(files):
  digest=hashlib.file_digest(f.open('rb'),'sha256').hexdigest();out.write(digest+'  '+f.relative_to(P).as_posix()+'\n')
  if i%2000==0:print('Hashed',i,flush=True)
files.append(P/'MANIFEST.sha256');archive=ROOT/'Echo Lenz - Submission.zip'
assert not archive.exists(),'Refusing to overwrite an existing archive.'
with zipfile.ZipFile(archive,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
 for i,f in enumerate(files):
  z.write(f,'Echo Lenz - Submission/'+f.relative_to(P).as_posix())
  if i%2000==0:print('Archived',i,flush=True)
print('Checking complete ZIP CRC...',flush=True)
with zipfile.ZipFile(archive) as z:
 assert z.testzip() is None
 assert not any(name.endswith('/.env') or '/logs/' in name or '__pycache__' in name for name in z.namelist())
checksum=hashlib.file_digest(archive.open('rb'),'sha256').hexdigest()
archive.with_suffix('.zip.sha256').write_text(checksum+'  '+archive.name+'\n',encoding='ascii')
print(json.dumps({'archive':str(archive),'bytes':archive.stat().st_size,'files':len(files),'zip_crc':'passed','credentials':'excluded','sha256':checksum}),flush=True)
