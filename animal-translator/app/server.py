"""非人動物翻譯機：本機伺服器。預設只聽 127.0.0.1;加 --lan 才開放同一個網路，並需要通行碼。"""
import argparse, asyncio, contextlib, datetime, hashlib, json, os, secrets, shutil, socket, sys, tempfile, threading, time, urllib.request, webbrowser
from pathlib import Path
os.environ.setdefault('OMP_NUM_THREADS', '2')
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
import audio_in as A, devices, learn, push, nets, image_in as V, interpret as I, signals_out as S, trials as T

CFG = dict(port=8791, allow_origins=[], allow_hosts=[], keep_files=False)   # keep_files:把收到的檔案和回覆留在 records/收到的檔案
_f = Path(os.environ.get('ANIMAL_CONFIG') or A.ROOT / '伺服器設定.json')
if _f.exists():
    CFG.update(json.loads(_f.read_text(encoding='utf-8-sig')))
PORT = CFG['port']
MIN_FREE = 5 * 1024 ** 3                  # 檔案大小不設上限，只留 5 GB 給硬碟
MAX_KEEP = 5 * 1024 ** 3                  # 保留的檔案最多 5 GB,滿了就不再存
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
REC = Path(os.environ.get('ANIMAL_RECORDS') or A.ROOT / 'records')
store = T.Store(REC)
book = learn.Learner(REC)
dev = devices.Devices(REC)
pusher = push.Push(REC)


def load_key():
    f = REC / '通行碼.txt'
    if not f.exists(): f.write_text(secrets.token_urlsafe(12), encoding='utf8')
    return f.read_text(encoding='utf8').strip()


TOKEN = None
HOSTS = {'127.0.0.1', 'localhost', *CFG['allow_hosts']}
gate = asyncio.Semaphore(1)                # 一次只算一件，留 CPU 給其他程式
SPEAK = {s['id']: s for s in I.D['speak']}
last_preview = [0.]


LOCAL = {'127.0.0.1', 'localhost'}
FWD = ('x-forwarded-for', 'x-forwarded-host', 'forwarded', 'x-real-ip', 'cf-connecting-ip', 'via')


def need_key(req, host, origin):
    """只有真正從這台電腦開的網頁免通行碼。
    通道或代理轉進來的連線，來源 IP 也會是 127.0.0.1,所以不能只看 IP。"""
    if CFG['allow_origins'] or CFG['allow_hosts']:
        return True
    return req.client.host != '127.0.0.1' or host not in LOCAL or any(h in req.headers for h in FWD)


@app.middleware('http')
async def guard(req: Request, nxt):
    full = req.headers.get('host') or ''
    host = full.rsplit(':', 1)[0]
    if host not in HOSTS:
        return JSONResponse({'detail': '網址不正確'}, 403)
    o = req.headers.get('origin'); cross = bool(o) and o.split('://')[-1] != full
    cors = {}
    if cross:
        if o not in CFG['allow_origins']:
            return JSONResponse({'detail': '這個網站沒有被允許連到伺服器'}, 403)
        cors = {'Access-Control-Allow-Origin': o, 'Vary': 'Origin', 'Access-Control-Allow-Headers': 'content-type,x-key',
                'Access-Control-Allow-Methods': 'GET,POST', 'Access-Control-Max-Age': '600'}
        if req.method == 'OPTIONS':
            return Response(status_code=204, headers=cors)
    if req.url.path.startswith('/api/') and need_key(req, host, o) and not (
            TOKEN and secrets.compare_digest(req.headers.get('x-key', '').encode(), TOKEN.encode())):
        await asyncio.sleep(.5)            # 拖慢亂猜通行碼的速度
        return JSONResponse({'detail': '需要通行碼', 'key': True}, 401, cors)
    r = await nxt(req); r.headers.update(cors); r.headers['Cache-Control'] = 'no-store'
    return r


def room():
    if shutil.disk_usage(TMP).free < MIN_FREE: raise HTTPException(507, '電腦硬碟快滿了，先清出空間再試')


class Part:
    """分段上傳完成的檔案。長錄音走外面的網路時，一次傳完容易中斷。"""
    def __init__(self, path, filename, content_type): self.path, self.filename, self.content_type = path, filename, content_type


def part_path(i):
    if len(i) != 32 or any(c not in '0123456789abcdef' for c in i): raise HTTPException(400, '上傳編號有誤')
    return Path(TMP) / f'part_{i}'


