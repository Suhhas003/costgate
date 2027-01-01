// A pulsing core (this change) streams requests through a ring (the gate).
export function startScene(cv, G) {
  const cx = cv.getContext("2d");
  if (!cx) return { paint() {}, stop() {} };
  const reduce = matchMedia("(prefers-reduced-motion:reduce)").matches;
let W=0,H=0,dpr=1,yaw=-.5,pit=.2,ty=-.5,tp=.2,mix=0,seen=true;
function size(){dpr=Math.min(2,devicePixelRatio||1);W=cv.clientWidth;H=cv.clientHeight;cv.width=W*dpr;cv.height=H*dpr;if(reduce)frame(0)}
const core=Array.from({length:420},(_,i)=>{const y=1-2*(i+.5)/420,r=Math.sqrt(1-y*y),a=i*2.39996;return[Math.cos(a)*r,y,Math.sin(a)*r]});
const newP=x=>({x:x??-1.9,a:Math.random()*6.283,r:.15+Math.random()*.75,v:.011+Math.random()*.014,back:0,life:1,c:Math.random()});
const parts=Array.from({length:300},()=>newP(-1.9+Math.random()*2.6));
function pr(x,y,z){const wide=W>620,cyw=Math.cos(yaw),syw=Math.sin(yaw),X=x*cyw+z*syw,Z=-x*syw+z*cyw,cp=Math.cos(pit),sp=Math.sin(pit),Y=y*cp-Z*sp,Q=y*sp+Z*cp,f=6/(6+Q),S=(wide?Math.min(H*.245,W*.085):Math.min(W*.125,H*.24))*f;return[(wide?W*.69:W*.47)+X*S,H*(wide?.5:.52)-Y*S,f]}
const lerp=(a,b,t)=>a+(b-a)*t,rgb=(a,b,t)=>a.map((v,i)=>Math.round(lerp(v,b[i],t))).join(',');
const RED=[251,113,133],LIME=[195,243,107],VIO=[167,139,250],CY=[94,234,212];
function ring(x,r,col,w,al,ph=0,dash){cx.beginPath();for(let i=0;i<=72;i++){const a=i/72*6.2832+ph,q=pr(x,Math.cos(a)*r,Math.sin(a)*r);i?cx.lineTo(q[0],q[1]):cx.moveTo(q[0],q[1])}cx.setLineDash(dash||[]);cx.strokeStyle=`rgba(${col},${al})`;cx.lineWidth=w;cx.stroke();cx.setLineDash([])}
function label(t,x,y,z){const q=pr(x,y,z);cx.font='600 13px Manrope,Segoe UI,sans-serif';cx.textAlign='center';cx.fillStyle='#c9c9df';cx.fillText(t,q[0],q[1])}
function frame(t){
 const T=t/1000,stop=G.stop?1:0;mix=reduce?stop:lerp(mix,stop,.07);yaw=lerp(yaw,ty,.05);pit=lerp(pit,tp,.05);
 cx.setTransform(dpr,0,0,dpr,0,0);cx.clearRect(0,0,W,H);
 cx.lineWidth=1;for(let i=-5;i<=5;i++){let a=pr(i*.9,-1.65,-2.6),b=pr(i*.9,-1.65,2.6);cx.strokeStyle='rgba(167,139,250,.11)';cx.beginPath();cx.moveTo(a[0],a[1]);cx.lineTo(b[0],b[1]);a=pr(-4.5,-1.65,i*.52);b=pr(4.5,-1.65,i*.52);cx.moveTo(a[0],a[1]);cx.lineTo(b[0],b[1]);cx.stroke()}
 cx.globalCompositeOperation='lighter';
 const OPEN=G.stopIsGood?RED:LIME,SEAL=G.stopIsGood?LIME:RED,gc=rgb(OPEN,SEAL,mix),R=.72+Math.min(.5,Math.max(-.25,G.pct/100*1.1))+Math.sin(T*2)*.018,c0=pr(-2.3,0,0),sc=pr(-2.3,1,0);
 const gl=cx.createRadialGradient(c0[0],c0[1],0,c0[0],c0[1],Math.abs(c0[1]-sc[1])*R*1.9);gl.addColorStop(0,'rgba(139,124,240,.55)');gl.addColorStop(.45,'rgba(109,92,231,.2)');gl.addColorStop(1,'rgba(109,92,231,0)');cx.fillStyle=gl;cx.fillRect(0,0,W,H);
 const ca=Math.cos(T*.35),sa=Math.sin(T*.35);core.forEach((p,i)=>{const x=p[0]*ca+p[2]*sa,z=-p[0]*sa+p[2]*ca,q=pr(-2.3+x*R,p[1]*R,z*R),n=(1-z)/2;cx.fillStyle=`rgba(${i%5?'190,172,255':'94,234,212'},${.15+n*.8})`;const d=(.7+n*1.5)*q[2];cx.fillRect(q[0]-d/2,q[1]-d/2,d,d)});
 parts.forEach((p,i)=>{
  if(!reduce){p.x+=p.back?-p.v*.55:p.v*(1+.5*(1-mix));p.a+=.006;
   if(!p.back&&stop&&p.x>.78&&p.x<1.0){p.back=1}
   if(p.back)p.life-=.018;if(p.life<=0||p.x>3.9)Object.assign(p,newP())}
  const wob=p.r*(p.x<1?lerp(.55,1,Math.max(0,(p.x+1.9)/2.9)):1),q=pr(p.x,Math.cos(p.a)*wob,Math.sin(p.a)*wob),past=p.x>1,fade=Math.min(1,(p.x+2)/.5)*Math.min(1,(3.9-p.x)/.9)*p.life;
  const col=p.back?SEAL:past?OPEN:p.c>.5?VIO:CY,tail=pr(p.x-(p.back?-.07:.16),Math.cos(p.a)*wob,Math.sin(p.a)*wob);
  cx.strokeStyle=`rgba(${col},${.75*Math.max(0,fade)})`;cx.lineWidth=1.7*q[2];cx.beginPath();cx.moveTo(tail[0],tail[1]);cx.lineTo(q[0],q[1]);cx.stroke()});
 [[1.32,9,.1],[1.32,2.6,.95],[1.2,1,.5]].forEach(r=>ring(1,r[0],gc,r[1],r[2]));ring(.86,1.42,gc,1.5,.5,T*.3,[16,12]);ring(1.14,1.42,gc,1.5,.35,-T*.3,[16,12]);
 if(mix>.02){cx.beginPath();for(let i=0;i<=60;i++){const a=i/60*6.2832,q=pr(1,Math.cos(a)*1.2,Math.sin(a)*1.2);i?cx.lineTo(q[0],q[1]):cx.moveTo(q[0],q[1])}cx.fillStyle=`rgba(${SEAL},${.15*mix})`;cx.fill();
  for(let i=1;i<5;i++)ring(1,1.2*(((i/4)+T*.12)%1),SEAL.join(','),1,.38*mix)
  for(let i=0;i<12;i++){const a=i/12*6.2832,u=pr(1,0,0),v=pr(1,Math.cos(a)*1.2,Math.sin(a)*1.2);cx.strokeStyle=`rgba(${SEAL},${.2*mix})`;cx.lineWidth=1;cx.beginPath();cx.moveTo(u[0],u[1]);cx.lineTo(v[0],v[1]);cx.stroke()}}
 cx.globalCompositeOperation='source-over';
 label(G.labels[0],-2.3,-1.5,0);label(G.labels[stop?2:1],1,-1.85,0);if(W>620)label(G.labels[3],3.3,-1.5,0);
 if(!reduce&&seen&&!document.hidden)loop=requestAnimationFrame(frame);else loop=0;
}

  let loop = 0;
  const kick = () => { if (!loop && !reduce) loop = requestAnimationFrame(frame); };
  const view = new IntersectionObserver((e) => { seen = e[0].isIntersecting; if (seen) kick(); });
  const box = new ResizeObserver(() => size());
  const host = cv.parentElement;
  const move = (e) => {
    const r = host.getBoundingClientRect();
    ty = -0.5 + ((e.clientX - r.left) / r.width - 0.5) * 0.5;
    tp = 0.2 + ((e.clientY - r.top) / r.height - 0.5) * 0.25;
  };
  const leave = () => { ty = -0.5; tp = 0.2; };
  view.observe(cv);
  box.observe(cv);
  document.addEventListener("visibilitychange", kick);
  host.addEventListener("pointermove", move);
  host.addEventListener("pointerleave", leave);
  size();
  kick();
  return {
    paint() { if (reduce) frame(0); },
    stop() {
      cancelAnimationFrame(loop);
      view.disconnect();
      box.disconnect();
      document.removeEventListener("visibilitychange", kick);
      host.removeEventListener("pointermove", move);
      host.removeEventListener("pointerleave", leave);
    },
  };
}
