"use strict";
const rim=document.querySelector("#rim"),pen=rim.getContext("2d");
let w=0,h=0,scale=1,interior,mirrorMap;
const font="Segoe UI, Arial, sans-serif";
function gradient(ctx,a,b,c,d,...colors){
 const g=ctx.createLinearGradient(a,b,c,d);
 colors.forEach((col,i)=>g.addColorStop(i/(colors.length-1),col));return g
}
function path(c,p,color,stroke,width=1){
 const b=new Path2D(p);if(color){c.fillStyle=color;c.fill(b)}
 if(stroke){c.lineWidth=width;c.strokeStyle=stroke;c.stroke(b)}
}
function rounded(c,x,y,width,height,r,fill,out,stroke=1){
 c.beginPath();c.roundRect(x,y,width,height,r);
 if(fill){c.fillStyle=fill;c.fill()}
 if(out){c.strokeStyle=out;c.lineWidth=stroke;c.stroke()}
}
function txt(c,s,x,y,px,color,align="left",weight=500,ff=font){
 c.font=weight+" "+px+"px "+ff;c.fillStyle=color;c.textAlign=align;c.fillText(s,x,y)
}
function arc(c,x,y,r,a,b,col,thick=1){
 c.beginPath();c.arc(x,y,r,a,b);c.strokeStyle=col;c.lineWidth=thick;c.stroke()
}
function shine(c,x,y,r,col){
 const g=c.createRadialGradient(x,y,0,x,y,r);g.addColorStop(0,col);g.addColorStop(1,"#00000000");
 c.fillStyle=g;c.fillRect(x-r,y-r,2*r,2*r)
}
function grainLayer(c,amount){
 const ctx=surface(144,144),data=ctx.createImageData(144,144);
 for(let j=0;j<data.data.length;j+=4){
  data.data[j]=data.data[j+1]=data.data[j+2]=Math.random()>.5?252:6;data.data[j+3]=Math.random()*amount
 }
 ctx.putImageData(data,0,0);c.save();c.globalCompositeOperation="source-atop";
 c.fillStyle=c.createPattern(ctx.canvas,"repeat");c.fillRect(0,0,1600,900);c.restore()
}
function interiorArt(){
 const c=surface(1920,1080);c.scale(1.2,1.2);
 const grad=(a,b,d,e,...args)=>gradient(c,a,b,d,e,...args);
 // Windscreen edge, headliner, pillars and rubber seals.
 path(c,"M0 0H1600V197Q1247 94 805 92Q400 94 0 182Z",grad(0,0,0,152,"#000c","#07111b33","#0000"));
 path(c,"M0 0H1600V41Q1124 -1 790 2Q235 5 0 69Z","#0b0e12","#10151a",4);
 path(c,"M0 0H153L0 505Z",grad(0,133,125,160,"#030508","#10161d","#3a444c","#191f26"),"#0d1014",11);
 path(c,"M1445 0L1600 449V0Z",grad(1452,119,1570,65,"#4d5960","#1d2832","#080b10"),"#0d1218",14);
 path(c,"M1460 20L1594 399",null,"#67717a66",3);
 path(c,"M140 30L0 474",null,"#67717a66",3);
 // Interior mirror with a dim secondary road view.
 c.save();c.translate(284,111);c.rotate(.026);
 path(c,"M-90 -150L-61 -41H30L65 -144Z","#080a0e");
 rounded(c,-219,-63,438,128,29,"#080c10","#151a1f",5);
 rounded(c,-207,-54,414,105,19,grad(0,-50,0,47,"#111e2a","#35454d","#151c24"),"#03070a",2);
 c.save();c.clip();
 path(c,"M-114 60L-16 -3H4L177 61Z","#293138");
 path(c,"M-89 62L-15 -3M121 62L-9 -3",null,"#94a3ab67",2);
 for(let j=-13;j<=13;j++){
  let x=13*j;path(c,"M"+x+" 2l2 -18 2 18Z","#152127");
  shine(c,x,-13,6,"#ffdc9a9f")
 }
 for(let x of [-85,-69,34,42]){
    shine(c,x,10,18,"#ffdf92c7");shine(c,x,10,6,"#fff5d6");
    c.fillStyle="#f7d59a55";c.fillRect(x,15,1.5,25)
 }
 path(c,"M-184 -60L60 -60 -129 64 -214 52Z","#c6deff0a");c.restore();
 rounded(c,-5,56,10,2,1,"#71c4b2");c.restore();
 // Dashboard overhang, centre fascia and passenger-side defroster vents.
 path(c,"M0 625Q626 595 1130 616Q1460 618 1600 633L1600 900H0Z",grad(0,608,0,852,"#343e47","#171f28","#0b0e14","#040608"),"#10151a",3);
 path(c,"M0 674C355 668 450 686 587 659Q851 598 1185 661L1600 698V905H0Z",grad(0,666,0,889,"#28313b","#141b23","#090d12","#171c20"));
 path(c,"M0 657Q280 671 549 663M1216 665L1611 701",null,"#54616d60",2);
 for(let x of [132,1230]){
  path(c,"M"+x+" 636l70 -11 217 6 -42 13Z","#101820");
  for(let j=0;j<5;j++){
   path(c,"M"+(x+19+j*10)+" "+(636-j*2)+"l206 6",null,"#4958658a",.85)
  }
 }
 // Aluminium trim and satin vent louvres.
 path(c,"M0 779L476 802L553 843L0 813Z M1210 814L1600 764V799L1231 842Z",grad(0,765,0,836,"#141b25","#3e4650","#79818a","#20252b","#070b0f"));
 for(let x of [10,1296]){
   c.save();c.translate(x,819);c.rotate(x>100?-.094:.07);
   rounded(c,0,0,300,94,21,"#04070a","#272e36",4);
   for(let j=0;j<7;j++)rounded(c,8,8+12*j,284,7,2,grad(0,8+j*12,0,15+j*12,"#444d56","#191e25","#080b0f"));
   rounded(c,129,35,54,17,4,"#20272e","#77818c",2);c.restore()
 }
 path(c,"M363 904C404 709 535 654 646 641Q872 613 1097 642Q1246 658 1362 902Z",grad(0,624,0,827,"#323c45","#161d26","#05080c"),"#0a0e12",3);
 path(c,"M455 901Q516 714 674 690Q876 667 1092 693Q1233 716 1282 901Z",grad(0,668,0,900,"#030507","#121922","#090d15"),"#0b1016",9);
 c.setLineDash([5,6]);path(c,"M398 900 Q456 680 666 654Q857 632 1087 654Q1254 670 1338 900",null,"#b4bfcd42",1.3);
 c.setLineDash([]);
 // Centre display is part of the desktop simulator, separate from the glasses.
 rounded(c,57,697,397,252,22,grad(100,694,350,890,"#20262c","#030509","#0b0f14"),"#45505a",2.5);
 rounded(c,68,709,374,228,15,grad(90,710,430,870,"#182633","#09121a","#0a141d"),"#05090d",4);
 txt(c,"ROADVISION",91,746,17,"#e2eff5","left",700);

 rounded(c,91,759,330,1,.5,"#47647675");
 grainLayer(c,15);return c.canvas
}
function dash(c,row,live){
 c.save();
 const a=visibleAlert(row,live);
 const limited=live&&row.state==="VISION_DEGRADED";
 const active=!!a||(!manual&&live&&row.strokes.length>0);
 const side=a?["←  LEFT","AHEAD","RIGHT  →"][a.side+1]:"";
 const muted=hazardSound.state==="Muted";
 txt(c,a?(a.source==="SIL_PREVIEW"?"SIM   /   ":a.radar_only?"RADAR   /   ":"")+side:limited?"RADAR ONLY":"SIL   /   40 Hz",420,745,14,a?"#ffbf76":"#82b4c9","right",650);
 const range=a?a.range:row.gap;
 const arrival=a?.kind==="pothole"||a?.kind==="breaker";
 const info=!live?"Signal lost · HUD off":row.crashed?"Contact · Drive stopped":row.paused?(started?"Drive paused":"Ready to drive"):
   a?.radar_only?"Radar obstacle":a?hazardNames[a.kind]:limited?"Vision limited":active?"Forward collision warning":row.gap==null?"No in-lane target":
   row.gap<5?"Inside radar minimum":"Radar tracking";
 const hue=active||limited?"#ffad5a":"#c0dced";
 txt(c,info,91,793,22,hue,"left",600);
 txt(c,"RANGE",92,824,12,"#7a9fb3","left",650);txt(c,arrival?"TIME TO ROAD FEATURE":"TIME TO COLLISION",240,824,12,"#7a9fb3","left",650);
 txt(c,live&&range!=null&&!row.crashed?range.toFixed(1)+" m":"—",91,854,24,"#dceef6");
 txt(c,a&&a.seconds!=null?a.seconds.toFixed(2)+" s":live&&row.ttc?(row.ttc/1000).toFixed(2)+" s":live&&!row.paused&&!row.crashed&&row.gap!=null&&row.closing>.1?(row.gap/row.closing).toFixed(2)+" s":"—",239,854,24,hue);
 txt(c,manual?"M  "+hazardSound.state+"     P  Pause     H  Controls":"R  Rain       F  Fog       V  Wipers       H  Help",91,885,14,muted?"#ffbc68":"#90aec1");
 // Three-dimensional binnacle, two illuminated analog dials and a digital speed repeater.
 for(let side of [-1,1]){
  let x=866+side*171,y=868,r=99;
  const max=side<0?8:200,step=side<0?1:20;
  const angle=n=>P*(.84+1.31*n/max);
  shine(c,x,y,r+25,"#173340");
  arc(c,x,y,r+8,.0,T,"#35404b",3);arc(c,x,y,r+4,.0,T,"#080b0f",5);
  arc(c,x,y,r,.84*P,2.15*P,"#7595a1",2);
  arc(c,x,y,r-4,.84*P,angle(side<0?1.2+row.speed/56:row.speed),"#77d7f4",4);
  if(side<0)arc(c,x,y,r,.84*P+1.31*P*.8,2.15*P,"#ff653f",4);
  for(let i=0;i<=max*5/step;i++){
   const a=angle(i*step/5);const cos=Math.cos(a),sin=Math.sin(a);
   let b=i%5===0;
   c.beginPath();c.moveTo(x+cos*(r-3),y+sin*(r-3));c.lineTo(x+cos*(r-(b?16:9)),y+sin*(r-(b?16:9)));
   c.strokeStyle=b?"#e1f2f9":"#8aa4b4";c.lineWidth=b?2:1;c.stroke();
   if(b)txt(c,i*step/5,x+cos*69,y+sin*69+5,14,"#c5dce8","center",500)
  }
  const needle=angle(side<0?1.2+row.speed/56:row.speed);
  c.save();c.translate(x,y);c.rotate(needle);
  c.shadowColor="#fa5c36";c.shadowBlur=6;path(c,"M-18 -3L91 0 -18 3Z","#ff6339");c.restore();
  arc(c,x,y,8,0,T,"#1d2832",10)
 }
 txt(c,"D",865,770,17,"#79cee6","center",600);
 txt(c,Math.round(row.speed),865,836,66,"#f1faff","center",500);
 txt(c,"km/h",866,860,15,"#aac0ca","center");
 const mode=limited?(row.optical?.includes("glare")?"GLARE  /  RADAR":"FOG  /  RADAR"):
    night&&row.state==="NOMINAL_FUSION"?"FUSION  /  5 GHz":live&&!row.paused&&!row.crashed?"LIVE     •     5 GHz":"SIL  /  WAIT";
 txt(c,mode,866,888,13,limited?"#ffb969":"#8abae2","center",650);
 // Rim and stitching.
 const grad=c.createRadialGradient(866,1057,308,866,1057,378);
 ["#090c0f","#20252a","#0d1116","#171e24","#303940","#090d11"].forEach((v,i)=>grad.addColorStop(i/5,v));
 arc(c,866,1057,343,3.26,6.16,"#05080c",75);arc(c,866,1057,343,3.26,6.16,grad,68);
 c.setLineDash([5,6]);arc(c,866,1057,315,3.26,6.16,"#74818b88",2.7);c.setLineDash([]);
 arc(c,866,1057,372,3.72,5.45,"#98a5ad44",2);
 if(manual){
   const center=1.5*P+(row.steer||0)*.152;
   arc(c,866,1057,343,center-.016,center+.016,"#becdd3",64);
   driverPanel(c,row,live)
 }
 c.restore()
}
function resizeCabin(){
 scale=Math.min(devicePixelRatio,2048/innerWidth);w=rim.width=Math.floor(innerWidth*scale);h=rim.height=Math.floor(innerHeight*scale);
 interior=interiorArt()
}
function wiper(c,x,angle){
 c.save();c.translate(x*w,.853*h);c.rotate(angle);
 const width=h/900;
 c.scale(width,width);
 path(c,"M0 0L-2 -216L-9 -341L-5 -408",null,"#0a0e10",8);
 path(c,"M1 0L0 -216L-6 -341L-3 -408",null,"#41505b",1.65);
 rounded(c,-4,-619,8,519,3,"#0a0e11","#25292d",1.7);
 rounded(c,-7,-386,14,54,4,"#12191e","#3d4246",1.2);
 c.restore()
}