@app.post('/api/part')
async def part(id: str = Form(...), offset: int = Form(...), file: UploadFile = File(...)):
    room(); p = part_path(id); b = await file.read()
    if offset == 0:
        for q in Path(TMP).glob('part_*'):
            if time.time() - q.stat().st_mtime > 6 * 3600: q.unlink(missing_ok=True)
    n = p.stat().st_size if p.exists() else 0
    if n == offset:
        with open(p, 'ab') as o: o.write(b)
    elif n != offset + len(b): raise HTTPException(409, '上傳中斷，請重新傳一次')      # 等於時代表這段重送過，已經存好
    return dict(size=offset + len(b))


def maybe(file: UploadFile | None = File(None), part: str = Form(''), fname: str = Form(''), ftype: str = Form('')):
    if part:
        p = part_path(part)
        if not p.exists(): raise HTTPException(400, '檔案沒有傳完，請再傳一次')
        return Part(p, fname[:200], ftype[:100])
    return file if file is not None and file.filename else None


def got(f=Depends(maybe)):
    if f is None: raise HTTPException(400, '沒有收到檔案')
    return f


async def saved(f):
    ext = Path(f.filename or '').suffix.lower()[:6]
    ext = ext if ext[1:].isalnum() else '.bin'
    fd, p = tempfile.mkstemp(suffix=ext, dir=TMP)
    if isinstance(f, Part):
        os.close(fd); os.replace(f.path, p); return p
    try:
        with os.fdopen(fd, 'wb') as o:
            while b := await f.read(1 << 20):
                room(); o.write(b)
    except HTTPException:
        os.unlink(p); raise
    return p


def keep(kind, p, name, info, reply):
    """留下收到的檔案和回覆,方便事後檢查判斷得對不對。只存在這台電腦。"""
    d = REC / '收到的檔案'; d.mkdir(parents=True, exist_ok=True)
    if sum(f.stat().st_size for f in d.iterdir()) + os.path.getsize(p) > MAX_KEEP:
        print('收到的檔案已滿 5 GB,這次不保留', flush=True); return
    with open(p, 'rb') as f: h = hashlib.file_digest(f, 'sha256').hexdigest()[:10]
    now = datetime.datetime.now(); old = next(iter(d.glob(f'*_{h}{Path(p).suffix}')), None)
    if not old:
        old = d / f'{now:%m%d_%H%M%S}_{h}{Path(p).suffix}'; shutil.copyfile(p, old)
    with open(d / '回覆.jsonl', 'a', encoding='utf8') as o:
        o.write(json.dumps(dict(when=now.isoformat(timespec='seconds'), kind=kind, file=old.name, original=(name or '')[:120], **info, reply=reply), ensure_ascii=False) + '\n')


@contextlib.asynccontextmanager
async def received(kind, file, **info):
    """收檔 → 分析 → 記下回覆 → 刪掉暫存。失敗的也記,才查得出原因。"""
    p = await saved(file); box = {}
    try:
        yield p, box
    except HTTPException as e:
        box['reply'] = dict(error=e.detail); raise
    finally:
        try:
            if CFG['keep_files']: await asyncio.to_thread(keep, kind, p, file.filename, info, box.get('reply'))
        except Exception as e: print('保留檔案失敗', repr(e), flush=True)
        os.unlink(p)


async def work(fn, *a):
    async with gate:
        try:
            return await asyncio.to_thread(fn, *a)
        except HTTPException: raise
        except ValueError as e: raise HTTPException(400, str(e))
        except Exception as e:
            print('錯誤', repr(e), flush=True); raise HTTPException(500, '分析時出錯，請換一個檔案試試')


def need_species(s, auto=False):
    if s not in I.D['species'] and not (auto and s == 'auto'): raise HTTPException(400, '請先選動物')
    return s


def any_species(s, auto=False):
    """認識的物種,或使用者自己填的物種名稱"""
    s = str(s or '').strip()[:12]
    if not s or (s == 'auto' and not auto) or s == 'other': raise HTTPException(400, '請先選動物，或填物種名稱')
    return s


def animal_name(a):
    a = (a or '').strip()[:30]
    if not a: raise HTTPException(400, '請先幫牠填名字')
    return a


