"""裝置代碼與遠端操作。網頁來領指令;指令只有固定幾種,而且只有這台電腦能下。"""
import asyncio, json, secrets, time
from datetime import datetime

DO = {'state', 'open', 'set', 'record', 'stop', 'flip', 'shot', 'say', 'play', 'label', 'reload', 'notify'}
HOLD = 25                                  # 沒有指令時,每 25 秒換一次連線


class Devices:
    def __init__(self, d):
        self.f = d / '裝置.json'; self.k = d / '遠端金鑰.txt'; d.mkdir(parents=True, exist_ok=True)
        self.D = json.loads(self.f.read_text(encoding='utf8')) if self.f.exists() else {}
        if not self.k.exists(): self.k.write_text(secrets.token_urlsafe(24), encoding='utf8')
        self.key = self.k.read_text(encoding='utf8').strip(); self.live = {}; self.wait = {}

    def save(self):
        t = self.f.with_suffix('.tmp'); t.write_text(json.dumps(self.D, ensure_ascii=False, indent=1), encoding='utf8'); t.replace(self.f)

    def online(self, c): return c in self.live and time.time() - self.live[c]['seen'] < HOLD + 15

    def hello(self, code, tab, sig, new):
        """認得代碼就沿用;清過快取的,列出同款又沒在線上的讓人選;都不是才發新的"""
        code = ''.join(filter(str.isdigit, str(code or ''))); sig = str(sig or '')[:200]
        if code not in self.D:
            old = [dict(code=c, last=v['last'][:16].replace('T', ' ')) for c, v in self.D.items() if v['sig'] == sig and not self.online(c)]
            if old and not new: return dict(choose=old)
            while True:
                code = str(secrets.randbelow(900000) + 100000)
                if code not in self.D: break
            self.D[code] = dict(made=datetime.now().isoformat(timespec='seconds'))
        self.D[code].update(sig=sig, last=datetime.now().isoformat(timespec='seconds')); self.save()
        return dict(code=code)

    def join(self, code, tab):
        if code not in self.D: raise KeyError
        v = self.live.get(code)
        if not v or v['tab'] != tab:
            if v: v['q'].put_nowait(None)              # 同一個代碼在別的分頁開了,舊的退出
            v = self.live[code] = dict(tab=tab, q=asyncio.Queue(), seen=time.time())
        v['seen'] = time.time(); return v

    async def poll(self, code, tab):
        cur = self.live.get(code)
        if cur and cur['tab'] != tab and tab in cur.get('old', ()): return dict(gone=True)
        old = {*(cur or {}).get('old', ()), *([cur['tab']] if cur and cur['tab'] != tab else [])}
        v = self.join(code, tab); v['old'] = old
        try: m = await asyncio.wait_for(v['q'].get(), HOLD)
        except asyncio.TimeoutError: m = {}
        v['seen'] = time.time(); return dict(gone=True) if m is None else m

    def leave(self, code, tab):
        if self.live.get(code, {}).get('tab') == tab: self.live.pop(code)

    def report(self, i, d):
        f = self.wait.pop(str(i), None)
        if f and not f.done(): f.set_result(d)

    async def send(self, code, do, args):
        code = ''.join(filter(str.isdigit, str(code)))
        if do not in DO: raise ValueError('沒有這種指令')
        if not self.online(code): raise ValueError('這台裝置沒有連線，請在它上面打開網頁並允許遠端操作')
        i = secrets.token_hex(8); f = self.wait[i] = asyncio.get_running_loop().create_future()
        self.live[code]['q'].put_nowait(dict(id=i, do=do, args=args if isinstance(args, dict) else {}))
        try: return await asyncio.wait_for(f, 45)
        except asyncio.TimeoutError: raise ValueError('裝置沒有回應')
        finally: self.wait.pop(i, None)
