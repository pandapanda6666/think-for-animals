const $=s=>document.querySelector(s),E=(t,p={},...k)=>{const e=Object.assign(document.createElement(t),p);e.append(...k.filter(x=>x!=null));return e};
const MUTE=location.hash.includes('mute');let KEEP='',M,sp='cat',picks={},vf=null,vol=.35;
const BASE=(window.API_BASE||'').replace(/\/+$/,'');let KEY='';try{KEY=localStorage.akey||''}catch{}
// 官網版:用登入中心的帳號，只有管理員能用
let TOK='';if(BASE){const q=new URLSearchParams(location.search),t=q.get('token');try{if(t)localStorage.panda_session_token=t;TOK=t||localStorage.panda_session_token||localStorage.sso_token||''}catch{TOK=t||''}if(t){q.delete('token');history.replaceState(null,'',location.pathname+(q.size?'?'+q:'')+location.hash)}}
const signOut=()=>{try{delete localStorage.panda_session_token;delete localStorage.sso_token}catch{}location.reload()},signIn=()=>{location.href=window.LOGIN_HUB+'?from='+encodeURIComponent(location.origin+location.pathname)};
const closed=()=>{document.body.classList.remove('wait');stopRec();document.body.replaceChildren(E('main',{className:'closed'},E('h1',{textContent:'還未開放所有受眾使用'}),E('div',{className:'btns'},E('button',{className:'main',textContent:TOK?'換帳號登入':'登入',onclick:signIn}),TOK&&E('button',{textContent:'登出',onclick:signOut}))))};
{const m=location.hash.match(/k=([\w-]+)/);if(m){KEY=m[1];try{localStorage.akey=KEY}catch{}history.replaceState(null,'',location.pathname+(MUTE?'#mute':''))}}
let asking;const askKey=bad=>asking??=new Promise(ok=>{const d=$('#keydlg');$('#keymsg').textContent=bad?'通行碼不對，請再輸入一次。':'';d.oncancel=e=>e.preventDefault();d.showModal();$('#keyform').onsubmit=e=>{e.preventDefault();KEY=$('#key').value.trim();try{localStorage.akey=KEY}catch{}d.close();asking=null;ok()}});
const api=async(u,o={})=>{let r;for(;;){const sent=KEY;try{r=await fetch(BASE+u,{...o,headers:{...o.headers,...(KEY&&{'X-Key':KEY}),...(BASE&&{'ngrok-skip-browser-warning':'1','X-Session-Token':TOK})}})}catch{throw Error('連不上伺服器，請確認電腦上的啟動視窗還開著。')}if(BASE&&(r.status===403||r.status===503)){const d=await r.clone().json().catch(()=>({}));if(d.closed){closed();return new Promise(()=>{})}if(d.starting){if((o.tries=(o.tries||0)+1)>30)throw Error('翻譯機啟動不了，請看一下電腦');dispatchEvent(new Event('starting'));await wait(3);continue}}if(r.status!==401)break;await askKey(!!sent)}if(!r.ok){let d={};try{d=await r.json()}catch{}throw Error(typeof d.detail==='string'?d.detail:'出了點問題，請再試一次')}return r};
const post=(u,d)=>api(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(r=>r.json());
// 大檔案切成 4 MB 一段傳，斷線會自動重送那一段
const CUT=4<<20,big=async(f)=>{const id=[...crypto.getRandomValues(new Uint8Array(16))].map(x=>x.toString(16).padStart(2,'0')).join('');for(let o=0;o<f.size;o+=CUT){for(let k=0;;k++){const q=new FormData;q.append('id',id);q.append('offset',o);q.append('file',f.slice(o,o+CUT),'p');try{await api('/api/part',{method:'POST',body:q});break}catch(e){if(k>4)throw e;await wait(1+k*2)}}dispatchEvent(new CustomEvent('sent',{detail:Math.min(1,(o+CUT)/f.size)}))}return id};
addEventListener('sent',e=>document.querySelectorAll('.busy').forEach(b=>b.textContent=e.detail<1?`上傳中 ${Math.floor(e.detail*100)}%`:'分析中⋯'));
const form=async(u,d)=>{if(d.file instanceof Blob&&d.file.size>CUT){const F=d.file;d={...d,file:null,part:await big(F),fname:F.name||'rec.webm',ftype:F.type}}const f=new FormData;for(const k in d)if(d[k]!=null)d[k] instanceof Blob?f.append(k,d[k],d[k].name||'rec.webm'):f.append(k,d[k]);return api(u,{method:'POST',body:f}).then(r=>r.json())};
const name=()=>$('#animal').value.trim(),wait=s=>new Promise(r=>setTimeout(r,s*1e3));
const err=(el,e)=>el.replaceChildren(E('div',{className:'card warn',textContent:e.message}));
const busy=el=>el.replaceChildren(E('div',{className:'card busy',textContent:'分析中⋯'}));
const srcs=(l,ev)=>E('details',{},E('summary',{textContent:'依據與出處'}),ev&&E('p',{textContent:'證據強度：'+ev,style:'margin:6px 0 0'}),...l);
const cite=a=>a.length?E('ul',{},...a.map(s=>E('li',{},E('a',{href:s.url,target:'_blank',rel:'noopener noreferrer',textContent:s.cite}),`(核對程度：${s.checked})`))):E('p',{textContent:'沒有附研究，屬於一般照顧經驗。',style:'margin:6px 0'});
function show(el,r){const c=E('div',{className:'card'},E('h2',{textContent:r.title}));
 if(r.confidence!=null)c.append(E('div',{className:'meter'},E('span',{textContent:'把握度 '+r.level}),E('i',{},E('b',{style:`width:${r.confidence*100}%`})),E('span',{textContent:Math.round(r.confidence*100)+'%'})));else if(r.level)c.append(E('p',{className:'tag',textContent:'把握度 '+r.level,style:'margin:0 0 6px'}));
 c.append(E('div',{textContent:r.text}));if(r.context)c.append(E('div',{textContent:r.context}));if(r.advice)c.append(E('div',{className:'tip',textContent:r.advice}));for(const w of r.warn||[])c.append(E('div',{className:'tip warn',textContent:w}));
 const a=r.auto;if(a?.type==='video')c.append(E('div',{className:'tip',textContent:`影片活動量：平均 ${Math.round(a.mean*100)}%，前半 ${Math.round(a.first*100)}%，後半 ${Math.round(a.second*100)}%。這只是動得多不多，不代表情緒。`}));
 if(r.ok||r.basis?.length)c.append(srcs([E('ul',{},...r.basis.map(b=>E('li',{textContent:b}))),cite(r.sources)],r.evidence));el.replaceChildren(c)}
// ---- 錄音：關掉降噪與自動增益，否則瀏覽器會把動物叫聲當雜音消掉
let stopRec=()=>{};
function recorder(msg,maxs,cb,label='開始錄製',ready=()=>true){const go=E('button',{type:'button',className:'main',textContent:label}),end=E('button',{type:'button',textContent:'停止錄製',disabled:true});
 go.onclick=async()=>{if(!ready())return;stopRec();go.disabled=true;let st;try{st=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}})}catch{go.disabled=false;msg.textContent='沒辦法使用麥克風。請允許瀏覽器使用麥克風，或改用「選擇檔案」。';return}
  const r=new MediaRecorder(st),b=[],t0=Date.now(),f=()=>{const n=Math.floor((Date.now()-t0)/1e3);msg.textContent=maxs?`錄製中 ${n} 秒，最多 ${maxs} 秒。`:`錄製中 ${n>59?Math.floor(n/60)+' 分 ':''}${n%60} 秒。`;if(maxs&&n>=maxs)halt()},halt=()=>{if(r.state!=='inactive')r.stop()};
  r.ondataavailable=e=>b.push(e.data);r.onstop=()=>{clearInterval(iv);st.getTracks().forEach(x=>x.stop());stopRec=()=>{};go.disabled=false;end.disabled=true;end.classList.remove('rec');msg.textContent='錄好了。';cb(new Blob(b,{type:r.mimeType}))};
  stopRec=halt;end.onclick=halt;end.disabled=false;end.classList.add('rec');r.start(maxs?undefined:1000);f();const iv=setInterval(f,250)};return[go,end]}
