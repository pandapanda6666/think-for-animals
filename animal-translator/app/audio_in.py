"""聲音 → 數字特徵 → 物種與叫聲類型。全部在本機 CPU 上算。
特徵 = Whisper-tiny 編碼器(OpenAI,Apache-2.0,原本就在這台電腦)的內部表示 + 傳統聲學量測。
Whisper 只當「耳朵」用，不做語音轉文字。"""
import json, math, subprocess, threading
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / 'models'
SR = 16000
NOWIN = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def ffmpeg_exe():
    import shutil
    p = shutil.which('ffmpeg')
    if p:
        return p
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def decode(path, sr=SR, max_s=60):
    r = subprocess.run([ffmpeg_exe(), '-v', 'error', '-nostdin', '-i', str(path), '-vn', '-t', str(max_s),
                        '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                       capture_output=True, creationflags=NOWIN, timeout=60)
    x = np.frombuffer(r.stdout, np.float32).copy()
    if not len(x):
        raise ValueError('檔案裡讀不到聲音')
    return x


def blocks(path, sr=SR, block=20):
    """整段讀完，不限長度；每次只放 20 秒在記憶體裡。"""
    p = subprocess.Popen([ffmpeg_exe(), '-v', 'error', '-nostdin', '-i', str(path), '-vn', '-ac', '1', '-ar', str(sr), '-f', 'f32le', '-'],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, creationflags=NOWIN)
    try:
        while b := p.stdout.read(block * sr * 4):
            yield np.frombuffer(b[:len(b) // 4 * 4], np.float32).copy()
    finally:
        p.stdout.close(); p.kill(); p.wait()


# ---------- Whisper 編碼器(只用 torch,省去 transformers 的啟動時間) ----------
class Encoder:
    def __init__(self):
        import torch
        from safetensors.torch import load_file
        torch.set_num_threads(2)
        self.t = torch
        self.w = load_file(str(MODELS / 'whisper_tiny_encoder.safetensors'))
        self.f = torch.from_numpy(np.load(MODELS / 'mel_filters.npz')['f'].astype(np.float32))
        self.win = torch.hann_window(400)

    def hidden(self, x):
        t, w, F = self.t, self.w, self.t.nn.functional
        with t.inference_mode():
            a = t.from_numpy(np.asarray(x, np.float32))
            s = t.stft(a, 400, 160, window=self.win, return_complex=True)[..., :-1].abs() ** 2
            m = self.f.T @ s
            m = t.clamp(m, min=1e-10).log10()
            m = (t.maximum(m, m.max() - 8) + 4) / 4
            h = F.gelu(F.conv1d(m[None], w['conv1.weight'], w['conv1.bias'], padding=1))
            h = F.gelu(F.conv1d(h, w['conv2.weight'], w['conv2.bias'], stride=2, padding=1))
            h = h[0].T
            h = h + w['embed_positions.weight'][:len(h)]
            out = []
            for i in range(4):
                p = f'layers.{i}.'
                lin = lambda n, z: F.linear(z, w[p + n + '.weight'], w.get(p + n + '.bias'))
                ln = lambda n, z: F.layer_norm(z, (384,), w[p + n + '.weight'], w[p + n + '.bias'])
                z = ln('self_attn_layer_norm', h)
                q, k, v = (lin('self_attn.' + n, z).view(-1, 6, 64).transpose(0, 1) for n in ('q_proj', 'k_proj', 'v_proj'))
                z = F.scaled_dot_product_attention(q, k, v).transpose(0, 1).reshape(-1, 384)
                h = h + lin('self_attn.out_proj', z)
                h = h + lin('fc2', F.gelu(lin('fc1', ln('final_layer_norm', h))))
                out.append(h)
            return [o.numpy() for o in out]


_enc = None
_lock = threading.Lock()


def encoder():
    global _enc
    with _lock:
        if _enc is None:
            _enc = Encoder()
        return _enc


# ---------- 傳統聲學量測 ----------
def frames(x, n=512, h=160):
    if len(x) < n:
        x = np.pad(x, (0, n - len(x)))
    return np.lib.stride_tricks.sliding_window_view(x, n)[::h]


def pitch(x, lo=70, hi=2500):
    """自相關估基頻；回傳每格 (Hz, 週期性 0~1)。"""
    f = frames(x, 1024, 320).astype(np.float64)
    f = (f - f.mean(1, keepdims=True)) * np.hanning(1024)
    S = np.abs(np.fft.rfft(f, 2048)) ** 2
    ac = np.fft.irfft(S)[:, :1024]
    wn = np.fft.irfft(np.abs(np.fft.rfft(np.hanning(1024), 2048)) ** 2)[:1024]
    ac = ac / (ac[:, :1] + 1e-12) / np.maximum(wn / wn[0], .1)
    a, b = int(SR / hi), int(SR / lo)
    # 先跳過 0 延遲那座山(第一次掉到 0.3 以下之前都不算)，再找第一個接近最高的峰
    low = np.argmax(ac < .3, axis=1)
    low[~(ac < .3).any(1)] = 1023
    lag = np.arange(1024)
    seg = np.where((lag >= np.maximum(low, a)[:, None]) & (lag < b), ac, 0)
    best = seg.max(1)
    idx = np.array([np.argmax(r >= .9 * m) if m > 0 else 1 for r, m in zip(seg, best)])
    for i, k in enumerate(idx):
        while k + 1 < b and seg[i, k + 1] > seg[i, k]:
            k += 1
        idx[i] = k
    return SR / np.maximum(idx, 1), np.clip(best, 0, 1)


def measure(x):
    f = frames(x) * np.hanning(512)
    P = np.abs(np.fft.rfft(f)) ** 2 + 1e-12
    fr = np.fft.rfftfreq(512, 1 / SR)
    e = P.sum(1)
    act = e > e.max() * 1e-3
    A = P[act].mean(0)
    A /= A.sum()
    cen = float((A * fr).sum())
    flat = float(np.exp(np.log(P[act]).mean(1)).mean() / P[act].mean())
    hz, per = pitch(x)
    pe = frames(x, 1024, 320)
    pe = (pe ** 2).sum(1)
    ok = (per > .6) & (pe > pe.max() * 1e-3)
    f0 = float(np.median(hz[ok])) if ok.any() else 0.
    slope = 0.
    if ok.sum() >= 4:
        k = np.flatnonzero(ok)
        slope = float(np.polyfit((k - k[0]) * .02, np.log2(hz[ok]), 1)[0])
    env = np.sqrt(e)
    env = env / env.max()
    # 包絡線的起伏速率：呼嚕約 20~30 次/秒，連續吠叫約 2~5 次/秒
    fine = np.abs(x)
    k = SR // 200
    fine = fine[:len(fine) // k * k].reshape(-1, k).mean(1)
    M = np.abs(np.fft.rfft((fine - fine.mean()) * np.hanning(len(fine)), 1024)) ** 2
    mf = np.fft.rfftfreq(1024, 1 / 200)
    tot = M[mf > 1].sum() + 1e-12
    am = [float(M[(mf >= a) & (mf < b)].sum() / tot) for a, b in ((1, 4), (4, 10), (10, 18), (18, 35), (35, 80))]
    amp = float(mf[(mf > 1)][np.argmax(M[mf > 1])])
    bands = [float(A[(fr >= a) & (fr < b)].sum()) for a, b in
             ((0, 150), (150, 300), (300, 600), (600, 1200), (1200, 2400), (2400, 4000), (4000, 8001))]
    return dict(duration=len(x) / SR, centroid=cen, flatness=flat, f0=f0, voiced=float(ok.mean()), slope=slope,
                periodicity=float(np.median(per)), attack=float(np.argmax(env) / len(env)), am=am, am_peak=amp, bands=bands)


def vector(x):
    x = x / (np.abs(x).max() + 1e-9) * .5
    m = measure(x)
    pad = np.concatenate([x, np.zeros(max(0, SR // 2 - len(x)), np.float32)]).astype(np.float32)
    H = encoder().hidden(pad)
    n = max(2, math.ceil(len(x) / 320))
    emb = np.concatenate([np.concatenate([h[:n].mean(0), h[:n].std(0)]) for h in H[1:3]])
    hand = np.array([math.log(m['duration'] + .05), math.log(m['centroid'] + 50), math.log(m['flatness'] + 1e-5),
                     math.log(m['f0'] + 50), m['voiced'], np.clip(m['slope'], -8, 8) / 4, m['periodicity'], m['attack'],
                     *m['am'], *[math.log(b + 1e-4) for b in m['bands']]], np.float32)
    return np.concatenate([emb, hand]), m


def segments(x, max_len=2.5, min_len=.06):
    """切出有聲音的片段；回傳 (起點秒, 片段)。"""
    x = x - x.mean()
    n = 320
    e = np.sqrt((x[:len(x) // n * n].reshape(-1, n) ** 2).mean(1)) if len(x) >= n else np.array([0.])
    if not len(e) or e.max() < 10 ** (-60 / 20):
        return []
    floor = np.percentile(e, 15)
    th = max(floor * 2.5 if floor * 2.5 < e.max() * .6 else e.max() * .05, e.max() * .04)
    on = e > th
    k = np.flatnonzero(on)
    if not len(k):
        return []
    runs, s, p = [], k[0], k[0]
    for i in k[1:]:
        if i - p > 9:                       # 靜音超過 0.18 秒就算下一聲
            runs.append((s, p + 1)); s = i
        p = i
    runs.append((s, p + 1))
    out = []
    for a, b in runs:
        a, b = max(0, a - 1), min(len(e), b + 2)
        while b - a > 0:
            c = min(b, a + int(max_len * SR / n))
            if (c - a) * n / SR >= min_len:
                out.append((a * n / SR, x[a * n:c * n], float(e[a:c].max())))
            a = c
    # 太多段時留最大聲的 12 段，控制運算量
    out = sorted(sorted(out, key=lambda r: -r[2])[:12], key=lambda r: r[0])
    return [(t, s) for t, s, _ in out]


# ---------- 分類(第二版:AST 表示 + 自己訓練的線性分類) ----------
class Heads:
    def __init__(self, path=MODELS / 'sound_heads2.npz'):
        z = np.load(path, allow_pickle=False); self.h = {}
        for k in z.files:
            n, a = k.split('|'); self.h.setdefault(n, {})[a] = z[k]

    def __call__(self, name, v):
        """回傳 ({標籤: 機率}, 作答門檻)"""
        h = self.h[name]
        z = ((v - h['mu']) / h['sd'] @ h['W'].T + h['b']) / float(h['T'])
        p = np.exp(z - z.max()); p /= p.sum()
        return {str(l): float(q) for l, q in zip(h['labels'], p)}, float(h['th'])


_heads = None


def heads():
    global _heads
    if _heads is None: _heads = Heads()
    return _heads


def joined(segs, max_s=5.):
    """把有聲音的片段接起來，最多 5 秒，音量調成一致"""
    g = np.zeros(1600, np.float32)
    x = np.concatenate([q for _, s in segs for q in (s, g)])[:int(max_s * SR)]
    return x / (np.abs(x).max() + 1e-9) * .5


def analyse(path):
    n = clip = 0; sq = 0.; found = []
    for x in blocks(path):
        # 每 20 秒各自找聲音，再從整段錄音留最大聲的 12 段
        found += [(n / SR + t, s) for t, s in segments(x)]
        found = sorted(found, key=lambda r: -float(np.sqrt((r[1] ** 2).mean())))[:12]
        n += len(x); clip += int((np.abs(x) > .985).sum()); sq += float((x.astype(np.float64) ** 2).sum())
    if not n: raise ValueError('檔案裡讀不到聲音')
    segs = sorted(found, key=lambda r: r[0])
    dbfs = 20 * math.log10(math.sqrt(sq / n) + 1e-9)
    res = dict(seconds=round(n / SR, 2), level_dbfs=round(dbfs, 1), clipped=clip / n > .002, segments=[])
    if not segs:
        return res
    import nets
    v, _ = nets.ast()(joined(segs)); H = heads()
    res['heads'] = {n: H(n, v) for n in H.h}
    res['segments'] = [dict(start=round(t, 2), length=round(len(s) / SR, 2)) for t, s in segs]
    res['vec'] = v
    res['clip'] = max((s for _, s in segs), key=lambda s: float((s ** 2).sum()))[:6 * SR]
    res['measure'] = measure(max((s for _, s in segs), key=lambda s: float((s ** 2).sum())))
    return res
