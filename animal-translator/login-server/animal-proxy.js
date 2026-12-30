// 動物翻譯機入口:/animal/api/* → 這台電腦的翻譯機(127.0.0.1:8791)。
// 只有登入中的管理員能用;其他人一律回「還未開放所有受眾使用」。翻譯機沒開時會自動啟動。
const http = require('http'), fs = require('fs'), path = require('path');
const { spawn } = require('child_process');
const SITES = new Set(['https://pandapanda6666.github.io', 'https://think-for-animals.vercel.app']);
const OK = /^\/api\/[a-z0-9_/-]+$/i, PASS = ['content-type', 'content-length', 'accept'];
module.exports = function ({ getSessionUsername, isAdminUser, isBanned, isLocal = () => false, notify, dir, port = 8791, py = 'py', args = ['-3.12'] }) {
  let busy = 0, started = 0;
  function start() {
    if (Date.now() - started < 60000) return; started = Date.now();
    const f = path.join(dir, 'app', 'server.py'); if (!fs.existsSync(f)) return;
    const c = spawn(py, [...args, f], { cwd: dir, detached: true, stdio: 'ignore', windowsHide: true });
    c.on('error', (e) => console.error('[動物翻譯機] 啟動失敗', e.message)); c.unref();
  }
  setTimeout(start, 3000).unref();      // 跟著登入伺服器一起開，第一次用不必等(已經在執行時它會自己結束)
  return (req, res) => {
    const o = req.headers.origin, cors = { Vary: 'Origin', 'Cache-Control': 'no-store' };
    if (SITES.has(o)) Object.assign(cors, { 'Access-Control-Allow-Origin': o, 'Access-Control-Allow-Headers': 'content-type,x-session-token,x-key,ngrok-skip-browser-warning', 'Access-Control-Allow-Methods': 'GET,POST', 'Access-Control-Max-Age': '600' });
    const say = (c, d) => { if (res.headersSent) return res.destroy(); res.writeHead(c, { ...cors, 'Content-Type': 'application/json; charset=utf-8' }); res.end(JSON.stringify(d)); };
    if (o && !SITES.has(o)) return say(403, { detail: '這個網站沒有被允許' });
    if (req.method === 'OPTIONS') { res.writeHead(204, cors); return res.end(); }
    const p = req.url.split('?')[0];
    // 只有這台電腦上的程式能發管理員通知
    if (p === '/notify' && req.method === 'POST' && notify && isLocal(req) && !o) {
      let b = ''; req.setEncoding('utf8'); req.on('data', (c) => { if (b.length < 4000) b += c; });
      req.on('end', () => { try { const d = JSON.parse(b); notify({ source: '動物翻譯機', title: String(d.title).slice(0, 60), message: String(d.message || ''), link: String(d.link || '') }); say(200, { ok: true }); } catch (e) { say(400, { detail: '內容有誤' }); } });
      return;
    }
    if (!['GET', 'POST'].includes(req.method) || !OK.test(p)) return say(404, { detail: '沒有這個功能' });
    // 只看標頭裡的憑證，不接受網址或內容裡的
    const user = getSessionUsername({ headers: { 'x-session-token': String(req.headers['x-session-token'] || '') } });
    if (!user || !isAdminUser(user) || isBanned(user)) return say(403, { detail: '還未開放所有受眾使用', closed: true, login: !!user });
    if (busy >= 12) return say(503, { detail: '現在太忙，請等一下再試' });
    const h = { host: '127.0.0.1:' + port }; for (const k of PASS) if (req.headers[k]) h[k] = req.headers[k];
    busy++; res.on('close', () => { busy--; q.destroy(); });
    const q = http.request({ host: '127.0.0.1', port, method: req.method, path: req.url, headers: h, timeout: 30 * 60000 }, (r) => {
      const t = { ...cors }; for (const k of ['content-type', 'content-length']) if (r.headers[k]) t[k] = r.headers[k];
      res.writeHead(r.statusCode, t); r.pipe(res); r.on('error', () => res.destroy());
    });
    q.on('timeout', () => q.destroy(new Error('timeout')));
    q.on('error', (e) => { if (e.code === 'ECONNREFUSED') { start(); say(503, { detail: '翻譯機正在啟動，請等一下', starting: true }); } else say(502, { detail: '連不上電腦上的翻譯機' }); });
    req.pipe(q);
  };
};
