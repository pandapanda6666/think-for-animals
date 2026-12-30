"""把模型輸出與勾選結果，依 data/signals.json 的規則轉成白話。判斷不出就說判斷不出。"""
import json
from audio_in import ROOT

D = json.loads((ROOT / 'data' / 'signals.json').read_text(encoding='utf8'))
SP_MIN, TYPE_MIN = .75, .5          # 自動判斷物種的門檻、叫聲類型的門檻
fam = lambda l: l.split('_')[0]


def cites(keys):
    return [dict(D['sources'][k], url='https://doi.org/' + D['sources'][k]['doi']) for k in keys]


def accuracy():
    try: return json.loads((ROOT / 'data' / 'accuracy_cv.json').read_text(encoding='utf8'))
    except OSError: return {}


def level(p):
    return '高' if p >= .85 else '中' if p >= .65 else '低'


def listen(r, species='auto', context='unknown'):
    out = dict(ok=False, title='判斷不出來', confidence=None, basis=[], sources=[], warn=[], raw=r)
    if r['clipped']: out['warn'].append('錄音太大聲、破音了，離遠一點再錄會比較準。')
    if not r['segments']:
        return dict(out, title='沒聽到聲音', text='錄音裡沒有明顯的聲音，請靠近一點再錄。')
    P = r['p']; S = {}
    for k, v in P.items(): S[fam(k)] = S.get(fam(k), 0) + v
    if species == 'auto':
        sp = max(S, key=S.get); ps = S[sp]
        if sp == 'other' and ps >= .5:
            return dict(out, title='不像貓、狗或雞的聲音', confidence=round(ps, 2), level=level(ps), text='可能是別的動物、人聲或環境聲。如果你確定是哪種動物，選好牠再分析一次。')
        if sp == 'other' or ps < SP_MIN:
            near = max((k for k in S if k != 'other'), key=S.get)
            return dict(out, text=f"比較接近{D['species'][near]['name']},但把握不夠，不下結論。如果你知道是哪種動物，選好牠再分析一次。")
    else:
        sp, ps = species, S[species] / (S[species] + S['other'])
        if S['other'] > .6:
            out['warn'].append('這段錄音聽起來不太像動物叫聲，結果僅供參考。')
    # 就算使用者指定了物種，仍要考慮「根本不是動物聲」的可能
    real = S[sp] / (S[sp] + S['other'])
    if species != 'auto' and real < .5:
        return dict(out, text=f"聽起來比較像環境聲，不太像{D['species'][sp]['name']}叫聲。請靠近一點再錄一次。")
    T = {k: v / S[sp] for k, v in P.items() if fam(k) == sp}
    k = max(T, key=T.get); pt = T[k]; name = D['species'][sp]['name']; c = D['calls'][k]
    if len(T) == 1: pt = ps if species == 'auto' else S[sp]
    conf = pt * ps
    if pt < TYPE_MIN and len(T) > 1:
        two = sorted(T, key=T.get, reverse=True)[:2]
        return dict(out, title=f'是{name},但分不出是哪種叫聲' if species == 'auto' else '分不出是哪種叫聲', 
                    text='最接近的是' + '、'.join(D['calls'][q]['name'] for q in two) + ',但把握都不夠。')
    if species != 'auto' and len(T) == 1 and pt < .4:
        return dict(out, text=f'聽起來不太像它學過的{name}叫聲。')
    m = r['segments'][0]['measure']
    basis = [f"{len(r['segments'])} 段聲音，模型最接近的類型是「{c['name']}」"]
    if m['voiced'] > .3 and m['f0'] and k not in ('cat_purr', 'dog_growl'): basis.append(f"主要音高約 {m['f0']:.0f} Hz")
    extra = c.get('by_context', {}).get(context)
    return dict(out, ok=True, title=f"{name}:{c['name']}", species=sp, call=k, confidence=round(conf, 2), level=level(conf), text=c['text'],
                context=extra, advice=c.get('advice'), evidence=c['evidence'], basis=basis, sources=cites(c['src']))


def look(species, picks, auto=None):
    L = D['looks'][species]; hit = []
    picks = {k: v for k, v in picks.items() if v in L['groups'].get(k, {}).get('options', {})}
    for r in L['rules']:
        if all(picks.get(k) == v for k, v in r['if'].items()): hit.append(r)
    # 組合規則成立時，不再重複算它的單項
    big = [r for r in hit if len(r['if']) > 1]
    hit = [r for r in hit if len(r['if']) > 1 or not any(set(r['if']) <= set(b['if']) for b in big)]
    base = dict(auto=auto, warn=(auto or {}).get('notes', []), basis=[r['text'] for r in hit],
                sources=cites(list(dict.fromkeys(s for r in hit for s in r['src']))))
    if not hit:
        return dict(base, ok=False, title='判斷不出來', text='勾選看得到的特徵，才能推測牠的狀態。')
    M = {}
    for r in hit: M[r['mood']] = M.get(r['mood'], 0) + r['score']
    # 安全優先：只要有不舒服或警告的明顯線索就先講
    for u in ('不舒服', '警告'):
        if M.get(u, 0) >= 2:
            top = u; break
    else:
        top = max(M, key=M.get)
    ok_mood = {'友善', '想玩', '放鬆', '覓食'}
    clash = any((m in ok_mood) != (top in ok_mood) for m in M)
    lv = '低' if clash or M[top] < 2 else '高' if M[top] >= 4 else '中'
    ev = sorted((r['evidence'] for r in hit if r['mood'] == top), key='強中弱經驗'.index)[0]
    return dict(base, ok=True, title=f"{D['species'][species]['name']}:可能{top}" if top not in ('覓食', '警告') else f"{D['species'][species]['name']}:可能在{top}",
                level=lv, evidence=ev, text=('線索互相矛盾，以下只是較可能的解讀。' if clash else '') + D['moods'][top])
