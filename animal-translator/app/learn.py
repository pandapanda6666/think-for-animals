"""AI 從錄音學任何物種:每段叫聲存成數字特徵和原音,人只標記當時發生什麼事。
考自己時整次錄音一起藏起來,並和「把標記打亂」的結果比;明顯比較好才會說出猜測。"""
import collections, json, re, threading, time, uuid
import numpy as np

NEED, GAP, KEEP = 4, 600, 160              # 每種情況至少幾段;相隔多久算另一次錄音;最多用最近幾段
BAD = re.compile('不舒服|痛|怕|恐|警|分開|落單|獨自|打架|攻擊|生氣|求偶|發情|陌生')     # 播出來可能造成緊迫的,不播
_lk = threading.Lock()


def fit(X, y, l=3000.):
    """各種情況權重相同的脊迴歸(對偶解,特徵多、樣本少也穩)"""
    L = sorted(set(y)); Y = np.array([[a == b for b in L] for a in y], float); n = collections.Counter(y)
    w = np.array([len(y) / len(L) / n[a] for a in y]); mu = (X * w[:, None]).sum(0) / w.sum(); sd = X.std(0) + 1e-3; b = (Y * w[:, None]).sum(0) / w.sum()
    r = np.sqrt(w)[:, None]; Q = (X - mu) / sd * r; a = Q.T @ np.linalg.solve(Q @ Q.T + l * np.eye(len(Q)), (Y - b) * r)
    return L, lambda T: (T - mu) / sd @ a + b


def exam(X, y, s):
    """留一次錄音當考題,回傳(平均正確率, 答對, 題數)"""
    hit = collections.defaultdict(list)
    for u in sorted(set(s)):
        te = s == u
        if len(set(y[~te])) < 2: continue
        L, f = fit(X[~te], y[~te]); k = [i for i in np.flatnonzero(te) if y[i] in L]
        if k:
            for i, j in zip(k, f(X[k]).argmax(1)): hit[y[i]].append(L[j] == y[i])
    n = sum(map(len, hit.values()))
    return (float(np.mean([np.mean(v) for v in hit.values()])) if n else 0., sum(map(sum, hit.values())), n)


class Learner:
    def __init__(self, d):
        self.f = d / '學習.jsonl'; self.lib = d / '叫聲庫'; self.wait = {}; self.memo = {}

    def rows(self, animal, species):
        """animal 空白=同物種全部一起學"""
        R = {}
        if self.f.exists():
            for l in self.f.read_text(encoding='utf8').splitlines():
                try: r = json.loads(l)
                except ValueError: continue
                R[r['id']] = r             # 重新標記時以最後一次為準
        return [r for r in R.values() if r['species'] == species and (not animal or r['animal'] == animal)]

    def hold(self, animal, species, vec, clip):
        now = time.time()
        for k in [k for k, v in self.wait.items() if now - v['ts'] > 6 * 3600]: self.wait.pop(k)
        i = uuid.uuid4().hex[:12]
        self.wait[i] = dict(id=i, ts=now, animal=animal, species=species, vec=[round(float(v), 4) for v in vec], clip=clip)
        return i

    def label(self, i, label):
        w = self.wait.get(i)
        if not w: raise ValueError('這段錄音已經過期，請再錄一次')
        self.lib.mkdir(parents=True, exist_ok=True); (self.lib / f'{i}.wav').write_bytes(w['clip'])
        with _lk, open(self.f, 'a', encoding='utf8') as o:
            o.write(json.dumps({**{k: v for k, v in w.items() if k != 'clip'}, 'label': label}, ensure_ascii=False) + '\n')
        return self.status(w['animal'], w['species'])

    def calls(self, animal, species):
        """可以播給同類聽的真實叫聲:{情況: [編號]}"""
        C = collections.defaultdict(list)
        for r in self.rows(animal, species):
            if not BAD.search(r['label']) and (self.lib / f"{r['id']}.wav").exists(): C[r['label']].append(r['id'])
        return dict(C)

    def data(self, animal, species):
        R = sorted(self.rows(animal, species), key=lambda r: r['ts'])[-KEEP:]; s = []; g = -1; t = {}
        for r in R:                        # 同一隻在 10 分鐘內連續錄的算同一次
            p = t.get(r['animal'])
            if p is None or r['ts'] - p[0] > GAP: g += 1; k = g
            else: k = p[1]
            t[r['animal']] = (r['ts'], k); s.append(k)
        n = collections.Counter(r['label'] for r in R); m = collections.defaultdict(set)
        for r, k in zip(R, s): m[r['label']].add(k)
        ok = [i for i, r in enumerate(R) if n[r['label']] >= NEED and len(m[r['label']]) > 1]
        return dict(n), [R[i] for i in ok], np.array([s[i] for i in ok])

    def status(self, animal, species, d=None):
        n, use, s = d or self.data(animal, species); out = dict(counts=n, ready=False)
        if len({r['label'] for r in use}) < 2:
            return dict(out, text=f'還在學。至少要兩種情況，每種 {NEED} 段以上，並分成不同時間錄。')
        key = tuple((r['id'], r['label']) for r in use)
        if key not in self.memo:
            X = np.array([r['vec'] for r in use]); y = np.array([r['label'] for r in use]); a, ok, m = exam(X, y, s); rnd = np.random.default_rng(0); B = []
            U = sorted(set(s)); first = [y[s == u] for u in U]
            for _ in range(99):            # 對照:把每次錄音的標記互換
                z = y.copy(); q = rnd.permutation(len(U))
                for i, j in enumerate(q): z[s == U[i]] = np.resize(first[j], (s == U[i]).sum())
                if len(set(z)) > 1: B.append(exam(X, z, s)[0])
            self.memo.clear(); self.memo[key] = (a, int(ok), m, float(np.mean(B)), (1 + sum(b >= a - 1e-9 for b in B)) / (len(B) + 1))
        a, ok, m, base, p = self.memo[key]; t = f'拿沒聽過的錄音考自己：猜對 {a:.0%}，亂猜約 {base:.0%}（{m} 題）。'
        return dict(out, ready=p <= .05 and a > base, accuracy=round(a, 3), base=round(base, 3), p=round(p, 3), text=t + ('' if p <= .05 and a > base else '還不夠準，要再多錄。'))

    def guess(self, animal, species, vec):
        d = self.data(animal, species); s = self.status(animal, species, d); _, use, _ = d
        if s['ready']:
            L, f = fit(np.array([r['vec'] for r in use]), np.array([r['label'] for r in use])); v = f(np.asarray(vec, float)[None])[0]; o = np.argsort(-v)
            s['near'] = [L[i] for i in o[:2]]; s['guess'] = L[o[0]] if v[o[0]] - v[o[1]] > .08 else None
        return s
