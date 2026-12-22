"""Compose reference photographs locally using real segmentation masks."""

import base64
from io import BytesIO
from pathlib import Path
import re

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageOps


ROOT = Path(__file__).resolve().parents[1]
WEIGHTS = ROOT / 'reports' / 'visual-similarity-analysis' / 'weights' / 'yolo26n-seg.pt'
_MODEL = None


def _model():
    global _MODEL
    if _MODEL is None:
        from ultralytics import YOLO
        _MODEL = YOLO(str(WEIGHTS))
    return _MODEL


def _photo(raw):
    with Image.open(BytesIO(raw)) as opened:
        image = ImageOps.exif_transpose(opened).convert('RGB')
    image.thumbnail((1152, 1152), Image.Resampling.LANCZOS)
    return image


def _objects(image):
    model = _model()
    result = model.predict(np.asarray(image), imgsz=640, conf=.25, verbose=False, device='cpu')[0]
    found = []
    if result.boxes is None:
        return found
    for index, box in enumerate(result.boxes):
        label = result.names[int(box.cls[0])]
        confidence = float(box.conf[0])
        xyxy = [int(v) for v in box.xyxy[0].tolist()]
        mask = None
        if result.masks is not None and index < len(result.masks.data):
            mask = np.asarray(result.masks.data[index].cpu(), dtype=np.float32)
            mask = cv2.resize(mask, image.size, interpolation=cv2.INTER_LINEAR)
        found.append((label, confidence, xyxy, mask))
    return found


def _grabcut(image, box=None):
    rgb = np.asarray(image)
    h, w = rgb.shape[:2]
    if box is None:
        box = (round(w*.10), round(h*.10), round(w*.80), round(h*.80))
    else:
        x1, y1, x2, y2 = box
        pad_x, pad_y = round((x2-x1)*.10), round((y2-y1)*.10)
        left, top = max(1, x1-pad_x), max(1, y1-pad_y)
        box = (left, top, min(w-left-1, x2-x1+2*pad_x), min(h-top-1, y2-y1+2*pad_y))
    state = np.zeros((h, w), np.uint8)
    cv2.grabCut(cv2.cvtColor(rgb, cv2.COLOR_RGB2BGR), state, box, None, None, 4, cv2.GC_INIT_WITH_RECT)
    return np.where((state == cv2.GC_FGD) | (state == cv2.GC_PR_FGD), 255, 0).astype('uint8')


def _roof_anchor(image):
    """Estimate a broad roof edge; small roofs keep a conservative fallback."""
    gray = cv2.cvtColor(np.asarray(image), cv2.COLOR_RGB2GRAY)
    h, w = gray.shape
    lines = cv2.HoughLinesP(cv2.Canny(gray, 70, 170), 1, np.pi / 180, 75,
                            minLineLength=max(50, round(w*.34)), maxLineGap=35)
    if lines is None:
        return .58
    roofs = []
    for x1, y1, x2, y2 in lines.reshape(-1, 4):
        length = abs(int(x2)-int(x1))
        y = (int(y1)+int(y2))/2
        if length >= w*.34 and .07*h < y < .48*h and abs(int(y2)-int(y1)) <= length*.22:
            center_y = (int(y1)+int(y2))/2 if x1 == x2 else int(y1)+(w/2-int(x1))*(int(y2)-int(y1))/(int(x2)-int(x1))
            roofs.append((length, center_y/h))
    return min(.70, max(.07, max(roofs, key=lambda item: item[0])[1])) if roofs else .58