async function hear(f){const o=$('#aout');busy(o);try{show(o,await form('/api/listen',{file:f,species:sp,context:$('#context').value,animal:name()}))}catch(e){err(o,e)}}
// ---- 上方選擇
function setSp(s){halt();stopRec();sp=s;try{localStorage.species=s}catch{}picks={};document.querySelectorAll('#species button').forEach(b=>{b.classList.toggle('on',b.dataset.s===s);b.setAttribute('aria-pressed',b.dataset.s===s)});$('#aout').replaceChildren();$('#vout').replaceChildren();groups();signals()}
function groups(){const g=$('#groups');if(sp==='auto'){g.replaceChildren(E('p',{textContent:'請先在上面選貓、狗或雞。'}));$('#golook').disabled=true;return}$('#golook').disabled=false;
 g.replaceChildren(...Object.entries(M.looks[sp].groups).map(([k,v])=>E('div',{className:'g'},E('h3',{textContent:v.name}),E('div',{className:'btns'},...Object.entries(v.options).map(([o,t])=>{const b=E('button',{textContent:t,type:'button',onclick(){picks[k]=picks[k]===o?undefined:o;[...b.parentNode.children].forEach(x=>{x.classList.remove('on');x.setAttribute('aria-pressed','false')});if(picks[k]){b.classList.add('on');b.setAttribute('aria-pressed','true')}}});b.setAttribute('aria-pressed','false');return b})))))}
