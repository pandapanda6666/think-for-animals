const $=s=>document.querySelector(s),E=(t,p={},...k)=>{const e=Object.assign(document.createElement(t),p);e.append(...k.filter(x=>x!=null));return e};
const MUTE=location.hash.includes('mute');let M,sp='cat',picks={},vf=null,vol=.35;
const BASE=(window.API_BASE||'').replace(/\/+$/,'');let KEY='';try{KEY=localStorage.akey||''}catch{}
{const m=location.hash.match(/k=([\w-]+)/);if(m){KEY=m[1];try{localStorage.akey=KEY}catch{}history.replaceState(null,'',location.pathname+(MUTE?'#mute':''))}}
let asking;const askKey=bad=>asking??=new Promise(ok=>{const d=$('#keydlg');$('#keymsg').textContent=bad?'通行碼不對，請再輸入一次。':'';d.oncancel=e=>e.preventDefault();d.showModal();$('#keyform').onsubmit=e=>{e.preventDefault();KEY=$('#key').value.trim();try{localStorage.akey=KEY}catch{}d.close();asking=null;ok()}});
const api=async(u,o={})=>{let r;for(;;){const sent=KEY;try{r=await fetch(BASE+u,{...o,headers:{...o.headers,...(KEY&&{'X-Key':KEY})}})}catch{throw Error('連不上伺服器，請確認電腦上的啟動視窗還開著。')}if(r.status!==401)break;await askKey(!!sent)}if(!r.ok){let d={};try{d=await r.json()}catch{}throw Error(typeof d.detail==='string'?d.detail:'出了點問題，請再試一次')}return r};
const post=(u,d)=>api(u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(d)}).then(r=>r.json());
const form=(u,d)=>{const f=new FormData;for(const k in d)if(d[k]!=null)d[k] instanceof Blob?f.append(k,d[k],d[k].name||'rec.webm'):f.append(k,d[k]);return api(u,{method:'POST',body:f}).then(r=>r.json())};
const name=()=>$('#animal').value.trim(),wait=s=>new Promise(r=>setTimeout(r,s*1e3));
const err=(el,e)=>el.replaceChildren(E('div',{className:'card warn',textContent:e.message}));
const busy=el=>el.replaceChildren(E('div',{className:'card',textContent:'分析中⋯'}));
const srcs=(l,ev)=>E('details',{},E('summary',{textContent:'依據與出處'}),ev&&E('p',{textContent:'證據強度:'+ev,style:'margin:6px 0 0'}),...l);
const cite=a=>a.length?E('ul',{},...a.map(s=>E('li',{},E('a',{href:s.url,target:'_blank',rel:'noopener noreferrer',textContent:s.cite}),`(核對程度:${s.checked})`))):E('p',{textContent:'沒有附研究，屬於一般照顧經驗。',style:'margin:6px 0'});
function show(el,r){const c=E('div',{className:'card'},E('h2',{textContent:r.title}));
 if(r.confidence!=null)c.append(E('div',{className:'meter'},E('span',{textContent:'把握度 '+r.level}),E('i',{},E('b',{style:`width:${r.confidence*100}%`})),E('span',{textContent:Math.round(r.confidence*100)+'%'})));else if(r.level)c.append(E('p',{className:'tag',textContent:'把握度 '+r.level,style:'margin:0 0 6px'}));
 c.append(E('div',{textContent:r.text}));if(r.context)c.append(E('div',{textContent:r.context}));if(r.advice)c.append(E('div',{className:'tip',textContent:r.advice}));for(const w of r.warn||[])c.append(E('div',{className:'tip warn',textContent:w}));
 const a=r.auto;if(a?.type==='video')c.append(E('div',{className:'tip',textContent:`影片活動量：平均 ${Math.round(a.mean*100)}%，前半 ${Math.round(a.first*100)}%，後半 ${Math.round(a.second*100)}%。這只是動得多不多，不代表情緒。`}));if(a?.faces?.length&&sp==='cat')c.append(E('div',{className:'tip',textContent:'照片裡偵測到貓的正臉。'}));
 if(r.ok||r.basis?.length)c.append(srcs([E('ul',{},...r.basis.map(b=>E('li',{textContent:b}))),cite(r.sources)],r.evidence));el.replaceChildren(c)}