@app.get('/api/meta')
def meta():
    d = {k: I.D[k] for k in ('species', 'contexts', 'speak', 'looks')}
    d['speak'] = [dict({k: v for k, v in s.items() if k not in ('keys', 'src')}, sources=I.cites(s['src'])) for s in d['speak'] if not s.get('retired')]
    return dict(d, accuracy=I.accuracy(), limits=T.LIM, keep=bool(CFG['keep_files']), animals=sorted({(r['animal'], r['species']) for r in store.rows() if r.get('animal') and r.get('species')}))


def teach(r, a, animal):
    """附上牠個別的學習狀況;rec 是標記這一段用的編號"""
    n = animal.strip()[:30]; v = (a or {}).get('vec')
    if v is not None and r.get('species'):
        r['learned'] = book.guess(n, r['species'], v); r['rec'] = book.hold(n, r['species'], v, S.wav16(a['clip']))
    return r


def watch_file(p):
    v = V.look_video(p)
    try: a = A.analyse(p)
    except ValueError: a = None
    return a, v, V.see_video(p, v['seconds'], TMP)


@app.post('/api/device/hello')
async def dev_hello(d: dict): return dev.hello(d.get('code'), str(d.get('tab')), d.get('sig'), bool(d.get('new')))


@app.post('/api/device/poll')
async def dev_poll(d: dict):
    try: return await dev.poll(str(d.get('code')), str(d.get('tab')))
    except KeyError: raise HTTPException(404, '沒有這個裝置代碼')


@app.post('/api/device/leave')
async def dev_leave(d: dict): dev.leave(str(d.get('code')), str(d.get('tab'))); return dict(ok=True)


@app.post('/api/device/report')
async def dev_report(d: dict):
    if len(str(d.get('shot') or '')) > 3_000_000: d['shot'] = None
    dev.report(d.get('id'), {k: v for k, v in d.items() if k != 'id'}); return dict(ok=True)


@app.get('/api/push/key')
def push_key(): return dict(key=pusher.pub)


@app.post('/api/push/on')
async def push_on(d: dict):
    c = str(d.get('code'))
    if c not in dev.D: raise HTTPException(404, '沒有這個裝置代碼')
    try: s = push.check(d.get('sub') or {})
    except Exception: raise HTTPException(400, '這個瀏覽器不支援推播')
    dev.D[c]['push'] = s; dev.save()
    n = await asyncio.to_thread(pusher.send, s, dict(title='通知開好了', text='之後網頁關著也收得到。'))
    return dict(ok=n in (200, 201, 202), status=n)


def push_all(m, code=None):
    out = {}
    for c, v in list(dev.D.items()):
        if v.get('push') and code in (None, c):
            try: out[c] = pusher.send(v['push'], m)
            except Exception as e: out[c] = repr(e)[:80]
            if out[c] in (404, 410): v.pop('push'); dev.save()
    return out


def only_here(req):
    """下指令要有存在這台電腦的金鑰;官網的代理不會轉送這個標頭,所以外面的人下不了指令"""
    if not secrets.compare_digest(req.headers.get('x-control', '').encode(), dev.key.encode()): raise HTTPException(403, '只有這台電腦能下指令')


@app.get('/api/remote/list')
async def remote_list(req: Request):
    only_here(req); return dict(devices=[dict(code=c, online=dev.online(c), last=v['last'], sig=v['sig'], push=bool(v.get('push'))) for c, v in dev.D.items()])


@app.post('/api/remote/push')
async def remote_push(d: dict, req: Request):
    only_here(req); m = {k: str(d.get(k) or '')[:300] for k in ('title', 'text', 'link')}
    return dict(sent=await asyncio.to_thread(push_all, m, d.get('code')))


@app.post('/api/remote/send')
async def remote_send(d: dict, req: Request):
    only_here(req)
    try: return await dev.send(d.get('code'), d.get('do'), d.get('args'))
    except ValueError as e: raise HTTPException(400, str(e))


@app.post('/api/watch')
async def watch(file=Depends(got), species: str = Form('auto'), context: str = Form('unknown'), animal: str = Form('')):
    species = any_species(species, True)
    async with received('錄影', file, species=species, context=context, animal=animal.strip()[:30]) as (p, box):
        a, v, s = await work(watch_file, p); r = box['reply'] = teach(I.watch(a, v, s, species, context), a, animal)
    store.add('watch', animal=animal.strip()[:30], species=r.get('species') or species, title=r['title'], confidence=r['confidence'], context=context)
    return r


