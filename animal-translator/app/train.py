"""訓練與評估聲音分類頭。用法:
  python app/train.py <樣本資料夾> [--save]
樣本資料夾：每個子資料夾一個標籤，檔名用「群組__檔名」；同一群組(同一隻/同一套錄音)不會同時出現在訓練與測試。
訓練用的錄音不隨程式附上，只存學到的權重。"""
import sys, json, collections
from pathlib import Path
import numpy as np
import audio_in as A

EXT = {'.wav', '.ogg', '.mp3', '.flac', '.m4a'}


def augment(x, r):
    n = len(x)
    k = 2 ** r.uniform(-.2, .2)
    x = np.interp(np.arange(0, n - 1, k), np.arange(n), x).astype(np.float32)
    rms = np.sqrt((x ** 2).mean()) + 1e-9
    w = r.standard_normal(len(x) + 8)
    if r.random() < .5:
        w = np.cumsum(w) * .02; w -= np.convolve(w, np.ones(400) / 400, 'same')
    w = w[:len(x)]
    x = x + w / (w.std() + 1e-9) * rms * 10 ** (-r.uniform(12, 40) / 20)
    if r.random() < .4:                      # 模擬手機喇叭/麥克風的頻寬
        X = np.fft.rfft(x); f = np.fft.rfftfreq(len(x), 1 / A.SR)
        X *= 1 / np.sqrt(1 + (r.uniform(120, 400) / np.maximum(f, 1)) ** 4) / np.sqrt(1 + (f / r.uniform(3500, 8000)) ** 6)
        x = np.fft.irfft(X, len(x))
    return x.astype(np.float32)


def machine_sounds(r, n=60):
    """合成的非動物聲(純音、掃頻、噪音、電流聲、嗶聲)，教模型不要把它們當成動物"""
    out = []
    for i in range(n):
        m = int(A.SR * r.uniform(.3, 1.8)); t = np.arange(m) / A.SR; f = 2 ** r.uniform(6.5, 12); k = i % 6
        x = [lambda: np.sin(6.283 * f * t), lambda: np.sin(6.283 * f * (t + r.uniform(-.3, .6) * t * t)), lambda: r.standard_normal(m),
             lambda: np.convolve(r.standard_normal(m), np.ones(int(r.integers(3, 40))), 'same'),
             lambda: np.sign(np.sin(6.283 * r.choice([50, 60, 100, 120]) * t)) + .1 * r.standard_normal(m),
             lambda: np.sin(6.283 * f * t) * (np.sin(6.283 * r.uniform(2, 8) * t) > 0)][k]()
        e = np.ones(m) if r.random() < .5 else np.hanning(m)
        x = x * e; out.append(((x / np.abs(x).max() * .4).astype(np.float32), f'other:synth{k}'))
    return out


def load(d, n_aug=3):
    rows = []
    r = np.random.default_rng(0)
    for lab in sorted(p for p in Path(d).iterdir() if p.is_dir()):
        for f in sorted(lab.iterdir()):
            if f.suffix.lower() not in EXT:
                continue
            for _, s in A.segments(A.decode(f, max_s=20))[:4]:
                fid = lab.name + '/' + f.name
                rows.append((A.vector(s)[0], lab.name, lab.name + ':' + f.name.split('__')[0], fid, 0))
                for _ in range(n_aug):
                    rows.append((A.vector(augment(s, r))[0], lab.name, lab.name + ':' + f.name.split('__')[0], fid, 1))
    for j, (x, g) in enumerate(machine_sounds(r)):
        rows.append((A.vector(x)[0], 'other', g, f'synth{j}', 2))      # 2=合成：只幫助訓練，不算進準確率
    X = np.array([q[0] for q in rows]); return (X, *[np.array([q[i] for q in rows]) for i in range(1, 5)])


def fit(X, y, C=.003):
    from sklearn.linear_model import LogisticRegression
    mu, sd = X.mean(0), X.std(0) + 1e-3
    m = LogisticRegression(C=C, max_iter=600, class_weight='balanced').fit(np.clip((X - mu) / sd, -6, 6), y)
    return dict(mu=mu, sd=sd, W=m.coef_, b=m.intercept_, labels=m.classes_)


def logits(h, X):
    return np.clip((X - h['mu']) / h['sd'], -6, 6) @ h['W'].T + h['b']