def compose(raw_images, prompt):
    """Return a visibly composed JPEG, or fail instead of pretending to generate."""
    if len(raw_images) < 2:
        raise ValueError('two_images_required')
    photos = [_photo(raw) for raw in raw_images]
    lower = prompt.casefold()
    relationship = re.search(r'\b(car|house|vehicle|person|dog|cat|bicycle|chair|bird|truck|motorcycle)\b'
                             r'.*?\b(in|inside|within|on|onto|above|over)\b.*?'
                             r'\b(car|house|vehicle|person|dog|cat|bicycle|chair|bird|truck|motorcycle)\b', lower)
    target = relationship.group(1) if relationship else next(
        (word for word in ('car', 'vehicle', 'person', 'dog', 'cat', 'bicycle', 'chair', 'bird', 'truck', 'motorcycle')
         if re.search(r'\b'+word+r'\b', lower)), None)
    aliases = {'vehicle': {'car', 'truck', 'bus', 'motorcycle'}, 'person': {'person'}, 'car': {'car'}}
    names = aliases.get(target, {target} if target else set())
    detections = [_objects(photo) for photo in photos]
    candidates = [(confidence, photo_index, box, mask) for photo_index, group in enumerate(detections)
                  for label, confidence, box, mask in group if label in names]
    if target == 'house' and any(any(label in {'car', 'truck', 'bus'} for label, *_ in group) for group in detections):
        foreground_index = next(i for i, group in enumerate(detections)
                                if not any(label in {'car', 'truck', 'bus'} for label, *_ in group))
        box, mask = None, None
    elif candidates:
        _, foreground_index, box, mask = max(candidates, key=lambda item: item[0])
    else:
        foreground_index = 0
        group = detections[0]
        if group:
            _, _, box, mask = max(group, key=lambda item: item[1])
        else:
            box, mask = None, None
    background_index = next(i for i in range(len(photos)) if i != foreground_index)
    background = photos[background_index].copy()
    def cutout_for(index, chosen_box=None, chosen_mask=None):
        source = photos[index]
        if chosen_mask is None or (chosen_mask > .5).mean() < .002:
            chosen_mask = _grabcut(source, chosen_box)
        else:
            chosen_mask = (chosen_mask > .5).astype('uint8') * 255
        alpha = Image.fromarray(chosen_mask, 'L').filter(ImageFilter.GaussianBlur(1.4))
        result = source.convert('RGBA')
        result.putalpha(alpha)
        bounds = alpha.getbbox()
        if not bounds:
            raise ValueError('foreground_not_found')
        return result.crop(bounds)

    cutout = cutout_for(foreground_index, box, mask)
    bw, bh = background.size
    relation_inside = bool(re.search(r'\b(in|inside|within)\b', lower))
    relation_on = bool(re.search(r'\b(on|onto|above|over|top)\b', lower))
    roof_y = round(bh*_roof_anchor(background)) if relation_on else None
    target_width = int(bw * (.36 if relation_inside else .38 if relation_on else .46))
    target_height = int(min(bh*.29, roof_y*.88) if relation_on else bh * (.45 if relation_inside else .52))
    scale = min(target_width / cutout.width, target_height / cutout.height)
    cutout = cutout.resize((max(1, round(cutout.width*scale)), max(1, round(cutout.height*scale))), Image.Resampling.LANCZOS)
    if relation_on:
        x, y = (bw-cutout.width)//2, roof_y-cutout.height
    elif relation_inside:
        x, y = (bw-cutout.width)//2, (bh-cutout.height)//2
    else:
        x, y = (bw-cutout.width)//2, int(bh*.64)-cutout.height
    x = max(0, min(bw-cutout.width, x))
    y = max(0, min(bh-cutout.height, y))
    canvas = background.convert('RGBA')
    if relation_on:
        shadow = Image.new('RGBA', background.size)
        ink = ImageDraw.Draw(shadow)
        ink.ellipse((x+cutout.width*.13, roof_y-5, x+cutout.width*.87, roof_y+8), fill=(15, 18, 25, 100))
        canvas.alpha_composite(shadow.filter(ImageFilter.GaussianBlur(5)))
    canvas.alpha_composite(cutout, (x, y))
    for extra_number, extra_index in enumerate(i for i in range(len(photos))
                                               if i not in {foreground_index, background_index}):
        group = detections[extra_index]
        _, _, extra_box, extra_mask = max(group, key=lambda item: item[1]) if group else (None, None, None, None)
        extra = cutout_for(extra_index, extra_box, extra_mask)
        scale = min(bw*.26/extra.width, bh*.30/extra.height)
        extra = extra.resize((max(1, round(extra.width*scale)), max(1, round(extra.height*scale))), Image.Resampling.LANCZOS)
        extra_x = max(0, min(bw-extra.width, round(bw*(.07 if extra_number % 2 == 0 else .93))-extra.width//2))
        extra_y = max(0, min(bh-extra.height, round(bh*.82)-extra.height))
        canvas.alpha_composite(extra, (extra_x, extra_y))
    output = BytesIO()
    canvas.convert('RGB').save(output, format='JPEG', quality=91, optimize=True)
    return 'data:image/jpeg;base64,' + base64.b64encode(output.getvalue()).decode('ascii')