@app.post('/api/label')
def label(d: dict):
    t = str(d.get('label', '')).strip()[:20]
    if not t: raise HTTPException(400, '請選或填當時發生什麼事')
    try: return book.label(str(d.get('rec')), t)
    except ValueError as e: raise HTTPException(400, str(e))


@app.post('/api/listen')
async def listen(file=Depends(got), species: str = Form('auto'), context: str = Form('unknown'), animal: str = Form('')):
    species = any_species(species, True)
    async with received('聽', file, species=species, context=context, animal=animal.strip()[:30]) as (p, box):
        a = await work(A.analyse, p); r = box['reply'] = teach(I.listen(a, species, context), a, animal)
    store.add('listen', animal=animal.strip()[:30], species=r.get('species') or species, title=r['title'], confidence=r['confidence'], context=context)
    return r


@app.post('/api/look')
async def look(species: str = Form(...), picks: str = Form('{}'), animal: str = Form(''), file=Depends(maybe)):
    need_species(species); auto = None
    try: picks = json.loads(picks); assert isinstance(picks, dict)
    except Exception: raise HTTPException(400, '勾選資料有誤')
    if file is not None and file.filename:
        async with received('看', file, species=species, picks=picks, animal=animal.strip()[:30]) as (p, box):
            vid = (file.content_type or '').startswith('video') or Path(p).suffix in ('.mp4', '.mov', '.webm', '.mkv')
            auto = await work(V.look_video if vid else V.look_image, p)
            r = box['reply'] = I.look(species, picks, auto)
    else: r = I.look(species, picks, auto)
    if r['ok']: store.add('look', animal=animal.strip()[:30], species=species, title=r['title'], picks=picks)
    return r


@app.post('/api/see')
async def see(file=Depends(got)):
    async with received('認物種', file) as (p, box):
        r = box['reply'] = I.seen(await work(V.see, p)); return r


def by_keyword(species, text):
    best = [(sum(len(k) for k in s['keys'] if k in text), s['id']) for s in SPEAK.values() if s['species'] == species and not s.get('retired')]
    n, i = max(best, default=(0, None)); return i if n else None


# 同一件事的不同說法,用來把打的字對到標記過的情況
SAME = [('吃', '飯', '餓', '食'), ('玩', '遊戲'), ('嗨', '你好', '招呼', '哈囉'), ('出門', '散步', '出去'), ('來', '靠近', '集合')]


def by_call(text, labels):
    for l in labels:
        if l in text or any(any(k in l for k in g) and any(k in text for k in g) for g in SAME): return 'call:' + l
    return None


def get_signal(sid, species, animal=''):
    """真實叫聲的訊號是動態的:call:情況"""
    if str(sid).startswith('call:'):
        l = sid[5:]; C = book.calls(animal, species).get(l) or book.calls('', species).get(l)
        if C: return dict(id=sid, species=species, say=l, sound='call', clips=C)
        return None
    return SPEAK.get(sid)


@app.get('/api/calls')
def calls(species: str, animal: str = ''):
    sp = any_species(species); return dict(calls=[dict(id='call:' + k, say=k, n=len(v)) for k, v in book.calls('', sp).items()], status=book.status(animal.strip()[:30], sp))


def by_llm(species, text):
    opt = {s['id']: s['say'] for s in SPEAK.values() if s['species'] == species and not s.get('retired')}
    body = dict(model='qwen2.5:3b', stream=False, keep_alive=0, options=dict(temperature=0, num_ctx=1024, num_thread=2, num_predict=30),
                format={'type': 'object', 'properties': {'id': {'type': 'string', 'enum': [*opt, 'none']}}, 'required': ['id']},
                messages=[dict(role='system', content='把使用者想對動物說的話，對應到清單裡意思最接近的一項。都不接近就選 none。清單:' + json.dumps(opt, ensure_ascii=False)),
                          dict(role='user', content=text)])
    try:
        q = urllib.request.Request('http://127.0.0.1:11434/api/chat', json.dumps(body).encode(), {'Content-Type': 'application/json'})
        i = json.loads(json.load(urllib.request.urlopen(q, timeout=90))['message']['content'])['id']
        return i if i in opt else None
    except Exception as e:
        print('Ollama 沒有回應', repr(e), flush=True); return None