// ---- 錄音：關掉降噪與自動增益，否則瀏覽器會把動物叫聲當雜音消掉
async function recorder(btn,msg,maxs,cb){if(btn._r){btn._r.stop();return}let st;try{st=await navigator.mediaDevices.getUserMedia({audio:{echoCancellation:false,noiseSuppression:false,autoGainControl:false}})}catch{msg.textContent='沒辦法使用麥克風。請允許瀏覽器使用麥克風，或改用「選擇檔案」。';return}
 const r=new MediaRecorder(st),b=[],t=btn.textContent;btn._r=r;r.ondataavailable=e=>b.push(e.data);btn.classList.add('rec');let n=0;const f=()=>btn.textContent=`停止(${n++} 秒)`;f();const iv=setInterval(()=>n>maxs?r.stop():f(),1000);
 r.onstop=()=>{clearInterval(iv);st.getTracks().forEach(x=>x.stop());btn._r=null;btn.classList.remove('rec');btn.textContent=t;cb(new Blob(b,{type:r.mimeType}))};r.start()}
async function hear(f){const o=$('#aout');busy(o);try{show(o,await form('/api/listen',{file:f,species:sp,context:$('#context').value,animal:name()}))}catch(e){err(o,e)}}
// ---- 上方選擇
function setSp(s){sp=s;picks={};document.querySelectorAll('#species button').forEach(b=>{b.classList.toggle('on',b.dataset.s===s);b.setAttribute('aria-pressed',b.dataset.s===s)});$('#aout').replaceChildren();$('#vout').replaceChildren();groups();signals()}
function groups(){const g=$('#groups');if(sp==='auto'){g.replaceChildren(E('p',{textContent:'請先在上面選貓、狗或雞。'}));$('#golook').disabled=true;return}$('#golook').disabled=false;
 g.replaceChildren(...Object.entries(M.looks[sp].groups).map(([k,v])=>E('div',{className:'g'},E('h3',{textContent:v.name}),E('div',{className:'btns'},...Object.entries(v.options).map(([o,t])=>{const b=E('button',{textContent:t,type:'button',onclick(){picks[k]=picks[k]===o?undefined:o;[...b.parentNode.children].forEach(x=>{x.classList.remove('on');x.setAttribute('aria-pressed','false')});if(picks[k]){b.classList.add('on');b.setAttribute('aria-pressed','true')}}});b.setAttribute('aria-pressed','false');return b})))))}
function pic(f){vf=f;const v=f.type.startsWith('video'),u=URL.createObjectURL(f);$('#pic').hidden=false;$('#live').hidden=$('#snap').hidden=true;$('#img').hidden=v;$('#vid').hidden=!v;(v?$('#vid'):$('#img')).src=u}
// ---- 對牠說
function signals(hit){const o=$('#signals');if(sp==='auto'){o.replaceChildren(E('div',{className:'card',textContent:'請先在上面選貓、狗或雞。'}));return}const S=M.species[sp];
 o.replaceChildren(...M.speak.filter(s=>s.species===sp).map(s=>{const c=E('div',{className:'card sig'+(s.id===hit?' hit':'')},E('h2',{textContent:s.say}),E('div',{className:'tag',textContent:`給牠${s.how}・證據強度:${s.evidence}`}),E('div',{textContent:s.note})),b=E('div',{className:'btns'});
  if(s.sound==='voice'){const m=E('p',{className:'hint',textContent:'用你平常叫牠的語氣，錄 1 到 5 秒。'}),r=E('button',{textContent:'錄我的聲音',hidden:!isSecureContext||!navigator.mediaDevices});const up=async f=>{if(!name()){m.textContent='請先在上面填牠的名字。';return}try{const q=await form('/api/voice',{file:f,animal:name(),species:sp});m.textContent=`已存好 ${q.seconds} 秒。`}catch(e){m.textContent=e.message}};r.onclick=()=>recorder(r,m,5,up);const i=E('input',{type:'file',accept:'audio/*',onchange(){i.files[0]&&up(i.files[0])}});b.append(r,E('label',{className:'btn'},'選聲音檔',i));c.append(m)}
  b.append(E('button',{className:'main',textContent:s.visual?'給牠看':'播給牠聽',onclick:()=>ask(s,false)}),E('button',{textContent:'測試有沒有用',onclick:()=>ask(s,true)}));c.append(b,srcs([cite(s.sources)]));return c}),
 E('div',{className:'card hint',textContent:`${S.name}的聽覺:${S.hearing}。視覺:${S.vision}。`}));if(hit)o.querySelector('.hit').scrollIntoView({block:'center'})}
