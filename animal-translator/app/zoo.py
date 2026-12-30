"""動物園物種:用公開錄音訓練好的分類。只收考沒聽過的個體時,明顯贏過亂猜的。"""
import json
import numpy as np
from audio_in import MODELS

F = MODELS / 'zoo.npz'
NAMES = {'cow': ('牛', '乳牛', '黃牛', '肉牛'), 'goat': ('山羊', '羊'), 'sheep': ('綿羊',), 'horse': ('馬',), 'przewalski': ('普氏野馬', '蒙古野馬'),
         'pig': ('豬', '家豬', '迷你豬'), 'boar': ('野豬', '山豬'), 'zebra': ('斑馬', '平原斑馬'), 'bonobo': ('倭黑猩猩', '巴諾布猿')}
_c = {}


def key(name): return next((k for k, v in NAMES.items() if name in v), None)


def load():
    if 'z' not in _c:
        z = np.load(F) if F.exists() else None
        _c['z'] = ({k: z[k] for k in z.files}, json.loads(str(z['info']))) if z else ({}, {})
    return _c['z']


def ready():
    """已訓練好的物種,給網頁列選單"""
    return [v[0] for k, v in NAMES.items() if any(t.split(':')[0] == k for t in load()[1])]


def tell(name, vec):
    """回傳這個物種每一項判斷;沒有模型回 None"""
    Z, info = load(); k = key(name); T = [t for t in info if t.split(':')[0] == k] if k else []
    if not T: return None
    out = []
    for t in T:
        m = info[t]; v = np.asarray(vec, float) @ Z[t + '/W'] + Z[t + '/b']; o = np.argsort(-v)
        out.append(dict(ask=m['ask'], best=m['names'][o[0]] if v[o[0]] - v[o[1]] >= m['margin'] else None, near=[m['names'][i] for i in o[:2]],
                        test=f"考沒聽過的{m['unit']}：猜對 {m['acc']:.0%}，亂猜約 {m['base']:.0%}" + ('；' + m['note'] if m.get('note') else ''), src=m['src']))
    return out
