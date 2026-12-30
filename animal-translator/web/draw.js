// 給動物看的圖。貓狗用藍與黃(牠們分得清的顏色);動作慢、不閃爍。control=true 時同一張圖靜止不動。
const Draw={
 blink(c,t,still){const p=still?0:t%7,k=p<1.6?p/1.6:p<3?1:p<4.8?1-(p-3)/1.8:0,s=k*k*(3-2*k);
  c.fillStyle='#2c5fa8';for(const d of[-1,1]){c.beginPath();c.moveTo(d*36,-92);c.quadraticCurveTo(d*92,-180,d*112,-160);c.quadraticCurveTo(d*132,-90,d*118,-22);c.fill()}
  c.beginPath();c.ellipse(0,0,130,112,0,0,7);c.fill();c.fillStyle='#8fb4e3';for(const d of[-1,1]){c.beginPath();c.moveTo(d*62,-98);c.quadraticCurveTo(d*94,-146,d*102,-138);c.quadraticCurveTo(d*112,-100,d*106,-66);c.fill()}
  c.fillStyle='#dce8f6';c.beginPath();c.ellipse(0,52,58,42,0,0,7);c.fill();
  for(const d of[-1,1]){c.save();c.translate(d*52,-12);c.beginPath();c.ellipse(0,0,32,Math.max(2,25*(1-s)),0,0,7);c.fillStyle=s>.93?'#2c5fa8':'#ffd23f';c.fill();c.clip();if(s<=.93){;c.fillStyle='#14263a';c.beginPath();c.ellipse(0,0,11,21,0,0,7);c.fill()}c.restore();c.strokeStyle='#14263a';c.lineWidth=5;c.lineCap='round';c.beginPath();c.moveTo(d*52-33,-12+2*s);c.quadraticCurveTo(d*52,-12-50*(1-s)+16*s,d*52+33,-12+2*s);c.stroke()}
  c.fillStyle='#14263a';c.beginPath();c.moveTo(-11,30);c.lineTo(11,30);c.lineTo(0,42);c.fill();c.lineWidth=4;c.beginPath();c.moveTo(0,42);c.quadraticCurveTo(-4,58,-22,56);c.moveTo(0,42);c.quadraticCurveTo(4,58,22,56);c.stroke();
  c.lineWidth=2.5;for(const d of[-1,1])for(const y of[-8,4,16]){c.beginPath();c.moveTo(d*46,50+y/2);c.lineTo(d*128,44+y*1.6);c.stroke()}},
 bow(c,t,still){const p=still?0:t%5,k=p<.7?p/.7:p<3?1:p<3.8?1-(p-3)/.8:0,s=k*k*(3-2*k),wag=still?0:Math.sin(t*2*Math.PI*1.6)*.35*s;
  const fx=92,fy=-42+72*s,bx=-88,by=-44-6*s;c.lineCap=c.lineJoin='round';
  const leg=(x,y,kx,ky,ex,w,col)=>{c.strokeStyle=col;c.lineWidth=w;c.beginPath();c.moveTo(x,y);c.lineTo(kx,ky);c.lineTo(ex,96);c.lineTo(ex+14,97);c.stroke()};
  leg(bx+16,by+24,bx+2,42,bx+20,20,'#1b4279');leg(fx-10,fy+16,fx-16+16*s,30+50*s,fx-6+62*s,19,'#1b4279');
  c.strokeStyle='#2c5fa8';c.lineWidth=20;c.save();c.translate(bx-18,by-12);c.rotate(wag-.5-.25*s);c.beginPath();c.moveTo(0,0);c.quadraticCurveTo(-34,-30,-30,-74);c.stroke();c.restore();
  c.fillStyle='#2c5fa8';c.save();c.translate((fx+bx)/2,(fy+by)/2);c.rotate(Math.atan2(fy-by,fx-bx));c.beginPath();c.moveTo(-126,0);c.bezierCurveTo(-128,-52,-60,-40,0,-38);c.bezierCurveTo(60,-42,122,-48,126,2);c.bezierCurveTo(122,52,50,50,0,34);c.bezierCurveTo(-60,30,-122,50,-126,0);c.fill();c.restore();
  leg(bx-4,by+20,bx-20,44,bx-4,23,'#2c5fa8');leg(fx+4,fy+16,fx+2+14*s,32+50*s,fx+14+62*s,22,'#2c5fa8');
  const hx=fx+58,hy=fy-56+12*s;c.lineWidth=52;c.strokeStyle='#2c5fa8';c.beginPath();c.moveTo(fx+4,fy-8);c.lineTo(hx-6,hy+8);c.stroke();
  c.beginPath();c.ellipse(hx,hy,39,34,0,0,7);c.fill();c.beginPath();c.ellipse(hx+38,hy+12,33,18,.12,0,7);c.fill();c.fillStyle='#14263a';c.beginPath();c.ellipse(hx+67,hy+7,8,7,0,0,7);c.fill();
  c.strokeStyle='#14263a';c.lineWidth=4;c.beginPath();c.moveTo(hx+62,hy+20);c.quadraticCurveTo(hx+40,hy+30,hx+20,hy+18);c.stroke();c.fillStyle='#ffd23f';c.beginPath();c.arc(hx+13,hy-7,7,0,7);c.fill();c.fillStyle='#14263a';c.beginPath();c.arc(hx+14,hy-7,4,0,7);c.fill();
  c.fillStyle='#1b4279';c.beginPath();c.moveTo(hx-22,hy-26);c.quadraticCurveTo(hx-50,hy-14,hx-38,hy+26);c.quadraticCurveTo(hx-22,hy+34,hx-14,hy+4);c.quadraticCurveTo(hx-8,hy-22,hx-22,hy-26);c.fill()},
 peck(c,t,still){const p=still?0:t%2.4,k=still?0:p<1.5?Math.max(0,Math.sin(p/1.5*Math.PI*3))**.8:0;
  c.fillStyle='#d9b45a';for(let i=0;i<11;i++){c.beginPath();c.ellipse(74+(i*37%92),94+(i*13%10),5,3.4,i,0,7);c.fill()}
  c.strokeStyle='#d08a1e';c.lineWidth=8;c.lineCap='round';for(const x of[-22,12]){c.beginPath();c.moveTo(x,46);c.lineTo(x+4,96);c.moveTo(x-10,99);c.lineTo(x+4,96);c.lineTo(x+22,99);c.stroke()}
  c.save();c.translate(0,20);c.rotate(k*.45);c.translate(0,-20);c.fillStyle='#8c4a22';c.beginPath();c.moveTo(-60,6);c.bezierCurveTo(-120,-30,-140,-96,-104,-112);c.bezierCurveTo(-92,-70,-66,-46,-30,-40);c.bezierCurveTo(20,-50,72,-44,78,2);c.bezierCurveTo(78,52,30,68,-8,64);c.bezierCurveTo(-46,60,-66,34,-60,6);c.fill();
  c.fillStyle='#6d3616';c.beginPath();c.ellipse(-8,8,46,27,.25,0,7);c.fill();c.translate(52,-18);c.rotate(k*1.5);c.fillStyle='#a65a2a';c.beginPath();c.moveTo(-24,22);c.quadraticCurveTo(-6,-40,6,-78);c.lineTo(48,-66);c.quadraticCurveTo(44,-10,30,20);c.quadraticCurveTo(0,52,-24,22);c.fill();c.beginPath();c.arc(27,-80,25,0,7);c.fill();
  c.fillStyle='#d5281e';for(const[x,y,r]of[[12,-106,10],[27,-111,12],[42,-104,9]]){c.beginPath();c.arc(x,y,r,0,7);c.fill()}c.beginPath();c.ellipse(42,-55,7,13,0,0,7);c.fill();c.fillStyle='#e8a92b';c.beginPath();c.moveTo(48,-90);c.lineTo(76,-77);c.lineTo(49,-70);c.fill();
  c.fillStyle='#fff';c.beginPath();c.arc(35,-85,6,0,7);c.fill();c.fillStyle='#111';c.beginPath();c.arc(36,-85,3.6,0,7);c.fill();c.restore()}
};
function runStage(kind,control,sec){return new Promise(done=>{const st=document.getElementById('stage'),cv=document.getElementById('cv'),b=document.getElementById('stop');st.hidden=false;let on=true,t0=performance.now();const end=()=>{if(!on)return;on=false;st.hidden=true;clearTimeout(q);done()};b.onclick=end;const q=setTimeout(end,sec*1000);
 const f=n=>{if(!on)return;const r=devicePixelRatio||1,w=st.clientWidth,h=st.clientHeight;if(cv.width!==w*r||cv.height!==h*r){cv.width=w*r;cv.height=h*r}const c=cv.getContext('2d');c.setTransform(1,0,0,1,0,0);c.fillStyle=kind==='peck'?'#dfe5d2':'#dfe9f2';c.fillRect(0,0,cv.width,cv.height);const s=Math.min(w/400,h/340)*r;c.setTransform(s,0,0,s,cv.width/2,cv.height/2+30*s);Draw[kind](c,(n-t0)/1000,control);requestAnimationFrame(f)};requestAnimationFrame(f)})}