@app.post('/api/intent')
async def intent(d: dict):
    sp = any_species(d.get('species')); t = str(d.get('text', '')).strip()[:80]
    if not t: raise HTTPException(400, '請先輸入想說的話')
    i = by_call(t, list(book.calls('', sp))) or by_keyword(sp, t); how = '關鍵字'
    if not i and sp in I.D['species']: i, how = await work(by_llm, sp, t), '本機 AI'
    return dict(id=i, how=how, text=None if i else '這句話沒有可靠的說法。可以從下面選一個意思接近的。')


def voice_file(a, sp): return REC / f'voice_{hashlib.sha1((sp + a).encode()).hexdigest()[:12]}.wav'


@app.post('/api/voice')
async def voice(file=Depends(got), animal: str = Form(...), species: str = Form(...)):
    a = animal_name(animal); need_species(species); p = await saved(file)
    def f():
        x = A.decode(p, S.SR, 15); k = np.flatnonzero(np.abs(x) > max(.01, np.abs(x).max() * .06))
        if not len(k) or np.abs(x).max() < .01: raise ValueError('沒錄到聲音，請再錄一次')
        x = x[max(0, k[0] - 2000):k[-1] + 4000][:5 * S.SR]
        voice_file(a, species).write_bytes(S.wav(S.shape(x.astype(float), species))); return len(x) / S.SR
    try: n = await work(f)
    finally: os.unlink(p)
    return dict(seconds=round(n, 1))


def sound(sig, animal, control):
    v = None
    if sig['sound'] == 'call': v = A.decode(book.lib / f"{secrets.choice(sig['clips'])}.wav", S.SR)      # 每次隨機挑一段,才不是只對某一段錄音有反應
    if sig['sound'] == 'voice':
        f = voice_file(animal, sig['species'])
        if not f.exists(): raise HTTPException(400, '還沒有錄你的聲音，請先錄一段')
        v = A.decode(f, S.SR)
    return S.wav(S.render(sig['sound'], sig['species'], control, v))


@app.get('/api/preview/{sid}')
def preview(sid: str, animal: str = '', species: str = ''):
    s = get_signal(sid, species)
    if not s or 'sound' not in s or s.get('retired'): raise HTTPException(404, '沒有這個聲音')
    if time.time() - last_preview[0] < 5: raise HTTPException(429, '請等幾秒再試聽')
    w = sound(s, animal.strip()[:30], False); last_preview[0] = time.time()
    return Response(w, media_type='audio/wav')


plock = threading.Lock()


@app.post('/api/play')
def play(d: dict):
    a = animal_name(d.get('animal')); s = get_signal(d.get('signal'), str(d.get('species', '')), str(d.get('animal', '')).strip()[:30])
    if not s or s.get('retired') or s.get('steps'): raise HTTPException(400, '沒有這個訊號')
    if not d.get('mine'): raise HTTPException(400, '要先得到照顧牠的人同意，動物園就是園方')
    if s.get('need_food') and not d.get('food'): raise HTTPException(400, '這個訊號說的是「有食物」，請先準備好真的食物')
    with plock:
        b = store.blocked(a, s['id'])
        if b: raise HTTPException(429, b)
        arm = store.arm(a, s['id']) if d.get('trial') else 'signal'
        w = sound(s, a, arm == 'control') if 'sound' in s else None
        e = store.add('play', animal=a, species=s['species'], signal=s['id'], trial=bool(d.get('trial')), arm=arm)
    for k in [k for k, v in store.pending.items() if time.time() - v['t'] > 900]: store.pending.pop(k)
    store.pending[e['id']] = dict(t=time.time(), wav=w, e=e)
    return dict(play=e['id'], audio=f"/api/media/{e['id']}" if w else None, visual=s.get('visual'), m=int(arm == 'signal'))\
        if s.get('visual') else dict(play=e['id'], audio=f"/api/media/{e['id']}")


@app.get('/api/media/{pid}')
def media(pid: str):
    q = store.pending.get(pid)
    if not q or not q['wav']: raise HTTPException(404, '聲音已過期')
    return Response(q['wav'], media_type='audio/wav')


