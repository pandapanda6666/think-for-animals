"""圖像 → 線索。目前自動部分:OpenCV 內建貓正臉偵測、影片活動量。姿勢由人勾選，再套用文獻規則。"""
import subprocess
from pathlib import Path
import cv2
import numpy as np
from audio_in import ffmpeg_exe, NOWIN

cv2.setNumThreads(2)
_c = None


def cat_faces(img):
    global _c
    if _c is None:
        _c = cv2.CascadeClassifier(cv2.data.haarcascades + 'haarcascade_frontalcatface_extended.xml')
    g = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)); h, w = g.shape
    m = max(30, min(h, w) // 10)
    return [dict(x=x / w, y=y / h, w=a / w, h=b / h) for x, y, a, b in np.array(_c.detectMultiScale(g, 1.05, 4, minSize=(m, m))).reshape(-1, 4).tolist()]


def read_image(p):
    img = cv2.imdecode(np.frombuffer(Path(p).read_bytes(), np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError('讀不到這張圖片，請用 JPG、PNG 或 WebP')
    s = 960 / max(img.shape[:2])
    return cv2.resize(img, None, fx=s, fy=s, interpolation=cv2.INTER_AREA) if s < 1 else img


def look_image(p):
    img = read_image(p); g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    n = []
    if g.mean() < 45: n.append('照片偏暗')
    if cv2.Laplacian(g, cv2.CV_64F).var() < 40: n.append('照片偏模糊')
    return dict(type='image', faces=cat_faces(img), notes=n)


def look_video(p, fps=5, w=160, h=120, max_s=30):
    r = subprocess.run([ffmpeg_exe(), '-v', 'error', '-nostdin', '-i', str(p), '-an', '-t', str(max_s), '-vf',
                        f'fps={fps},scale={w}:{h}', '-pix_fmt', 'gray', '-f', 'rawvideo', '-'],
                       capture_output=True, creationflags=NOWIN, timeout=90)
    v = np.frombuffer(r.stdout, np.uint8)
    v = v[:len(v) // (w * h) * w * h].reshape(-1, h, w)
    if len(v) < 3:
        raise ValueError('讀不到這段影片')
    f = np.array([cv2.GaussianBlur(q, (5, 5), 0) for q in v], np.float32)
    d = np.abs(np.diff(f, axis=0)); mv = (d > 12).mean((1, 2))
    # 整個畫面都在變，多半是鏡頭晃動，不能當成動物的活動
    shake = float((mv > .45).mean())
    k = len(mv) // 2
    return dict(type='video', seconds=round(len(v) / fps, 1), activity=[round(float(x), 3) for x in mv],
                mean=round(float(mv.mean()), 3), first=round(float(mv[:k].mean()), 3), second=round(float(mv[k:].mean()), 3),
                notes=['鏡頭晃動太大，活動量不可靠'] if shake > .3 else [])
