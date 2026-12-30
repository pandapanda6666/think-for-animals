"""圖像 → 線索。自動部分:CLIP 認物種、影片活動量。姿勢由人勾選,再套用文獻規則。"""
import subprocess
from pathlib import Path
import cv2
import numpy as np
from audio_in import MODELS, ffmpeg_exe, NOWIN

cv2.setNumThreads(2)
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
    return dict(type='image', notes=n)


def see(p):
    """CLIP 看照片認物種。沒有模型就回傳 None。姿勢試過但不夠準,所以不用。"""
    if not (MODELS / 'clip' / 'vision.safetensors').exists(): return None
    import nets
    m = nets.clip(); e = m(read_image(p))
    def ask(g):
        z = 100 * m.text[g] @ e; q = np.exp(z - z.max()); q /= q.sum()
        return {str(n): round(float(v), 3) for n, v in zip(m.text[g + '|names'], q)}
    s = ask('species'); top = max(s, key=s.get)
    return dict(species=top, p=s[top])


def see_video(p, seconds, tmp):
    """從影片抽三張畫面認物種,取多數"""
    import os, tempfile
    R = []
    for k in (.2, .5, .8):
        fd, f = tempfile.mkstemp(suffix='.jpg', dir=tmp); os.close(fd)
        try:
            subprocess.run([ffmpeg_exe(), '-v', 'error', '-nostdin', '-y', '-ss', f'{seconds * k:.2f}', '-i', str(p), '-frames:v', '1', f], creationflags=NOWIN, timeout=60)
            if os.path.getsize(f): R.append(see(f))
        finally: os.unlink(f)
    R = [r for r in R if r]
    if not R: return None
    n = [r['species'] for r in R]; top = max(set(n), key=n.count)
    return dict(species=top, p=float(np.mean([r['p'] for r in R if r['species'] == top])) * n.count(top) / len(n))


def look_video(p, fps=5, w=160, h=120):
    """整部看完，不限長度；一次只放一張畫面在記憶體裡。"""
    q = subprocess.Popen([ffmpeg_exe(), '-v', 'error', '-nostdin', '-i', str(p), '-an', '-vf', f'fps={fps},scale={w}:{h}',
                          '-pix_fmt', 'gray', '-f', 'rawvideo', '-'], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NOWIN)
    mv, last = [], None
    try:
        while len(b := q.stdout.read(w * h)) == w * h:
            f = cv2.GaussianBlur(np.frombuffer(b, np.uint8).reshape(h, w), (5, 5), 0).astype(np.float32)
            if last is not None: mv.append(float((np.abs(f - last) > 12).mean()))
            last = f
    finally:
        q.stdout.close(); q.kill(); q.wait()
    if len(mv) < 2: raise ValueError('讀不到這段影片')
    mv = np.array(mv); step = max(1, len(mv) // 300)
    # 整個畫面都在變，多半是鏡頭晃動，不能當成動物的活動
    shake = float((mv > .45).mean())
    k = len(mv) // 2
    return dict(type='video', per_s=fps / step, seconds=round((len(mv) + 1) / fps, 1), activity=[round(float(x), 3) for x in mv[::step]],
                mean=round(float(mv.mean()), 3), first=round(float(mv[:k].mean()), 3), second=round(float(mv[k:].mean()), 3),
                notes=['鏡頭晃動太大，活動量不可靠'] if shake > .3 else [])