const dlg=$('#dlg'),D=(...k)=>{dlg.replaceChildren(...k.filter(Boolean));if(!dlg.open)dlg.showModal()};
function ask(s,trial){if(!name()){$('#saymsg').textContent='請先在上面填牠的名字，才能分開記錄每一隻。';$('#animal').focus();return}
 const m=E('p',{className:'warn'}),c1=E('input',{type:'checkbox'}),c2=E('input',{type:'checkbox'}),v=E('input',{type:'range',min:10,max:60,value:vol*100,oninput(){vol=v.value/100}});v.setAttribute('aria-label','音量');
 const go=E('button',{className:'main',textContent:'開始',async onclick(){go.disabled=true;try{const p=await post('/api/play',{animal:name(),signal:s.id,trial,mine:c1.checked,food:c2.checked});await session(s,p,trial)}catch(e){m.textContent=e.message;go.disabled=false}}});
 D(E('h2',{textContent:(trial?'測試:':'')+s.say}),trial&&E('p',{textContent:'每次會隨機播真訊號或對照'+(s.visual?'(靜止的圖)':'(相同音量的噪音)')+',不會告訴你是哪一種。各累積 6 次就能算出結果。評分的人最好戴耳塞，或看靜音錄影評分。'}),
  E('label',{className:'ck'},c1,'這是我照顧的動物，牠現在清醒、可以自由離開'),s.need_food&&E('label',{className:'ck'},c2,'我手邊有真的食物，播完就給牠'),
  s.sound&&E('div',{className:'row',style:'margin:12px 0 0'},'音量',v),s.sound&&E('p',{className:'hint',textContent:'喇叭離牠至少 1 公尺，聲音不要大過平常說話。'}),m,
  E('div',{className:'btns'},go,s.sound&&E('button',{textContent:'我先試聽',async onclick(){try{const r=await api(`/api/preview/${s.id}?animal=${encodeURIComponent(name())}`);m.textContent='';sound(URL.createObjectURL(await r.blob()))}catch(e){m.textContent=e.message}}}),E('button',{textContent:'取消',onclick:()=>dlg.close()})))}
let au;function sound(u){au?.pause();au=new Audio(u);au.volume=vol;au.muted=MUTE;return new Promise((r,j)=>{au.onended=au.onpause=r;au.onerror=()=>j(Error('播不出聲音'));au.play().catch(()=>j(Error('瀏覽器擋住了播放，請再按一次')))})}
const LV=['沒注意','看或轉耳朵','走近或持續注意','主動互動'];
async function session(s,p,trial){let b=0,a=0,on=true;const cnt=async(t,n)=>{for(;n>0&&on;n--){D(E('h2',{textContent:t}),E('div',{className:'big',textContent:n}),E('div',{className:'btns'},E('button',{textContent:'停止',onclick(){on=false;au?.pause();dlg.close()}})));await wait(1)}};
 await cnt('先觀察牠，不要出聲',trial?8:3);if(!on)return;
 try{if(p.visual){dlg.close();await runStage(p.visual,!p.m,12)}else{D(E('h2',{textContent:'播放中'}),E('div',{className:'btns'},E('button',{textContent:'馬上停止',onclick(){au?.pause()}})));await sound(URL.createObjectURL(await (await api(p.audio)).blob()))}}catch(e){D(E('p',{className:'warn',textContent:e.message}),E('button',{textContent:'關閉',onclick:()=>dlg.close()}));return}
 await cnt('看牠的反應',trial?8:4);if(!on)return;
 const pick=(t,set)=>{const g=E('div',{className:'btns'},...LV.map((x,i)=>E('button',{textContent:x,onclick(e){[...g.children].forEach(q=>q.classList.remove('on'));e.target.classList.add('on');set(i)}})));g.children[0].classList.add('on');return E('div',{className:'g'},E('h3',{textContent:t}),g)};
 const f=E('input',{type:'checkbox'}),m=E('p',{className:'warn'});
 D(E('h2',{textContent:'牠有什麼反應？'}),pick('播放前',i=>b=i),pick('播放後',i=>a=i),E('label',{className:'ck'},f,'牠害怕、躲開或想離開'),m,E('div',{className:'btns'},E('button',{className:'main',textContent:'記下來',async onclick(){try{const r=await post('/api/reaction',{play:p.play,before:b,after:a,fear:f.checked});D(E('h2',{textContent:r.text}),r.result&&E('p',{textContent:r.result.text}),s.need_food&&E('p',{textContent:'記得現在就給牠食物。'}),E('button',{className:'main',textContent:'好',onclick:()=>dlg.close()}));names()}catch(e){m.textContent=e.message}}}),E('button',{textContent:'不記錄',onclick:()=>dlg.close()})))}
