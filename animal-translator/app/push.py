"""系統推播(Web Push):網頁關著也收得到。內容依 RFC 8291 加密,只有那台裝置解得開。"""
import base64, json, os, time, urllib.error, urllib.request
from urllib.parse import urlsplit
from cryptography.hazmat.primitives import hashes, serialization as Z
from cryptography.hazmat.primitives.asymmetric import ec, utils
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

HOSTS = ('fcm.googleapis.com', 'push.services.mozilla.com', 'push.apple.com', 'notify.windows.com')      # 只送到瀏覽器廠商的推播服務
SITE = 'https://pandapanda6666.github.io'
b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b'=').decode()
un64 = lambda s: base64.urlsafe_b64decode(s + '=' * (-len(s) % 4))
raw = lambda k: k.public_bytes(Z.Encoding.X962, Z.PublicFormat.UncompressedPoint)


def hkdf(salt, key, info, n): return HKDF(hashes.SHA256(), n, salt, info).derive(key)


def seal(data, p256dh, auth):
    """aes128gcm 加密"""
    ua = un64(p256dh); me = ec.generate_private_key(ec.SECP256R1()); pub = raw(me.public_key())
    s = me.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), ua))
    ikm = hkdf(un64(auth), s, b'WebPush: info\0' + ua + pub, 32); salt = os.urandom(16)
    body = AESGCM(hkdf(salt, ikm, b'Content-Encoding: aes128gcm\0', 16)).encrypt(hkdf(salt, ikm, b'Content-Encoding: nonce\0', 12), data + b'\2', None)
    return salt + (4096).to_bytes(4, 'big') + bytes([len(pub)]) + pub + body


def check(sub):
    u = urlsplit(str(sub.get('endpoint', ''))); h = u.hostname or ''
    if u.scheme != 'https' or u.port not in (None, 443) or not any(h == x or h.endswith('.' + x) for x in HOSTS): raise ValueError('不支援這個瀏覽器的推播')
    k = sub.get('keys') or {}
    if len(un64(str(k.get('p256dh', '')))) != 65 or len(un64(str(k.get('auth', '')))) != 16: raise ValueError('推播資料不完整')
    return dict(endpoint=sub['endpoint'][:1000], keys=dict(p256dh=k['p256dh'], auth=k['auth']))


class Push:
    def __init__(self, d):
        self.f = d / '推播裝置.json'; self.S = json.loads(self.f.read_text(encoding='utf8')) if self.f.exists() else {}
        f = d / '推播金鑰.pem'
        if not f.exists():
            f.write_bytes(ec.generate_private_key(ec.SECP256R1()).private_bytes(Z.Encoding.PEM, Z.PrivateFormat.PKCS8, Z.NoEncryption()))
        self.k = Z.load_pem_private_key(f.read_bytes(), None); self.pub = b64(raw(self.k.public_key()))

    def save(self): self.f.write_text(json.dumps(self.S, ensure_ascii=False, indent=1), encoding='utf8')

    def add(self, sub, app, code):
        s = check(sub); self.S[s['endpoint']] = dict(sub=s, app=str(app or '')[:20], code=str(code or '')[:6], when=time.strftime('%Y-%m-%d %H:%M')); self.save(); return s

    def all(self, msg):
        out = []
        for e, v in list(self.S.items()):
            try: n = self.send(v['sub'], msg)
            except Exception as x: n = repr(x)[:80]
            if n in (404, 410): self.S.pop(e, None); self.save()
            out.append(dict(app=v['app'], code=v['code'], service=urlsplit(e).hostname, status=n))
        return out

    def send(self, sub, msg):
        """回傳推播服務的狀態碼;404/410 表示那台已取消訂閱"""
        u = urlsplit(sub['endpoint'])
        t = b64(b'{"typ":"JWT","alg":"ES256"}') + '.' + b64(json.dumps(dict(aud=f'{u.scheme}://{u.netloc}', exp=int(time.time()) + 3600, sub=SITE)).encode())
        r, s = utils.decode_dss_signature(self.k.sign(t.encode(), ec.ECDSA(hashes.SHA256()))); jwt = t + '.' + b64(r.to_bytes(32, 'big') + s.to_bytes(32, 'big'))
        q = urllib.request.Request(sub['endpoint'], seal(json.dumps(msg, ensure_ascii=False).encode()[:3000], **sub['keys']), method='POST',
                                   headers={'Content-Encoding': 'aes128gcm', 'Content-Type': 'application/octet-stream', 'TTL': '86400', 'Urgency': 'high', 'Authorization': f'vapid t={jwt}, k={self.pub}'})
        try:
            with urllib.request.urlopen(q, timeout=20) as a: return a.status
        except urllib.error.HTTPError as e: return e.code
