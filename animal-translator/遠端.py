"""從這台電腦操作已允許遠端的裝置。
  py -3.12 遠端.py                         列出裝置
  py -3.12 遠端.py 通知 標題 內容           推播到所有開啟通知的裝置
  py -3.12 遠端.py 代碼 指令 [名稱=值 …]     例如 record、stop、shot、say text=一起玩
"""
import base64, json, os, sys, urllib.error, urllib.request
from pathlib import Path
sys.stdout.reconfigure(encoding='utf8'); R = Path(__file__).resolve().parent
rec = Path(os.environ.get('ANIMAL_RECORDS') or R / 'records'); port = os.environ.get('ANIMAL_PORT', '8791')


def call(p, d=None):
    q = urllib.request.Request(f'http://127.0.0.1:{port}{p}', None if d is None else json.dumps(d).encode(),
                               {'Content-Type': 'application/json', 'X-Control': (rec / '遠端金鑰.txt').read_text(encoding='utf8').strip()})
    try: return json.load(urllib.request.urlopen(q, timeout=60))
    except urllib.error.HTTPError as e: sys.exit(json.load(e).get('detail'))


if len(sys.argv) < 2:
    r = call('/api/remote/list')
    for p in r['push']: print('推播', p['app'], p['code'], p['when'])
    for d in r['devices']: print(d['code'], '連線中' if d['online'] else '離線', d['last'], d['sig'][:90])
elif sys.argv[1] == '通知':
    print(call('/api/remote/push', dict(title=sys.argv[2], text=' '.join(sys.argv[3:]))))
else:
    r = call('/api/remote/send', dict(code=sys.argv[1], do=sys.argv[2], args=dict(a.split('=', 1) for a in sys.argv[3:])))
    if r.get('shot'):
        f = rec / f'畫面_{sys.argv[1]}.jpg'; f.write_bytes(base64.b64decode(r.pop('shot').split(',')[1])); r['畫面'] = str(f)
    print(json.dumps(r, ensure_ascii=False, indent=1))