// ---- 紀錄
async function log(){const o=$('#results');if(!name()){o.replaceChildren(E('div',{className:'card',textContent:'先在上面填牠的名字，就會顯示牠的紀錄。'}));return}
 try{const r=await (await api('/api/results?animal='+encodeURIComponent(name()))).json();o.replaceChildren(E('div',{className:'card'},E('h2',{textContent:'這些訊號對牠有用嗎'}),...(r.trials.length?r.trials.map(t=>E('div',{className:'tip'},E('h3',{textContent:t.say}),t.text+(t.n_signal?` 平均變化：真訊號 ${t.mean_signal},對照 ${t.mean_control}。`:'')+(t.fear?` 其中 ${t.fear} 次牠害怕或躲開。`:''))):['還沒有測試。到「對牠說」按「測試有沒有用」。'])),
  E('div',{className:'card'},E('h2',{textContent:'最近的紀錄'}),r.log.length?E('table',{},...r.log.map(l=>E('tr',{},E('td',{textContent:l.when.slice(5,16).replace('T',' ')}),E('td',{textContent:l.what}),E('td',{textContent:l.note})))):'還沒有紀錄。'))}catch(e){err(o,e)}}
async function names(){M=await (await api('/api/meta')).json();$('#names').replaceChildren(...M.animals.map(a=>E('option',{value:a[0]})))}
function tab(t){document.querySelectorAll('#tabs button').forEach(b=>{const on=b.dataset.t===t;b.setAttribute('aria-selected',on);$('#t-'+b.dataset.t).hidden=!on});if(t==='log')log()}
let cam;(async()=>{try{await names()}catch(e){err($('main'),e);return}
 $('#species').append(...[['auto','自動'],...Object.entries(M.species).map(([k,v])=>[k,v.name])].map(([k,n])=>{const b=E('button',{textContent:n,onclick:()=>setSp(k)});b.dataset.s=k;return b}));$('#context').append(...Object.entries(M.contexts).map(([k,v])=>E('option',{value:k,textContent:v})));
 try{$('#animal').value=localStorage.animal||''}catch{}$('#animal').onchange=()=>{try{localStorage.animal=name()}catch{}if(!$('#t-log').hidden)log()};
 document.querySelectorAll('#tabs button').forEach(b=>b.onclick=()=>tab(b.dataset.t));setSp('cat');tab('listen');
 if(!isSecureContext||!navigator.mediaDevices){$('#rec').hidden=$('#cam').hidden=true;$('#recmsg').textContent='這個網址不是 HTTPS，瀏覽器不開放直接錄音。請先用手機錄好，再按「選擇檔案」。'}
 $('#rec').onclick=()=>recorder($('#rec'),$('#recmsg'),20,hear);$('#afile').onchange=e=>{e.target.files[0]&&hear(e.target.files[0]);e.target.value=''};
 $('#vfile').onchange=e=>{e.target.files[0]&&pic(e.target.files[0])};
 $('#cam').onclick=async()=>{try{cam=await navigator.mediaDevices.getUserMedia({video:{facingMode:'environment'}})}catch{err($('#vout'),Error('沒辦法使用相機。請允許瀏覽器使用相機，或改選照片。'));return}$('#pic').hidden=$('#live').hidden=$('#snap').hidden=false;$('#img').hidden=$('#vid').hidden=true;$('#live').srcObject=cam};
 $('#snap').onclick=()=>{const v=$('#live'),c=E('canvas',{width:v.videoWidth,height:v.videoHeight});c.getContext('2d').drawImage(v,0,0);cam.getTracks().forEach(t=>t.stop());c.toBlob(b=>pic(new File([b],'cam.jpg',{type:'image/jpeg'})),'image/jpeg',.92)};
 $('#golook').onclick=async()=>{const o=$('#vout');busy(o);try{show(o,await form('/api/look',{species:sp,picks:JSON.stringify(picks),animal:name(),file:vf}))}catch(e){err(o,e)}};
 $('#sayform').onsubmit=async e=>{e.preventDefault();const m=$('#saymsg');if(sp==='auto'){m.textContent='請先在上面選貓、狗或雞。';return}m.textContent='尋找中⋯沒有現成對應時會請本機 AI 判斷，約需半分鐘。';try{const r=await post('/api/intent',{species:sp,text:$('#say').value});m.textContent=r.id?`最接近的訊號已標出來(${r.how}判斷)。`:r.text;signals(r.id)}catch(x){m.textContent=x.message}}})();
