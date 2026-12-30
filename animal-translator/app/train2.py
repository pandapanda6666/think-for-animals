"""第二版聲音分類:AST 表示 + 小型線性分類。
python app/train2.py <ast_feat.npz> <ast_meta.json> [--save]
切分原則:ESC-50 用官方 5 組(同一來源錄音在同一組),CatMeows 以「貓」為單位。
每一輪:3 組訓練、1 組挑設定與門檻、1 組測試;測試組從不參與挑選。"""
import json, sys
from collections import Counter
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression

SPS = np.array(['cat', 'chicken', 'dog', 'other'])


def fit(X, y, C, sw=None):
    mu, sd = X.mean(0), X.std(0) + 1e-3
    m = LogisticRegression(C=C, max_iter=400, class_weight='balanced').fit((X - mu) / sd, y, sample_weight=sw)
    W, b = m.coef_, m.intercept_
    if len(m.classes_) == 2: W, b = np.r_[-W, W] / 2, np.r_[-b, b] / 2
    return dict(mu=mu, sd=sd, W=W, b=b, labels=m.classes_, T=1.)


def prob(h, X):
    z = ((X - h['mu']) / h['sd'] @ h['W'].T + h['b']) / h['T']
    p = np.exp(z - z.max(1, keepdims=True)); return p / p.sum(1, keepdims=True)


def temper(h, X, y):
    yi = np.searchsorted(h['labels'], y); best = (9e9, 1.)
    for T in np.geomspace(.3, 6, 30):
        h['T'] = T; best = min(best, (-np.log(prob(h, X)[np.arange(len(y)), yi] + 1e-9).mean(), T))
    h['T'] = float(best[1]); return best[0]


def pick_th(p, ok, goal):
    """在調整組上找最低門檻,使作答的正確率達到目標;達不到就回傳 1(不作答)"""
    for t in np.arange(.5, 1., .02):    # 至少要過半才作答
        k = p >= t
        if k.sum() >= 8 and ok[k].mean() >= goal: return float(t)
    return 1.01


def rotate(X, y, fold, extra=None, Cs=(.0003, .001, .003, .01), goal=.95, w=None):
    n = fold.max(); P = np.zeros((len(y), len(np.unique(y)))); th = np.zeros(len(y)); info = []
    w = np.ones(len(y)) if w is None else w
    for k in range(1, n + 1):
        te, dv = fold == k, fold == k % n + 1; tr = ~te & ~dv
        Xt, yt, wt = (X[tr], y[tr], w[tr]) if extra is None else (np.r_[X[tr], extra[0]], np.r_[y[tr], extra[1]], np.r_[w[tr], extra[2]])
        best = min(((lambda h: (temper(h, X[dv], y[dv]), C, h))(fit(Xt, yt, C, wt)) for C in Cs), key=lambda q: q[0])
        h = best[2]; q = prob(h, X[dv]); t = pick_th(q.max(1), h['labels'][q.argmax(1)] == y[dv], goal)
        P[te] = prob(h, X[te]); th[te] = t; info.append((best[1], round(h['T'], 2), round(t, 2)))
    return P, th, info


def ci(a, n):
    if not n: return [0, 1]
    z = 1.96; p = a / n; d = 1 + z * z / n; c = (p + z * z / 2 / n) / d; r = z * np.sqrt(p * (1 - p) / n + z * z / 4 / n / n) / d
    return [round(float(c - r), 3), round(float(c + r), 3)]


def folds_by_group(g, y, n=5, seed=0):
    from sklearn.model_selection import StratifiedGroupKFold
    f = np.zeros(len(g), int)
    for i, (_, te) in enumerate(StratifiedGroupKFold(n, shuffle=True, random_state=seed).split(g, y, g)): f[te] = i + 1
    return f


