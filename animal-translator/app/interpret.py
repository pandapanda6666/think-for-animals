"""把模型輸出與勾選結果，依 data/signals.json 的規則轉成白話。判斷不出就說判斷不出。"""
import json
import zoo
from audio_in import ROOT

D = json.loads((ROOT / 'data' / 'signals.json').read_text(encoding='utf8'))


def cites(keys):
    return [dict(D['sources'][k], url='https://doi.org/' + D['sources'][k]['doi']) for k in keys]


def accuracy():
    try: return json.loads((ROOT / 'data' / 'accuracy_v2.json').read_text(encoding='utf8'))
    except OSError: return {}


CAP = .98      # 實測物種正確率約 98%，顯示的把握度不超過它


def level(p):
    return '高' if p >= .85 else '中' if p >= .65 else '低'


def sname(s): return D['species'][s]['name'] if s in D['species'] else s


def listen(r, species='auto', context='unknown'):
    raw = {k: r[k] for k in ('seconds', 'level_dbfs', 'segments')}
    out = dict(ok=False, title='判斷不出來', confidence=None, basis=[], sources=[], warn=[], raw=raw)
    if r['clipped']: out['warn'].append('錄音太大聲、破音了，離遠一點再錄會比較準。')
    if not r['segments']:
        return dict(out, title='沒聽到聲音', text='錄音裡沒有明顯的聲音，請靠近一點再錄。')
    if species != 'auto' and species not in D['species']:      # 沒有現成模型的物種,只報量到的,意思交給學習
        m = r['measure']; n = len(r['segments'])
        b = [f"{n} 段聲音，共 {sum(q['length'] for q in r['segments']):.1f} 秒"] + ([f"主要音高約 {m['f0']:.0f} Hz"] if m['voiced'] > .3 and m['f0'] else [])
        z = zoo.tell(species, r['vec'])
        if z:
            hit = [q for q in z if q['best']]; w = '先確認錄到的是牠，不是人聲或別的動物。'
            say = lambda q: {'感受': f"聽起來{q['best']}", '叫聲類型': f"像「{q['best']}」"}.get(q['ask'], f"像「{q['best']}」時的叫聲")
            t = [f"{q['ask']}：{q['best']}（{q['test']}）" if q['best'] else f"{q['ask']}：不確定，介於「{'」和「'.join(q['near'])}」" for q in z]
            return dict(out, ok=bool(hit), title=f"{species}：" + (say(hit[-1]) if hit else '不確定是哪種情況'), species=species,
                        text='；'.join(t) + '。' + w, evidence='中', basis=b + [f"{q['ask']}，{q['test']}" for q in z], sources=cites(list(dict.fromkeys(q['src'] for q in z))))
        return dict(out, title=f'{species}：錄到 {n} 段聲音', species=species, text='這種動物沒有現成的模型，要靠下面的標記讓 AI 自己學。先確認錄到的是牠，不是人聲或別的動物。', basis=b)
    H = r['heads']; S, th = H['species']; top = max(S, key=S.get); again = '如果你知道是哪種動物，選好牠再分析一次。'
    if species == 'auto':
        if S[top] < th:
            near = max((k for k in S if k != 'other'), key=S.get)
            return dict(out, text=f"比較接近{D['species'][near]['name']},但把握不夠，不下結論。{again}")
        if top == 'other':
            return dict(out, title='不像貓、狗或雞的聲音', confidence=round(min(CAP, S[top]), 2), level=level(S[top]), text='可能是別的動物、人聲或環境聲。' + again)
        sp, ps = top, S[top]
    else:                                  # 指定了物種，仍要考慮「根本不是動物聲」的可能
        sp = species; ps = S[sp] / (S[sp] + S['other'])
        if ps < .5:
            return dict(out, text=f"聽起來比較像環境聲，不太像{D['species'][sp]['name']}叫聲。請靠近一點再錄一次。")
        if S[top] >= th and top not in (sp, 'other'):
            out['warn'].append(f"聽起來更像{D['species'][top]['name']}，請確認有沒有選錯。")
    name = D['species'][sp]['name']; T, tt = H[sp]; k = max(T, key=T.get)
    if T[k] < tt:
        two = sorted(T, key=T.get, reverse=True)[:2]
        return dict(out, species=sp, title=f'是{name},但分不出是哪種叫聲' if species == 'auto' else '分不出是哪種叫聲',
                    text='最接近的是' + '、'.join(D['calls'][q]['name'] for q in two) + '，但把握都不夠。')
    c = D['calls'][k]; conf = min(CAP, T[k] * ps); m = r['measure']
    basis = [f"{len(r['segments'])} 段聲音，模型最接近的類型是「{c['name']}」"]
    if m['voiced'] > .3 and m['f0'] and k not in ('cat_purr', 'dog_growl'): basis.append(f"主要音高約 {m['f0']:.0f} Hz")
    return dict(out, ok=True, title=f"{name}：{c['name']}", species=sp, call=k, confidence=round(conf, 2), level=level(conf), text=c['text'],
                context=c.get('by_context', {}).get(context), advice=c.get('advice'), evidence=c['evidence'], basis=basis, sources=cites(c['src']))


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
    return dict(base, ok=True, title=f"{D['species'][species]['name']}：可能{top}" if top not in ('覓食', '警告') else f"{D['species'][species]['name']}：可能在{top}",
                level=lv, evidence=ev, text=('線索互相矛盾，以下只是較可能的解讀。' if clash else '') + D['moods'][top])


