"""Count people in a webcam frame with YOLOv8n (ONNX). Returns boxes for people above a confidence floor.

Three passes, merged with non-max suppression:
  1. the whole frame,
  2. overlapping 640-px tiles at native size,
  3. overlapping 320-px tiles enlarged 2x (since Nov 28, counter "tiles2"). Base-area cams are wide shots, so
     people across the plaza or in a lift line are 10 to 20 px tall, too small for the first two passes; the
     11 AM A-Basin frame on Nov 28 showed a crowd of 25+ along the fence that passes 1 and 2 missed entirely.
Dense lift lines still undercount (people overlap), so the logger scores each mountain against its own history
rather than reading the number as a headcount.
"""
import numpy as np, onnxruntime as ort
from PIL import Image

COUNTER = "tiles2"      # logged with every count; counts from different counter versions are not comparable
_SESS = {}


def _grid(W, H, size, step):
    xs = list(range(0, max(1, W - size), step)) + [max(0, W - size)]
    ys = list(range(0, max(1, H - size), step)) + [max(0, H - size)]
    return sorted({(x0, y0, min(W, x0 + size), min(H, y0 + size)) for y0 in ys for x0 in xs})


def _detect(s, img, crops, conf):
    boxes = []
    for (x0, y0, x1, y1) in crops:
        c = img.crop((x0, y0, x1, y1)).convert("RGB")
        cw, ch = c.size; r = 640 / max(cw, ch)
        nw, nh = max(1, int(cw * r)), max(1, int(ch * r))
        canvas = Image.new("RGB", (640, 640), (114, 114, 114)); canvas.paste(c.resize((nw, nh), Image.BILINEAR), (0, 0))
        x = np.asarray(canvas, dtype=np.float32).transpose(2, 0, 1)[None] / 255.0
        out = s.run(None, {s.get_inputs()[0].name: x})[0][0]          # (84, 8400): cx, cy, w, h, 80 class scores
        sc = out[4]                                                     # class 0 = person
        keep = sc >= conf
        for cx, cy, w, h, p in zip(out[0][keep], out[1][keep], out[2][keep], out[3][keep], sc[keep]):
            bx0, by0 = (cx - w / 2) / r + x0, (cy - h / 2) / r + y0
            boxes.append([bx0, by0, bx0 + w / r, by0 + h / r, float(p)])
    return boxes


def count_people(img, model_path, conf=0.35, iou=0.45, tile=True, conf_small=0.30):
    if model_path not in _SESS:
        _SESS[model_path] = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
    s = _SESS[model_path]
    W, H = img.size
    boxes = _detect(s, img, [(0, 0, W, H)] + (_grid(W, H, 640, 480) if tile and max(W, H) > 900 else []), conf)
    if tile and max(W, H) > 640:
        boxes += _detect(s, img, _grid(W, H, 320, 240), conf_small)
    # Non-max suppression across the whole frame.
    boxes.sort(key=lambda b: -b[4]); kept = []
    for b in boxes:
        ok = True
        for k in kept:
            ix = max(0, min(b[2], k[2]) - max(b[0], k[0])); iy = max(0, min(b[3], k[3]) - max(b[1], k[1]))
            inter = ix * iy; u = (b[2] - b[0]) * (b[3] - b[1]) + (k[2] - k[0]) * (k[3] - k[1]) - inter
            small = min((b[2] - b[0]) * (b[3] - b[1]), (k[2] - k[0]) * (k[3] - k[1]))
            if (u > 0 and inter / u > iou) or (small > 0 and inter / small > 0.6): ok = False; break
        if ok: kept.append(b)
    return kept


if __name__ == "__main__":
    import sys
    im = Image.open(sys.argv[1]); b = count_people(im, "models/yolov8n.onnx")
    print(im.size, len(b), [round(x[4], 2) for x in b])