def main():
    z = np.load(sys.argv[1]); V, W = z['V'], z['W']; M = json.load(open(sys.argv[2], encoding='utf8')); save = '--save' in sys.argv
    A = lambda k: np.array([m[k] for m in M]); S, sp, cls, g, fo = A('set'), A('sp'), A('cls'), A('group'), A('fold').astype(int)
    R = {}; heads = {}
    # ---- 1. 物種
    e, c, gm, x = S == 'esc', S == 'meow', S == 'game', S == 'ext'
    fold = fo.copy(); fold[c] = folds_by_group(g[c], cls[c])
    main_ = e | c; w = np.where(c, .15, 1.)                      # 貓叫太多,降低權重
    P, th, info = rotate(V[main_], sp[main_], fold[main_], (V[gm], sp[gm], np.full(gm.sum(), .3)), w=w[main_])
    pr = SPS[P.argmax(1)]; a = P.max(1) >= th; y = sp[main_]; E_ = e[main_]
    def table(k, pr, a):
        r = {}
        for s in SPS:
            q = k & (y == s)
            if q.any(): r[str(s)] = dict(n=int(q.sum()), forced=int((pr[q] == s).sum()), answered_right=int(((pr == s) & a)[q].sum()), answered_wrong=int(((pr != s) & a)[q].sum()))
        return r
    R['species_esc'] = table(E_, pr, a); R['species_heldout_cats'] = table(~E_, pr, a)
    R['esc_mistakes'] = {f'{q}>{v}': n for (q, v), n in Counter((q, v) for q, yy, v in zip(cls[main_][E_], y[E_], pr[E_]) if yy != v).items()}
    old = np.array([m.get('old_sp') or ('dog' if (m.get('old') or '').startswith('是狗') else 'cat' if (m.get('old') or '').startswith('是貓') else 'chicken' if (m.get('old') or '').startswith('是雞') else 'other' if '不像' in (m.get('old') or '') else '') for m in M])
    R['old_esc'] = table(E_, old[main_], old[main_] != ''); R['old_heldout_cats'] = table(~E_, old[main_], old[main_] != '')
    R['species_info'] = info
    C = float(np.median([i[0] for i in info])); T_ = float(np.median([i[1] for i in info])); t_sp = float(np.median([i[2] for i in info]))
    k = main_ | gm; h = fit(V[k], sp[k], C, np.where(c, .15, np.where(gm, .3, 1.))[k]); h['T'] = T_; h['th'] = t_sp; heads['species'] = h
    q = prob(h, V[x]); px = SPS[q.argmax(1)]; ax = q.max(1) >= t_sp
    R['external'] = {n: {s: dict(n=int((sp[x] == s).sum()), right=int(((p == s) & o)[sp[x] == s].sum()), wrong=int(((p != s) & o)[sp[x] == s].sum())) for s in ('dog', 'cat', 'other')}
                     for n, p, o in (('new', px, ax), ('old', old[x], old[x] != ''))}
    # ---- 2. 雞:咯咯或啼叫
    k = e & (sp == 'chicken'); P, th, info = rotate(V[k], cls[k], fold[k], goal=.9); p = np.unique(cls[k])[P.argmax(1)]; a = P.max(1) >= th
    R['chicken_type'] = {s: [int((p[cls[k] == s] == s).sum()), int((cls[k] == s).sum())] for s in ('hen', 'rooster')}; R['chicken_type']['answered'] = [int(((p == cls[k]) & a).sum()), int(a.sum())]
    h = fit(V[k], np.where(cls[k] == 'hen', 'chicken_cluck', 'chicken_crow'), float(np.median([i[0] for i in info]))); h['T'] = float(np.median([i[1] for i in info])); h['th'] = float(np.median([i[2] for i in info])); heads['chicken'] = h
    # ---- 3. 貓狗叫聲類型(樣本仍是原本那批)
    for s in ('dog', 'cat'):
        k = gm & (sp == s); n = 5 if s == 'dog' else 3; f = folds_by_group(g[k], cls[k], n); lab = np.unique(cls[k]); R[s + '_type'] = {}
        for nm, X in (('AST', V), ('Whisper', W), ('兩者', np.c_[V, W])):
            P, th, info = rotate(X[k], cls[k], f, goal=.85); p = lab[P.argmax(1)]; a = P.max(1) >= th
            R[s + '_type'][nm] = dict(right=int((p == cls[k]).sum()), n=int(k.sum()), balanced=round(float(np.mean([(p[cls[k] == l] == l).mean() for l in lab])), 3), per={str(l): [int((p[cls[k] == l] == l).sum()), int((cls[k] == l).sum())] for l in lab},
                                      answered=[int(((p == cls[k]) & a).sum()), int(a.sum())], info=info)
        h = fit(V[k], cls[k], float(np.median([i[0] for i in R[s + '_type']['AST']['info']]))); h['T'] = float(np.median([i[1] for i in R[s + '_type']['AST']['info']])); h['th'] = min(.9, float(np.median([i[2] for i in R[s + '_type']['AST']['info']]))); heads[s] = h
    # 真實錄音驗證(完全沒參與類型訓練):CatMeows 全是喵叫;ESC-50 的狗類別是「狗叫」、貓類別是「貓」,沒有細分類型
    R['type_on_real'] = {}
    for n, s, k in (('CatMeows', 'cat', c), ('ESC cat', 'cat', e & (sp == 'cat')), ('ESC dog', 'dog', e & (sp == 'dog'))):
        q = prob(heads[s], V[k]); p = heads[s]['labels'][q.argmax(1)]; a = q.max(1) >= heads[s]['th']
        R['type_on_real'][n] = dict(n=int(k.sum()), answered={str(l): int(((p == l) & a).sum()) for l in heads[s]['labels']}, refused=int((~a).sum()))
    # ---- 4. 喵叫情境:每一輪測試的貓都沒聽過
    k = c; f = folds_by_group(g[k], cls[k], 7); lab = np.unique(cls[k]); best = {}
    for nm, X in (('AST', V), ('Whisper', W), ('兩者', np.c_[V, W])):
        cnt = Counter(g[k]); ww = np.array([1 / np.sqrt(cnt[q]) for q in g[k]])
        P, th, info = rotate(X[k], cls[k], f, goal=.7, w=ww); p = lab[P.argmax(1)]; a = P.max(1) >= th; rec = [(p[cls[k] == l] == l).mean() for l in lab]
        cats = np.unique(g[k]); r = np.random.default_rng(0); bs = []
        for _ in range(500):
            i = np.concatenate([np.flatnonzero(g[k] == q) for q in r.choice(cats, len(cats))]); yy, pp = cls[k][i], p[i]; bs.append(np.mean([(pp[yy == l] == l).mean() for l in lab if (yy == l).any()]))
        best[nm] = dict(right=int((p == cls[k]).sum()), n=int(k.sum()), balanced=round(float(np.mean(rec)), 3), ci=[round(float(v), 3) for v in np.percentile(bs, [2.5, 97.5])], per={str(l): [int((p[cls[k] == l] == l).sum()), int((cls[k] == l).sum())] for l in lab},
                        answered=[int(((p == cls[k]) & a).sum()), int(a.sum())], confusion={f'{q}>{v}': n for (q, v), n in Counter(zip(cls[k], p)).items()}, info=info)
    R['meow_context'] = best; b = best['AST']
    h = fit(V[k], cls[k], float(np.median([i[0] for i in b['info']])), ww); h['T'] = float(np.median([i[1] for i in b['info']])); h['th'] = float(np.median([i[2] for i in b['info']]))   # 準確率不足,只報告,不存進成品
    print(json.dumps(R, ensure_ascii=False, default=str))
    if save:
        root = Path(__file__).resolve().parent.parent
        np.savez(root / 'models' / 'sound_heads2.npz', **{f'{n}|{a}': (np.array(v).astype(str) if a == 'labels' else np.float32(v)) for n, h in heads.items() for a, v in h.items()})
        (root / 'data' / 'accuracy_v2.json').write_text(json.dumps(R, ensure_ascii=False, indent=1, default=str), encoding='utf8'); print({n: round(h['th'], 2) for n, h in heads.items()})


main()
