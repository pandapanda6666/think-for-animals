"""紀錄、福利限制、隨機對照試驗與統計。資料存在 records/,一行一筆 JSON。"""
import json, threading, time, uuid
from datetime import datetime
from pathlib import Path
import numpy as np

LIM = dict(gap_s=30, per_day=12, per_10min=6, lock_h=24)
_lk = threading.RLock()


class Store:
    def __init__(self, d):
        self.d = Path(d); self.d.mkdir(exist_ok=True, parents=True)
        self.f = self.d / 'events.jsonl'; self.pending = {}

    def rows(self):
        if not self.f.exists():
            return []
        out = []
        for l in self.f.read_text(encoding='utf8').splitlines():
            try: out.append(json.loads(l))
            except ValueError: pass
        return out

    def add(self, kind, **k):
        e = dict(id=uuid.uuid4().hex[:12], ts=time.time(), when=datetime.now().isoformat(timespec='seconds'), kind=kind, **k)
        with _lk, open(self.f, 'a', encoding='utf8') as f:
            f.write(json.dumps(e, ensure_ascii=False) + '\n')
        return e

    # ---- 福利限制 ----
    def blocked(self, animal, signal, now=None):
        now = now or time.time()
        R = [r for r in self.rows() if r.get('animal') == animal]
        plays = [r['ts'] for r in R if r['kind'] == 'play']
        for r in R:
            if r['kind'] == 'reaction' and r.get('fear') and now - r['ts'] < LIM['lock_h'] * 3600 and r.get('signal') == signal:
                return '上次播放後記錄到害怕或躲開，這個訊號先停 24 小時。'
        if plays and now - max(plays) < LIM['gap_s']:
            return f"讓牠休息一下，再等 {int(LIM['gap_s'] - (now - max(plays))) + 1} 秒。"
        if sum(now - t < 600 for t in plays) >= LIM['per_10min']:
            return '10 分鐘內已播 6 次，先休息一下。'
        if sum(now - t < 86400 for t in plays) >= LIM['per_day']:
            return '24 小時內已播 12 次，今天先到這裡。'
        return None

    # ---- 隨機分派：每 4 次一組，固定 2 真 2 對照，順序隨機 ----
    def arm(self, animal, signal):
        done = [r['arm'] for r in self.rows() if r['kind'] == 'play' and r.get('trial') and r['animal'] == animal and r['signal'] == signal]
        cur = done[len(done) // 4 * 4:]
        left = ['signal'] * (2 - cur.count('signal')) + ['control'] * (2 - cur.count('control'))
        return str(np.random.default_rng().choice(left))

    def result(self, animal, signal):
        R = self.rows(); arm = {r['id']: r['arm'] for r in R if r['kind'] == 'play' and r.get('trial')}
        a, b, fear = [], [], 0
        for r in R:
            if r['kind'] == 'reaction' and r['animal'] == animal and r['signal'] == signal and r['play'] in arm:
                (a if arm[r['play']] == 'signal' else b).append(r['after'] - r['before'])
                fear += bool(r.get('fear')) and arm[r['play']] == 'signal'
        v = verdict(a, b)
        return dict(v, fear=fear) if v['state'] != 'more' else v


def perm_p(a, b, n=20000, seed=0):
    """單尾排列檢定：真訊號的反應變化是否大於對照"""
    x = np.array(a + b, float); k = len(a); obs = np.mean(a) - np.mean(b)
    r = np.random.default_rng(seed)
    idx = np.argsort(r.random((n, len(x))), axis=1)[:, :k]
    s = x[idx].sum(1); d = s / k - (x.sum() - s) / (len(x) - k)
    return float((1 + (d >= obs - 1e-9).sum()) / (n + 1))


def verdict(a, b, need=6):
    # 次數不夠時只給總數：分開的次數會讓人猜出上一次是真是假
    if len(a) < need or len(b) < need:
        return dict(n=len(a) + len(b), state='more', text=f'資料還不夠。目前記了 {len(a) + len(b)} 次，至少要 {need * 2} 次才能算出結果。')
    o = dict(n_signal=len(a), n_control=len(b), mean_signal=round(float(np.mean(a)), 2), mean_control=round(float(np.mean(b)), 2))
    p = perm_p(list(a), list(b)); o['p'] = round(p, 4); ps = '<0.001' if p < .001 else f'={p:.3f}'
    if p < .05:
        return dict(o, state='yes', text=f'對牠可能有作用：反應比對照聲明顯(p{ps})。建議隔幾天再做一輪確認。')
    return dict(o, state='no', text=f'看不出和對照聲有差別(p{ps})。牠可能只是對「有聲音」有反應，或這個訊號對牠沒有意義。')