def soft(z, T):
    p = np.exp((z - z.max(1, keepdims=True)) / T); return p / p.sum(1, keepdims=True)


def cv(X, y, g, fid, aug, k=5):
    from sklearn.model_selection import StratifiedGroupKFold
    labs = np.unique(y); Z = np.zeros((len(y), len(labs)))
    for tr, te in StratifiedGroupKFold(k, shuffle=True, random_state=1).split(X, y, g):
        h = fit(X[tr], y[tr])
        c = [int(np.flatnonzero(labs == l)[0]) for l in h['labels']]
        q = np.full((len(te), len(labs)), -20.); q[:, c] = logits(h, X[te]); Z[te] = q
    return labs, Z


def report(labs, P, y, title):
    pred = labs[P.argmax(1)]
    rec = {str(l): [int(((pred == l) & (y == l)).sum()), int((y == l).sum())] for l in np.unique(y)}
    out = dict(n=len(y), accuracy=round(float((pred == y).mean()), 3),
               balanced=round(float(np.mean([a / b for a, b in rec.values()])), 3), per_class=rec,
               confusion={f'{a}→{b}': int(c) for (a, b), c in collections.Counter(zip(y, pred)).items() if a != b})
    print('\n==', title); print(json.dumps(out, ensure_ascii=False, indent=1)); return out


if __name__ == '__main__':
    if sys.argv[1].endswith('.npz'):
        z = np.load(sys.argv[1]); X, y, g, fid, aug = (z[k] for k in 'Xygfa')
    else:
        X, y, g, fid, aug = load(sys.argv[1], 2)
        np.savez(str(Path(sys.argv[1]).parent / 'feat.npz'), X=X, y=y, g=g, f=fid, a=aug)
    print('片段', int((aug == 0).sum()), '含擾動', len(y), {str(k): int(v) for k, v in zip(*np.unique(y[aug == 0], return_counts=True))})
    labs, Z = cv(X, y, g, fid, aug)
    yi = np.searchsorted(labs, y)
    Ts = np.linspace(.4, 4, 37)
    T = float(Ts[np.argmin([-np.log(soft(Z, t)[np.arange(len(y)), yi] + 1e-9).mean() for t in Ts])])
    P = soft(Z, T); c = aug == 0
    res = dict(T=T, clean=report(labs, P[c], y[c], '分組交叉驗證，原始片段'), noisy=report(labs, P[aug == 1], y[aug == 1], '分組交叉驗證，加噪音片段'))
    # 物種層級(與程式實際作答規則相同：物種機率 ≥ 0.75 才作答)
    fam = lambda v: np.array([str(q).split('_')[0] for q in v]); fl = fam(labs); us = np.unique(fl)
    S = np.stack([P[:, fl == u].sum(1) for u in us], 1); sp = us[S.argmax(1)]; fy = fam(y); ans = (S.max(1) >= .75) & c
    res['species'] = dict(all=round(float((sp == fy)[c].mean()), 3), answered=round(float(ans.sum() / c.sum()), 3), when_answered=round(float((sp == fy)[ans].mean()), 3), n=int(c.sum()))
    # 使用者已指定物種時，只在該物種的叫聲裡選
    m = aug == 2; res['synthetic_rejected'] = [int((S[m][:, us == 'other'][:, 0] >= S[m].max(1)).sum()), int(m.sum())]; print('合成聲歸到其他', res['synthetic_rejected'])
    kn = {}
    for u in us:
        if u != 'other':
            i = c & (fy == u); q = np.where(fl == u, P[i], 0); kn[str(u)] = [int((labs[q.argmax(1)] == y[i]).sum()), int(i.sum())]
    res['known_species'] = kn; print('物種', res['species'], '已知物種時', kn)
    for th in (.5, .6, .7, .8):
        k = P.max(1) >= th; print('門檻', th, '有作答', round(float(k.mean()), 3), '答對', round(float((labs[P.argmax(1)] == y)[k].mean()), 3))
        res[f'th{th}'] = [round(float(k.mean()), 3), round(float((labs[P.argmax(1)] == y)[k].mean()), 3)]
    if '--save' in sys.argv:
        h = fit(X, y); np.savez(A.MODELS / 'sound_head.npz', T=T, **{k: (v.astype(str) if k == 'labels' else v.astype(np.float32)) for k, v in h.items()})
        (A.ROOT / 'data' / 'accuracy_cv.json').write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding='utf8'); print('已存', T)
