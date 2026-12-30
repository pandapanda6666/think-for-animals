"""人 → 非人動物:合成聲音與對照聲,並套用物種聽覺範圍與音量上限。"""
import io, wave
import numpy as np

SR = 44100
# 播放頻段 = 該物種聽得到(60 dB 級)∩ 一般喇叭放得出來 ∩ 避開刺耳的高頻
BAND = dict(cat=(150, 9000), dog=(150, 8000), chicken=(150, 5000))
RMS_DB, PEAK_DB = -28.0, -12.0          # 檔案本身的電平上限;實際音量還要看喇叭,介面會提醒


def _t(d): return np.arange(int(d * SR)) / SR


def _tone(f, amp, harm=(1,)):
    """f, amp:逐點頻率與振幅;harm:各泛音比例"""
    ph = 2 * np.pi * np.cumsum(f) / SR
    return amp * sum(a * np.sin(ph * (i + 1)) for i, a in enumerate(harm)) / sum(harm)


def _bump(n, a=.2, r=.4):
    e = np.ones(n); i, j = max(1, int(n * a)), max(1, int(n * r))
    e[:i] = .5 - .5 * np.cos(np.pi * np.arange(i) / i); e[-j:] = .5 + .5 * np.cos(np.pi * np.arange(j) / j)
    return e


def _seq(notes, gaps):
    out = []
    for n, g in zip(notes, gaps):
        out += [n, np.zeros(int(g * SR))]
    return np.concatenate(out)


def cat_trill(r):
    def one(d, lo, hi):
        t = _t(d); f = lo + (hi - lo) * (t / d) ** 1.3
        am = 1 - .55 * (.5 + .5 * np.sin(2 * np.pi * 27 * t))
        return _tone(f, _bump(len(t)) * am, (1, .5, .28, .12))
    return _seq([one(.42, 330, 520), one(.5, 340, 580)], [.55, .1])


def cat_calm(r):
    """呼嚕節奏(每秒約 23 下)托著慢速滑音,約 8 秒"""
    t = _t(8); p = (.5 + .5 * np.sin(2 * np.pi * 23 * t)) ** 3
    n = np.cumsum(r.standard_normal(len(t))); n -= np.convolve(n, np.ones(300) / 300, 'same'); n /= np.abs(n).max()
    breath = .6 + .4 * np.sin(2 * np.pi * t / 2.6)
    purr = (.5 * n + .5 * np.sin(2 * np.pi * 184 * t)) * p * breath
    f = 420 * 2 ** (.25 * np.sin(2 * np.pi * t / 4) + .1 * np.sin(2 * np.pi * t / 1.7))
    return purr + .35 * _tone(f, .5 + .5 * np.sin(2 * np.pi * t / 4 - 1.5), (1, .25, .08))


def dog_come(r):
    """短、快速重複、音高上揚"""
    def one():
        t = _t(.13); return _tone(900 + 700 * t / .13, _bump(len(t), .15, .3), (1, .15))
    return _seq([one() for _ in range(4)], [.09, .09, .09, .1])


def dog_settle(r):
    """單一、長、音高下滑"""
    t = _t(1.3); return _tone(750 * 2 ** (-.8 * t / 1.3), _bump(len(t), .2, .5), (1, .2, .05))


def _cluck(r, d, f0, down):
    t = _t(d); f = f0 * 2 ** (-down * t / d)
    x = _tone(f, _bump(len(t), .1, .6), (1, .7, .5, .3, .15))
    return x + .12 * r.standard_normal(len(t)) * _bump(len(t), .05, .7)


def hen_food(r):
    g = [.13] * 7 + [.1]
    return _seq([_cluck(r, .07, 420 * r.uniform(.93, 1.07), .35) for _ in g], g)


def hen_cluck(r):
    g = [.38] * 4 + [.1]
    return _seq([_cluck(r, .06, 300 * r.uniform(.95, 1.05), .25) for _ in g], g)


SYNTH = {f.__name__: f for f in (cat_trill, cat_calm, dog_come, dog_settle, hen_food, hen_cluck)}


def shape(x, species):
    """限頻、淡入淡出、電平上限"""
    lo, hi = BAND.get(species, (60, 8000))
    n = len(x); X = np.fft.rfft(x); f = np.fft.rfftfreq(n, 1 / SR)
    X *= 1 / np.sqrt(1 + (lo / np.maximum(f, 1)) ** 8) / np.sqrt(1 + (f / hi) ** 12)
    x = np.fft.irfft(X, n)
    k = min(int(.06 * SR), n // 4); w = np.linspace(0, 1, k) ** 2; x[:k] *= w; x[-k:] *= w[::-1]
    act = np.abs(x) > np.abs(x).max() * .02
    x *= 10 ** (RMS_DB / 20) / (np.sqrt((x[act] ** 2).mean()) + 1e-9)
    pk = 10 ** (PEAK_DB / 20)
    return x * min(1, pk / (np.abs(x).max() + 1e-9))


def placebo(x, r):
    """對照聲:相同長度、相同音量起伏、相同整體頻譜的噪音,只拿掉旋律與音高結構"""
    X = np.abs(np.fft.rfft(x)); k = max(9, len(X) // 60); X = np.convolve(X, np.ones(k) / k, 'same')
    n = np.fft.irfft(X * np.exp(2j * np.pi * r.random(len(X))), len(x))
    w = int(.012 * SR); sm = lambda z: np.sqrt(np.convolve(z ** 2, np.ones(w) / w, 'same') + 1e-14)
    return n / sm(n) * sm(x)


def wav(x):
    b = io.BytesIO()
    with wave.open(b, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    return b.getvalue()


def render(kind, species, control=False, voice=None, seed=None):
    r = np.random.default_rng(seed)
    x = np.asarray(voice, float) if voice is not None else SYNTH[kind](r)
    x = shape(x, species)
    if control:
        x = shape(placebo(x, r), species)
    return x


def wav16(x):
    """學習用的原音片段,16 kHz"""
    b = io.BytesIO()
    with wave.open(b, 'wb') as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())
    return b.getvalue()