function pic(f){vf=f;const v=f.type.startsWith('video'),u=URL.createObjectURL(f);$('#pic').hidden=false;$('#live').hidden=$('#snap').hidden=true;$('#img').hidden=v;$('#vid').hidden=!v;(v?$('#vid'):$('#img')).src=u;const n=$('#seen');n.hidden=v;if(!v)seeIt(f,n)}
async function seeIt(f,n){n.className='tag';n.textContent='AI 正在看照片⋯';try{const r=await form('/api/see',{file:f});if(vf!==f)return;n.textContent=r.text;
 if(r.species&&sp==='auto')setSp(r.species);else if(r.species&&r.species!==sp){n.className='warn';n.textContent=r.text+`你選的是${M.species[sp].name}，請確認有沒有選錯。`}}catch(e){n.className='warn';n.textContent=e.message}}
// ---- 對牠說
function signals(hit){const o=$('#signals');if(sp==='auto'){o.replaceChildren(E('div',{className:'card',textContent:'請先在上面選貓、狗或雞。'}));return}const S=M.species[sp];
 o.replaceChildren(...M.speak.filter(s=>s.species===sp).map(s=>{const c=E('div',{className:'card sig'+(s.id===hit?' hit':'')},E('h2',{textContent:s.say}),E('div',{className:'tag',textContent:`給牠${s.how}・證據強度：${s.evidence}`}),E('div',{textContent:s.note})),b=E('div',{className:'btns'});
  if(s.sound==='voice'){const m=E('p',{className:'hint',textContent:'先錄下你平常叫牠的語氣，1 到 5 秒。'});const named=()=>{if(name())return true;m.textContent='請先在上面填牠的名字。';return false};const up=async f=>{if(!named())return;try{const q=await form('/api/voice',{file:f,animal:name(),species:sp});m.textContent=`已存好 ${q.seconds} 秒。`}catch(e){m.textContent=e.message}};const i=E('input',{type:'file',accept:'audio/*',onchange(){i.files[0]&&up(i.files[0])}});if(CANREC)b.append(...recorder(m,5,up,'開始錄製',named));b.append(E('label',{className:'btn'},'選聲音檔',i));c.append(m)}
  const go=E('button',{className:'main',textContent:'開始播放'}),end=E('button',{textContent:'停止播放',disabled:true}),st=E('p',{className:'hint',hidden:true});st.setAttribute('aria-live','polite');const ui={say(t){st.hidden=!t;st.textContent=t||''},busy(x){go.disabled=x;end.disabled=!x;end.classList.toggle('rec',x)}};end.onclick=halt;go.onclick=()=>play(s,ui);
  b.append(go,end,E('button',{textContent:'測試有沒有用',onclick:()=>ask(s)}));c.append(b,st,srcs([cite(s.sources)]));return c}),
 E('div',{className:'card hint',textContent:`${S.name}的聽覺：${S.hearing}。視覺：${S.vision}。`}));if(hit)o.querySelector('.hit').scrollIntoView({block:'center'})}