// All controls are simulation inputs. Only the local Python host advances motion.
const manual=!new URLSearchParams(location.search).has("demo");
let night=manual&&new URLSearchParams(location.search).has("night");
let course=night?3:1, beams=true;
let rain=night?.97:manual?.34:.94, fog=night?1.18:.67, wipe=true, help=false, row=null, received=-1, phase=P;
let frames=0,fps=0,stamp=0;
let daylight=[.34,.67],darkness=[.97,1.18];
function setLighting(enabled){
 if(enabled!==night){
   if(enabled){daylight=[rain,fog];[rain,fog]=darkness}
   else{darkness=[rain,fog];[rain,fog]=daylight}
   night=enabled
 }
 document.title="RoadVision AI Pro • Monsoon Drive • "+(night?"Night driving":"Indian road hazards");
 send()
}
const keys=new Set();
let paused=true, lane=0, session="", seq=0, feed, started=false;
const down=(...codes)=>codes.some(code=>keys.has(code));
function visibleAlert(r,live){
 return manual&&live&&!paused&&!help&&!r.paused&&!r.crashed?r.alert||null:null
}
function release(){
 hazardSound.silence();keys.clear();paused=true
}
function send(){
 if(!manual||!session)return;
 const current=session;
 const input={seq:++seq,throttle:down("KeyW","ArrowUp"),
   brake:down("KeyS","ArrowDown","Space"),lane,paused,heavy:rain>.8,night,beams:night&&beams,dense:fog>.9};
 fetch("/controls/"+current,{method:"POST",headers:{"Content-Type":"application/json"},
     body:JSON.stringify(input),cache:"no-store"}).then(res=>{
       if(!res.ok&&session===current)release()
     }).catch(()=>{if(session===current)release()})
}
function connect(){
 if(feed)feed.close();
 release();lane=0;started=false;session="";seq=0;row=null;received=-1;
 statusBox.hidden=false;statusBox.textContent="RoadVision · Connecting to the local glasses firmware…";
 feed=new EventSource(manual?"/manual?"+course:"/drive");
 feed.addEventListener("session",e=>{
   if(e.target!==feed)return;
   session=e.data;send()
 });
 feed.onmessage=e=>{
   if(e.target!==feed)return;
   row=JSON.parse(e.data);received=performance.now();statusBox.hidden=true;
   if(row.crashed){release();help=false}
 };
 feed.onerror=()=>{
   if(feed.readyState===EventSource.CLOSED)return;
   release();session="";received=-1;
   statusBox.hidden=false;statusBox.textContent="Local telemetry interrupted · HUD inhibited"
 }
}
function pauseForFocus(){
 if(!manual)return;
 release();send()
}
function keyChange(ev){
 const code=ev.code, pressed=ev.type==="keydown";
 if(ev.ctrlKey||ev.metaKey||ev.altKey)return;
 if(manual&&["KeyW","ArrowUp","KeyS","ArrowDown","Space","KeyA","ArrowLeft","KeyD","ArrowRight"].includes(code)){
   ev.preventDefault();
   if(ev.repeat||row?.crashed)return;
   if(pressed){
     keys.add(code);
     if(code==="KeyA"||code==="ArrowLeft")lane=0;
     if(code==="KeyD"||code==="ArrowRight")lane=1;
     if(code==="KeyW"||code==="ArrowUp"||started){
       hazardSound.unlock();help=false;started=true;paused=false
     }
   }else keys.delete(code);
   send();return
 }
 if(!pressed||ev.repeat)return;
 if(manual&&/^(Digit|Numpad)[0-5]$/.test(code)){
   ev.preventDefault();course=Number(code.slice(-1));help=false;connect();return
 }
 switch(code){
 case "KeyN":if(manual)setLighting(!night);break;
 case "KeyG":if(manual&&night){beams=!beams;send()}break;
 case "KeyM":if(manual)hazardSound.toggle();break;
 case "Enter": if(manual){help=false;connect()}break;
 case "KeyP":
   if(manual&&started&&!row?.crashed){
     help=false;if(paused)paused=false;else release();send()
   }
   break;
 case "KeyR":rain=rain>.8?.34:rain>.2?.1:.94;send();break;
 case "KeyV":wipe=!wipe;break;
 case "KeyF":fog=fog>.9?.24:fog>.5?1.18:.67;send();break;
 case "KeyH":
    help=!help;
    if(manual&&help){release();send()}
    break
 }
}
window.addEventListener("keydown",keyChange);
window.addEventListener("keyup",keyChange);
window.addEventListener("blur",pauseForFocus);
document.addEventListener("visibilitychange",()=>{if(document.hidden)pauseForFocus()});
window.addEventListener("pagehide",()=>{release();feed.close()});
window.addEventListener("pageshow",e=>{if(e.persisted)connect()});
setInterval(()=>{if(!paused)send()},100);
setLighting(night);connect();