SEE_MIN = .8


def watch(a, v, s, species='auto', context='unknown'):
    """影片:聲音和動作一起看。v 是活動量,s 是看圖認出的物種。"""
    sv = s['species'] if s and s['p'] >= SEE_MIN and s['species'] in D['species'] else None
    sp = sv if species == 'auto' and sv else species
    r = listen(a, sp, context) if a else dict(ok=False, title='影片裡沒有聲音', text='', confidence=None, basis=[], sources=[], warn=['這段影片沒有錄到聲音，請確認有允許使用麥克風。'], raw={})
    if a and species == 'auto' and sv and not r.get('ok') and a['segments']:      # 畫面和聲音是不同動物:以聽到的為準,並講清楚
        o = listen(a, 'auto', context)
        if o.get('ok') and o.get('species') not in (None, sv):
            r = o; r['warn'].append(f"畫面裡看起來是{sname(sv)}，但聲音聽起來是{sname(o['species'])}，可能是旁邊的動物在叫。")
    who = r.get('species') or (sp if sp != 'auto' else None); quiet = bool(a) and not a['segments']
    if quiet: r.update(title=(sname(who) + '：' if who else '') + '沒有出聲', text='')
    if species in D['species'] and sv and sv != species: r['warn'].append(f"畫面看起來更像{D['species'][sv]['name']}，請確認有沒有選錯。")
    fps = v['per_s']; act = v['activity']; calls = [(q['start'], q['start'] + q['length']) for q in (a or {}).get('segments', [])]
    shake = bool(v['notes']); r['warn'] += v['notes']; m = v['mean']
    move = '幾乎沒有動' if m < .008 else '有在動' if m < .06 else '動得很多'
    line = '鏡頭晃得太厲害，看不出牠動了多少。' if shake else f'畫面裡{move}。'
    if not shake and calls and len(act) > 5:
        t = [i / fps for i in range(len(act))]; near = [any(x - .3 <= k <= y + .3 for x, y in calls) for k in t]
        i, o = [x for x, n in zip(act, near) if n], [x for x, n in zip(act, near) if not n]
        if len(i) > 2 and len(o) > 2:
            i, o = sum(i) / len(i), sum(o) / len(o)
            if max(i, o) > .008 and i > o * 1.5: line += '出聲的時候動得比較多。'
            elif max(i, o) > .008 and o > i * 1.5: line += '出聲的時候反而停下來。'
    if r.get('call') == 'dog_growl' and not shake and m < .008:
        line += '一邊低吼一邊僵著不動，比較像警告，先不要靠近或伸手。'
    r['text'] = (r['text'] + ' ' if r['text'] else '') + line
    r.update(species=who, timeline=dict(seconds=v['seconds'], activity=act, calls=[[round(x, 2), round(y, 2)] for x, y in calls]))
    return r


def seen(v):
    """把 CLIP 的結果轉成一句話；不夠確定就說看不出來"""
    if v is None: return dict(species=None, text='沒有看圖模型，請自己勾選。')
    sp, p = v['species'], v['p']
    if p < SEE_MIN or sp not in D['species']:
        t = '看不出是貓、狗或雞，請自己確認。' if p < SEE_MIN or sp == 'none' else '看起來是別的動物，不在能判斷的範圍裡。'
        return dict(species=None, text=t)
    t = f"AI 看到：{D['species'][sp]['name']}（{min(p, .99):.0%}）"
    return dict(species=sp, text=t + '。')