const CANREC=isSecureContext&&!!navigator.mediaDevices,dlg=$('#dlg'),D=(...k)=>{dlg.replaceChildren(...k.filter(Boolean));if(!dlg.open)dlg.showModal()};
const okd=new Set;   // 這次開著網頁時，已確認過是自己照顧的動物
function confirmFor(s,trial,start){const m=E('p',{className:'warn'}),c1=E('input',{type:'checkbox',checked:okd.has(name())}),c2=E('input',{type:'checkbox'});
 const go=E('button',{className:'main',textContent:'開始',async onclick(){unlock();go.disabled=true;au.pause();try{await start(c1.checked,c2.checked)}catch(e){m.textContent=e.message;go.disabled=false}}});
 const try1=s.sound&&E('button',{textContent:'開始試聽',async onclick(){if(try1.on){au.pause();return}try{const r=await api(`/api/preview/${s.id}?animal=${encodeURIComponent(name())}`);m.textContent='';try1.on=true;try1.textContent='停止試聽';await sound(URL.createObjectURL(await r.blob()))}catch(e){m.textContent=e.message}try1.on=false;try1.textContent='開始試聽'}});
 dlg.onclose=()=>{if(try1?.on)au.pause()};dlg.oncancel=halt;
 D(E('h2',{textContent:(trial?'測試：':'')+s.say}),trial&&E('p',{textContent:'每次會隨機播真訊號或對照'+(s.visual?'（靜止的圖）':'（相同音量的噪音）')+'，不會告訴你是哪一種。各累積 6 次就能算出結果。評分的人最好戴耳塞，或看靜音錄影評分。'}),
  E('label',{className:'ck'},c1,'這是我照顧的動物，牠現在清醒、可以自由離開'),s.need_food&&E('label',{className:'ck'},c2,'我手邊有真的食物，播完就給牠'),
  s.sound&&E('p',{className:'hint',textContent:'喇叭離牠至少 1 公尺，聲音不要大過平常說話。'}),m,E('div',{className:'btns'},go,try1,E('button',{textContent:'取消',onclick:()=>dlg.close()})))}
const named=()=>{if(name())return true;$('#saymsg').textContent='請先在上面填牠的名字，才能分開記錄每一隻。';$('#animal').focus();return false};
const claim=async(s,trial,mine,food)=>{const n=name(),p=await post('/api/play',{animal:n,signal:s.id,trial,mine,food});okd.add(n);return p};
function ask(s){if(!named())return;halt();confirmFor(s,true,async(a,b)=>session(s,await claim(s,true,a,b),true,{say(t){t?D(E('h2',{textContent:t}),E('div',{className:'btns'},E('button',{className:'rec',textContent:'停止',onclick:halt}))):dlg.close()},busy(){}}))}
async function play(s,ui){if(!named())return;halt();const start=async(a,b)=>{ui.busy(true);let p;try{p=await claim(s,false,a,b)}catch(e){ui.busy(false);throw e}if(dlg.open)dlg.close();session(s,p,false,ui)};
 // 確認過的動物直接播；「有食物」的訊號每次都要再確認
 if(okd.has(name())&&!s.need_food){unlock();try{await start(true,false)}catch(e){ui.say(e.message)}}else confirmFor(s,false,start)}