function driverPanel(c,r,online){
 // Auxiliary desktop instrumentation, outside the optical overlay.
 c.save();c.translate(1290,704);
 rounded(c,0,0,268,172,18,"#0a1016","#495563",2);
 rounded(c,7,7,254,158,13,gradient(c,0,0,255,130,"#1d2934","#0a131c"));
 const driverX=r.x/3.6;
 const accent=r.brake?"#ff865b":"#84d5ec";
 const changing=Math.abs(r.lane-driverX)>.02;
 const tag=r.crashed?"STOPPED":!online?"NO SIGNAL":r.paused?(started?"PAUSED":"READY"):
    r.brake?"BRAKING":r.throttle?(r.speed>=83.99?"LIMIT  84":"THROTTLE"):r.speed>0?"COASTING":"STOPPED";
 txt(c,tag,25,42,16,accent,"left",700);
 const power=r.paused||!online?0:r.brake||r.throttle?1:0;
 for(let j=0;j<12;j++)rounded(c,25+j*10,56,7,11,1,j/12<power?accent:"#2c414d");
 txt(c,changing?(r.lane?"Lane 2  →":"←  Lane 1"):"Lane "+(r.lane+1),25,100,19,"#daf1fb","left",600);
 const otherPresent=r.blind[driverX>.5?0:1];
 const weather=rain>.8?"Heavy rain":rain>.2?"Light rain":"Drizzle";
 txt(c,otherPresent?"Vehicle beside you":night?weather:"WET  /  84 km/h max",25,126,13,otherPresent?"#ffad64":"#86a3b5","left",600);
 if(night)txt(c,(fog>.9?"Dense fog":fog>.5?"Fog":"Haze")+"  ·  "+(beams?"High":"Dipped"),25,147,13,"#89b7d5","left",600);
 c.translate(163,18);
 rounded(c,0,0,83,132,6,"#09121b");c.save();c.clip();
 for(const x of [4,79]){
   c.fillStyle="#63808b";c.fillRect(x,0,1.4,132)
 }
 c.fillStyle="#566c78";
 for(let y=-15+(r.s*2.4)%17;y<132;y+=17)c.fillRect(41,y,1.5,9);
 for(const [k,kind,g] of r.vehicles){
   const length=kind<0?18:11;
   const yy=86-g*2.4-length;
   rounded(c,23+37*k-8,yy,16,length,3,r.blind[k]&&g<4?"#faac5b":"#95aab5");
 }
 // No display of unrecovered optical labels or hidden terrain on the night map.
 const shown=visibleAlert(r,online);
 for(const obj of r.hazards||[]){
   if(night&&(!shown||Math.abs(obj.gap-shown.range)>.01))continue;
   const xx=23+37*obj.x/3.6,yy=86-obj.gap*2.4;
   if(obj.kind==="breaker")rounded(c,5,yy-3,74,4,2,"#eca563");
   else rounded(c,xx-4,yy-7,8,8,3,"#ffb35a","#fce3ae")
 }
 c.restore();
 const x=23+37*driverX;
 rounded(c,x-9,86,18,15,4,"#71d5ed","#bcf7ff",1);
 rounded(c,x-7,98,14,2,1,r.brake?"#ff613e":"#2f5d78");
 c.restore()
}
function instruction(c,r){
 const crashed=r.crashed;
 const title=help?"Keyboard controls":crashed?"Contact · Stopped":started?"Drive paused":courseNames[course]+" ahead";
 const color=crashed?"#ffad70":"#83d6ef";
 const lines=help?[
    ["W / ↑","Accelerate"],["S / ↓ / Space","Brake"],["A / D   ← / →","Change lane"],
    ["P","Pause or resume"],["Enter","Reset drive"],["N / G","Night, high beams"],["R / F / V","Rain, fog, wipers"],["M","Mute or unmute"],["0","Traffic only"]
 ]:crashed?[["Enter","Reset and try again"]]:started?[["P or W","Resume driving"],["Enter","Reset drive"]]:
    [["W / ↑","Hold to accelerate"],["S / ↓ / Space","Brake"],["A / D   ← / →","Change lane"]];
 const base=104+lines.length*38, tall=base+146;
 c.save();c.translate(72,help?104:203);
 rounded(c,0,0,381,tall,16,"#08131df0","#456274",1.5);
 txt(c,"ROADVISION    /    "+(manual?(night?"NIGHT DRIVE":"MANUAL DRIVE")+"     /     "+(course?"0"+course:"TRAFFIC"):"DEMO"),23,29,13,color,"left",700);
 txt(c,title,22,65,27,"#f4f8fb","left",650);
 lines.forEach(([key,act],i)=>{
    let y=84+i*38;
    rounded(c,22,y,133,29,6,"#1d3241","#385569",1);
    txt(c,key,88,y+20,15,"#dceef6","center",650);
    txt(c,act,173,y+21,17,"#bdd0dc")
 });
 rounded(c,22,base-3,336,1,0,"#355064");
 txt(c,"START WITH A HAZARD",23,base+21,13,color,"left",650);
 txt(c,"1   Pothole      2   Pedestrian      3   Cattle",23,base+48,16,"#e7f2f8","left",550);
 txt(c,"4   Bike            5   Speed breaker",23,base+74,16,"#e7f2f8","left",550);
 rounded(c,22,base+89,336,1,0,"#355064");
 txt(c,night?"N   Day       G   High beams       F   Fog":"N   Night drive     •     Glare, rain and fog",23,base+119,16,color,"left",600);
 c.restore()
}

