// 放在官網時，經由登入伺服器連到電腦上的翻譯機;在自己電腦上開時留空=同一台。
window.API_BASE = /\.(github\.io|vercel\.app)$/.test(location.hostname) ? 'https://tile-amber-unit.ngrok-free.dev/animal' : '';
window.LOGIN_HUB = 'https://pandapandaai.vercel.app/login-hub/';