const au=new Audio,QUIET='data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAEAfAAABAAgAZGF0YQIAAACAgA==';
function unlock(){au.onended=au.onpause=au.onerror=null;au.muted=MUTE;au.src=QUIET;au.play().catch(()=>{})}   // 手機要在按下按鈕的當下播過一次，之後才准自動播
function sound(u){au.onended=au.onpause=au.onerror=null;au.src=u;au.volume=vol;au.muted=MUTE;return new Promise((r,j)=>{au.onended=au.onpause=r;au.onerror=()=>j(Error('播不出聲音'));au.play().catch(e=>e.name==='AbortError'?r():j(Error('瀏覽器擋住了播放，請再按一次')))})}
let run=null;function halt(){if(!run)return;run.on=false;au.pause();if(!$('#stage').hidden)$('#stop').click();run.wake?.()}
const LV=['沒注意','看或轉耳朵','走近或持續注意','主動互動'];
async function session(s,p,trial,ui){const me=run={on:true};let b=0,a=0,played=false;const cnt=async(t,n)=>{for(;n>0&&me.on;n--){ui.say(`${t}（${n} 秒）`);await Promise.race([wait(1),new Promise(r=>me.wake=r)])}};
 ui.busy(true);try{await cnt('先觀察牠，不要出聲',trial?8:3);
  if(me.on){played=true;ui.say('播放中⋯');if(p.visual){if(trial)dlg.close();await runStage(p.visual,!p.m,12)}else{const w=await (await api(p.audio)).blob();if(me.on)await sound(URL.createObjectURL(w));else played=false}}
  if(me.on)await cnt('看牠的反應',trial?8:4)}catch(e){run=null;ui.busy(false);if(trial)D(E('p',{className:'warn',textContent:e.message}),E('button',{textContent:'關閉',onclick:()=>dlg.close()}));else ui.say(e.message);return}
 if(run===me)run=null;ui.busy(false);ui.say(me.on?'':'已停止播放。');if(!played){if(trial)dlg.close();return}
 const pick=(t,set)=>{const g=E('div',{className:'btns'},...LV.map((x,i)=>E('button',{textContent:x,onclick(e){[...g.children].forEach(q=>q.classList.remove('on'));e.target.classList.add('on');set(i)}})));g.children[0].classList.add('on');return E('div',{className:'g'},E('h3',{textContent:t}),g)};
 const f=E('input',{type:'checkbox'}),m=E('p',{className:'warn'});
 D(E('h2',{textContent:'牠有什麼反應？'}),pick('播放前',i=>b=i),pick('播放後',i=>a=i),E('label',{className:'ck'},f,'牠害怕、躲開或想離開'),m,E('div',{className:'btns'},E('button',{className:'main',textContent:'記下來',async onclick(){try{const r=await post('/api/reaction',{play:p.play,before:b,after:a,fear:f.checked});D(E('h2',{textContent:r.text}),r.result&&E('p',{textContent:r.result.text}),s.need_food&&E('p',{textContent:'記得現在就給牠食物。'}),E('button',{className:'main',textContent:'好',onclick:()=>dlg.close()}));names()}catch(e){m.textContent=e.message}}}),E('button',{textContent:'不記錄',onclick:()=>dlg.close()})))}
// ---- 紀錄
async function log(){const o=$('#results');if(!name()){o.replaceChildren(E('div',{className:'card',textContent:'先在上面填牠的名字，就會顯示牠的紀錄。'}));return}
 try{const r=await (await api('/api/results?animal='+encodeURIComponent(name()))).json();o.replaceChildren(E('div',{className:'card'},E('h2',{textContent:'這些訊號對牠有用嗎'}),...(r.trials.length?r.trials.map(t=>E('div',{className:'tip'},E('h3',{textContent:t.say}),t.text+(t.n_signal?` 平均變化：真訊號 ${t.mean_signal}，對照 ${t.mean_control}。`:'')+(t.fear?` 其中 ${t.fear} 次牠害怕或躲開。`:''))):['還沒有測試。到「文字 → 動物」按「測試有沒有用」。'])),
  E('div',{className:'card'},E('h2',{textContent:'最近的紀錄'}),r.log.length?E('table',{},...r.log.map(l=>E('tr',{},E('td',{textContent:l.when.slice(5,16).replace('T',' ')}),E('td',{textContent:l.what}),E('td',{textContent:l.note})))):'還沒有紀錄。'))}catch(e){err(o,e)}}