function update(now){
 if(!row){requestAnimationFrame(update);return}
 const live=received>=0 && performance.now()-received<150;
 const alert=visibleAlert(row,live);
 hazardSound.update(alert,now);
 const preview=alert?.source==="SIL_PREVIEW";
 const glyphs=preview?alert.preview:row.strokes;
 const brightness=preview?Math.min(15,5+row.lux/10):row.nits;
 const time=row.t;
 phase=wipe?(time*(night&&rain>.8?4.67:3.45)+P)%T:P;
 drawRoad(row,rain,row.fog_bank??fog,wipe,phase);
 const c=pen;c.clearRect(0,0,w,h);
 const angle=-.55+1.02*Math.cos(phase);
 wiper(c,.71,angle);wiper(c,.33,angle);
 c.save();c.scale(w/1600,h/900);
 c.drawImage(interior,0,0,1600,900);
 if(night){
   // Dim the trim and interior mirror. Dashboard readings remain independently lit.
   path(c,"M0 632Q800 597 1600 633V900H0Z","#00061172");
   rounded(c,76,58,415,105,19,"#00061880");
   shine(c,204,130,18,"#ffbc6450");shine(c,216,130,18,"#ffbc6450");
   txt(c,"ROADVISION",91,746,17,"#b1d2e4","left",700)
 }
 dash(c,row,live);c.restore();
 // C strokes projected into eye angles, after all wet-glass effects.
 if(live&&!row.paused&&!row.crashed&&(!manual||!paused)&&brightness>0){
   const px=a=>Math.tan(a*P/180)*h*focal*.5;
   c.save();c.globalCompositeOperation="lighter";
   c.shadowColor="#24ff4b";c.shadowBlur=h*.014;c.lineCap="round";c.lineJoin="round";
   for(const [x,y,u,v] of glyphs){
     c.beginPath();c.moveTo(w*.5+px(x),h*.5-px(y));c.lineTo(w*.5+px(u),h*.5-px(v));
     c.strokeStyle="rgba(0,255,44,"+Math.min(1,brightness/12)+")";c.lineWidth=Math.max(2,h*.004);c.stroke()
   }
   c.restore()
 }
 if(help||(manual&&live&&(row.crashed||row.paused||paused))){
    c.save();c.scale(w/1600,h/900);instruction(c,row);c.restore()
 }
 frames++;if(now-stamp>=1000){fps=Math.round(frames*1000/(now-stamp));frames=0;stamp=now}
 window.roadStatus={tick:Math.round(row.t*40),range:row.gap,ttc:row.ttc,nits:live&&(!manual||!paused)?row.nits:0,
  night:!!row.lights,beams,glare:row.lights?Math.max(...row.lights.slice(2)):0,
  optical:row.optical,state:row.state,lux:row.lux,bank:row.fog_bank,
  course:row.course,hazards:row.hazards,alert,audio:hazardSound.state,tones:hazardSound.count,
  radio:row.radio,live,strokes:live&&(!manual||!paused)?row.strokes:[],fps,fog,rain,wipe,manual,
  speed:row.speed,travel:row.s,x:row.x,lane:row.lane,crashed:row.crashed,paused:row.paused,
  brake:row.brake,throttle:row.throttle,closing:row.closing};
 requestAnimationFrame(update)
}
window.addEventListener("resize",resizeCabin);resizeCabin();requestAnimationFrame(update);