@app.post('/api/reaction')
def reaction(d: dict):
    q = store.pending.pop(str(d.get('play')), None)
    if not q: raise HTTPException(400, '找不到這次播放，可能已超過 15 分鐘')
    try: b, c = (min(3, max(0, int(d[k]))) for k in ('before', 'after'))
    except Exception: raise HTTPException(400, '請選播放前和播放後的反應')
    e = q['e']
    store.add('reaction', play=e['id'], animal=e['animal'], species=e['species'], signal=e['signal'], before=b, after=c, fear=bool(d.get('fear')), note=str(d.get('note', ''))[:200])
    # 試驗模式回報後也不說這次是真是假，避免影響下一次評分
    return dict(ok=True, text='已記下。牠害怕或躲開，這個訊號先停 24 小時。' if d.get('fear') else '已記下。',
                result=store.result(e['animal'], e['signal']) if e['trial'] else None)


@app.get('/api/results')
def results(animal: str):
    R = [r for r in store.rows() if r.get('animal') == animal]
    sig = list(dict.fromkeys(r['signal'] for r in R if r['kind'] == 'play' and r.get('trial')))
    say = {k: v['say'] for k, v in SPEAK.items()}; rx = {r['play']: r for r in R if r['kind'] == 'reaction'}
    log = []
    for r in reversed(R[-60:]):
        if r['kind'] == 'play':
            q = rx.get(r['id']); log.append(dict(when=r['when'], what='對牠說：' + say.get(r['signal'], r['signal'][5:]) + ('(對照試驗)' if r.get('trial') else ''),
                                                 note=f"反應 {q['before']} → {q['after']}" + (',害怕' if q['fear'] else '') if q else '沒有記反應'))
        elif r['kind'] != 'reaction': log.append(dict(when=r['when'], what={'listen': '聽：', 'watch': '錄影：'}.get(r['kind'], '看：') + r['title'], note=''))
    sps = sorted({r['species'] for r in R if r.get('species') and r['species'] != 'auto'})
    return dict(learned=[dict(book.status(animal, s), species=s) for s in sps], trials=[dict(store.result(animal, s), signal=s, say=say.get(s, s[5:])) for s in sig], log=log[:40])


@app.get('/')
def index(): return FileResponse(A.ROOT / 'web' / 'index.html')


@app.get('/api/ping')
def ping(): return dict(ok=True, name='animal-translator')


app.mount('/', StaticFiles(directory=A.ROOT / 'web'), name='web')


def running():
    try: return urllib.request.urlopen(f'http://127.0.0.1:{PORT}/', timeout=2).status == 200
    except Exception: return False


if __name__ == '__main__':
    ap = argparse.ArgumentParser(); ap.add_argument('--lan', action='store_true'); ap.add_argument('--open', action='store_true'); ap.add_argument('--port', type=int, default=PORT)
    a = ap.parse_args(); PORT = a.port; url = f'http://127.0.0.1:{PORT}/'
    if running():
        print('已經在執行:', url); a.open and webbrowser.open(url); sys.exit()
    TMP = tempfile.mkdtemp(prefix='animal_', dir=CFG.get('temp_dir') if os.path.isdir(CFG.get('temp_dir') or '') else None)
    if os.name == 'nt':                    # 降低優先權，讓給遊戲或其他程式
        import ctypes; k = ctypes.windll.kernel32; k.GetCurrentProcess.restype = ctypes.c_void_p; k.SetPriorityClass(ctypes.c_void_p(k.GetCurrentProcess()), 0x4000)
    if a.lan or CFG['allow_origins'] or CFG['allow_hosts']:
        TOKEN = load_key(); print('通行碼:', TOKEN)
    if a.lan:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(('192.0.2.1', 9)); ip = s.getsockname()[0]      # 不會送出資料，只問出本機位址
        HOSTS.add(ip); print(f'\n手機連同一個 Wi-Fi,打開:\n  http://{ip}:{PORT}/#k={TOKEN}\n')
    threading.Thread(target=lambda: (nets.ast(), A.heads()), daemon=True).start()
    if a.open: threading.Timer(2, webbrowser.open, (url,)).start()
    print('非人動物翻譯機:', url, '\n關掉這個視窗就會停止。', flush=True)
    import uvicorn
    try: uvicorn.run(app, host='0.0.0.0' if a.lan else '127.0.0.1', port=PORT, log_level='warning')
    finally:
        import shutil; shutil.rmtree(TMP, ignore_errors=True)
else:
    TMP = tempfile.gettempdir()