async function names(){M=await (await api('/api/meta')).json();KEEP=M.keep?'測試期間，檔案和回覆會留在執行翻譯機的電腦，不會傳到別處。':'錄音只送到執行翻譯機的電腦，分析完就刪除。';if($('#keepmsg'))$('#keepmsg').textContent=KEEP;$('#names').replaceChildren(...M.animals.map(a=>E('option',{value:a[0]})))}
function tab(t){halt();stopRec();document.querySelectorAll('#tabs button').forEach(b=>{const on=b.dataset.t===t;b.setAttribute('aria-selected',on);$('#t-'+b.dataset.t).hidden=!on});if(t==='log')log()}
function mode(t){stopRec();document.querySelectorAll('#mode button').forEach(b=>{const on=b.dataset.m===t;b.classList.toggle('on',on);b.setAttribute('aria-pressed',on);$('#m-'+b.dataset.m).hidden=!on})}
if(BASE){document.body.classList.add('wait');addEventListener('starting',()=>document.body.dataset.w='電腦上的翻譯機啟動中⋯')}
let cam;(async()=>{if(BASE&&!TOK){document.body.classList.remove('wait');closed();return}try{await names()}catch(e){err($('main'),e);return}finally{document.body.classList.remove('wait')}
 $('#species').append(...[['auto','自動'],...Object.entries(M.species).map(([k,v])=>[k,v.name])].map(([k,n])=>{const b=E('button',{textContent:n,onclick:()=>setSp(k)});b.dataset.s=k;return b}));$('#context').append(...Object.entries(M.contexts).map(([k,v])=>E('option',{value:k,textContent:v})));
 try{$('#animal').value=localStorage.animal||''}catch{}$('#animal').onchange=()=>{try{localStorage.animal=name()}catch{}if(!$('#t-log').hidden)log()};
 document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>tab(b.dataset.t));$('#recbtns').append(...recorder($('#recmsg'),0,hear));$('#vol').value=vol*100;$('#vol').oninput=e=>{vol=e.target.value/100;if(run)au.volume=vol};document.querySelectorAll('#mode button').forEach(b=>b.onclick=()=>mode(b.dataset.m));{let s='auto';try{s=localStorage.species||s}catch{}setSp(s==='auto'||M.species[s]?s:'auto')}mode('listen');tab('hear');
 if(!CANREC){$('#recbtns').hidden=$('#cam').hidden=true;$('#recmsg').textContent='這個網址不是 HTTPS，瀏覽器不開放直接錄音。請先用手機錄好，再按「選擇檔案」。'+KEEP}
 $('#afile').onchange=e=>{e.target.files[0]&&hear(e.target.files[0]);e.target.value=''};
 $('#vfile').onchange=e=>{e.target.files[0]&&pic(e.target.files[0])};
 $('#cam').onclick=async()=>{try{cam=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'}})}catch{err($('#vout'),Error('沒辦法使用相機。請允許瀏覽器使用相機，或改選照片。'));return}$('#pic').hidden=$('#live').hidden=$('#snap').hidden=false;$('#img').hidden=$('#vid').hidden=true;$('#live').srcObject=cam};
 $('#snap').onclick=()=>{const v=$('#live'),c=E('canvas',{width:v.videoWidth,height:v.videoHeight});c.getContext('2d').drawImage(v,0,0);cam.getTracks().forEach(t=>t.stop());c.toBlob(b=>pic(new File([b],'cam.jpg',{type:'image/jpeg'})),'image/jpeg',.92)};
 $('#golook').onclick=async()=>{const o=$('#vout');busy(o);try{show(o,await form('/api/look',{species:sp,picks:JSON.stringify(picks),animal:name(),file:vf}))}catch(e){err(o,e)}};
 $('#sayform').onsubmit=async e=>{e.preventDefault();const m=$('#saymsg');if(sp==='auto'){m.textContent='請先在上面選貓、狗或雞。';return}m.textContent='尋找中⋯沒有現成對應時會請本機 AI 判斷，約需半分鐘。';try{const r=await post('/api/intent',{species:sp,text:$('#say').value});m.textContent=r.id?`最接近的訊號已標出來（${r.how}判斷）。`:r.text;signals(r.id)}catch(x){m.textContent=x.message}}})();
