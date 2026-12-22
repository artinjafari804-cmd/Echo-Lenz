from pathlib import Path
import shutil,hashlib,zipfile,json
BASE=Path(__file__).resolve().parents[2];SRC=BASE/'Echo Lenz - Submission';DEST=BASE/'Echo Lenz - New Models';ZIP=BASE/'Echo Lenz - New Models.zip'
assert not DEST.exists() and not ZIP.exists(),'Refusing to overwrite existing model delivery.'
DEST.mkdir()
names={'openclip_local.py','openclip_candidate_aware.py','openclip_subject_experiment.py','local_dino.py','face_traits.py','pollinations_vision.py','pollinations_images.py'}
for f in (SRC/'models').rglob('*'):
 if not f.is_file() or '__pycache__' in f.parts:continue
 rel=f.relative_to(SRC)
 keep=(f.parent==SRC/'models' and f.name in names) or 'weights' in rel.parts or ('runtime' in rel.parts and f.suffix=='.py')
 if not keep:continue
 target=DEST/rel;target.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(f,target)
shutil.copy2(SRC/'requirements.txt',DEST/'requirements.txt')
shutil.copytree(SRC/'docs/licenses',DEST/'licenses')
(DEST/'read.me').write_text('''Echo Lenz — مدل‌های اضافه‌شده، بدون دیتاست

محتویات:
- OpenCLIP ViT-B/32: کد بازیابی محلی و وزن مدل، بردارهای ۵۱۲بعدی.
- DINOv2 Small: کد بازچینی ظاهر و وزن مدل، توصیفگر ۳۸۴بعدی.
- YOLO26 / YOLOE: کد segmentation و دو فایل وزن برای فرم/رنگ/اندازه سوژه.
- انتخاب کاندیدا و helperهای لازم مدل محلی.
- face_traits: فیلتر ویژگی‌های قابل‌مشاهده چهره و رنگ پوست.
- pollinations_vision و pollinations_images: اتصال‌دهنده‌های vision/تولید تصویر.
  این دو اتصال‌دهنده، وزن مدل آنلاین نیستند و به API فعال نیاز دارند.
- requirements.txt و متن مجوزهای موجود.

عمداً داخل این فایل نیست:
عکس‌ها، دیتاست، پوشه data، بردارهای index، متادیتای عکس‌ها، SHA manifest دیتاست،
سایت، سرور، نسخه‌های قبلی و مدل اولیه echo_lenz_simple.py و کلیدهای خصوصی.

نحوه استفاده:
این یک بسته مدل/افزونه است، نه سایت مستقل. پوشه models را در پروژه کامل فعلی
Echo Lenz ادغام کنید. نسخه اصلی مدل‌ها از بسته Submission گرفته شده است.
مسیر وزن‌ها models/weights و models/runtime/visual-similarity-analysis/weights است.
مدل‌های بازیابی برای جست‌وجو همچنان به عکس‌ها و index سازگار موجود در پروژه شما
در data/local-clip، data/local-dinov2 و data/open_images نیاز دارند؛ آن‌ها اینجا ارسال نشده‌اند.
helper تشخیص دقیق فایل نیز از manifest موجود در پروژه کامل استفاده می‌کند؛ manifest اینجا نیست.
حذف دیتاست به معنی آموزش دوباره مدل یا حذف نیاز به index در زمان بازیابی نیست.
برای محیط جدید از requirements.txt استفاده کنید. تنظیم کلید API فقط در .env پروژه اصلی انجام می‌شود.
هیچ .env یا کلید واقعی همراه این بسته نیست. MANIFEST.sha256 صحت فایل‌های ارسالی را مشخص می‌کند.

English: Additional model code and pretrained weights only. No photos, dataset,
indexes, website, server, original echo_lenz_simple.py or credentials are included.
Merge into the current complete Echo Lenz Submission project. Existing compatible
dataset/index files are required for local retrieval. API adapters require active keys.
''',encoding='utf-8-sig')
files=sorted(p for p in DEST.rglob('*') if p.is_file())
with (DEST/'MANIFEST.sha256').open('w',encoding='utf8') as manifest:
 for p in files:
  with p.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
  manifest.write(digest+'  '+p.relative_to(DEST).as_posix()+'\n')
files.append(DEST/'MANIFEST.sha256');print('Packaging',len(files),'model files...',flush=True)
with zipfile.ZipFile(ZIP,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=1,allowZip64=True) as z:
 for p in files:z.write(p,DEST.name+'/'+p.relative_to(DEST).as_posix())
with zipfile.ZipFile(ZIP) as z:
 assert z.testzip() is None
 assert not any('/data/' in n or '/site/' in n or n.endswith(('/.env','/echo_lenz_simple.py','.jpg','.jpeg','.png','.jsonl','.npy')) for n in z.namelist())
with ZIP.open('rb') as stream:digest=hashlib.file_digest(stream,'sha256').hexdigest()
ZIP.with_suffix('.zip.sha256').write_text(digest+'  '+ZIP.name+'\n',encoding='ascii')
print(json.dumps({'zip':str(ZIP),'bytes':ZIP.stat().st_size,'files':len(files),'dataset_included':False,'crc':'passed'}),flush=True)
