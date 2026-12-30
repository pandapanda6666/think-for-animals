// 收推播、點了就打開翻譯機。不快取任何檔案。
addEventListener('install',()=>skipWaiting());addEventListener('activate',e=>e.waitUntil(clients.claim()));
addEventListener('push',e=>{let d={};try{d=e.data.json()}catch{}e.waitUntil(registration.showNotification(d.title||'動物翻譯機',{body:d.text||'',tag:d.tag||undefined,data:d.link||'./',vibrate:[200,100,200]}))});
addEventListener('notificationclick',e=>{e.notification.close();const u=new URL(e.notification.data||'./',registration.scope).href;e.waitUntil(clients.matchAll({type:'window',includeUncontrolled:true}).then(w=>{const c=w.find(x=>x.url.startsWith(registration.scope));return c&&u.startsWith(registration.scope)?c.focus():clients.openWindow(u)}))});
