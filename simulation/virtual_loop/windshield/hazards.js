"use strict";
// All incident geometry is in metres. Cache one gait cycle per actor on the GPU.
const roadObjects=(()=>{
 const cache=new Map(), ochre=[.99,.55,.048], boot=[.09,.065,.06],
 skin=[.55,.32,.19],indigo=[.095,.157,.224],ivory=[.89,.836,.708];
 function oval(x,y,z,a,b,c,color,mat=0,n=10){
   const levels=7;
   function pt(i,j){
     const u=T*i/n,v=P*(j/levels-.5);
     return [x+a*Math.cos(v)*Math.cos(u),y+b*Math.sin(v),z+c*Math.cos(v)*Math.sin(u)]
   }
   for(let i=0;i<n;i++)for(let j=0;j<levels;j++){
     face(pt(i,j),pt(i+1,j),pt(i+1,j+1),pt(i,j+1),color,mat)
   }
 }
 function limb(a,b,ra,rb,color,n=8){
   const [x,y,z]=a.map((p,i)=>b[i]-p);
   const len=Math.hypot(x,y,z)||1, h=Math.hypot(x,y);
   const u=h>0?[y/h,-x/h,0]:[1,0,0];
   const v=[-z*u[1]/len,z*u[0]/len,(x*u[1]-y*u[0])/len];
   const at=(p,r,t)=>p.map((val,i)=>val+r*(u[i]*Math.cos(t)+v[i]*Math.sin(t)));
   for(let i=0;i<n;i++){
     const j=T*i/n,k=j+T/n;
     face(at(a,ra,j),at(a,ra,k),at(b,rb,k),at(b,rb,j),color)
   }
 }
 function walker(t,walking){
   const bob=walking?.023*Math.cos(2*t):0;
   const y=.89+bob;
   // Rain jacket, trousers, shoulder bag, face, hair and hood.
   oval(0,y,.0,.148,.15,.179,indigo);
   limb([0,y-.02,0],[.035,y+.5,0],.177,.197,ochre,12);
   oval(.026,y+.445,0,.167,.158,.223,ochre);
   oval(-.159,y+.247,0,.117,.252,.151,[.17,.17,.21]);
   box(-.235,y+.18,0,.078,.18,.231,indigo);
   limb([.04,y+.51,0],[.075,y+.66,0],.073,.071,skin);
   oval(.084,y+.692,0,.116,.151,.107,skin);
   oval(.048,y+.755,0,.127,.111,.115,black);
   oval(.194,y+.688,0,.028,.028,.025,skin);
   oval(-.031,y+.522,0,.14,.077,.16,[.81,.35,.043]);
   for(let s of [-1,1]){
     const angle=walking?s*Math.sin(t):0;
     const rise=walking?Math.max(0,s*Math.cos(t)):0;
     const foot=[angle*.288,.087+.144*rise,s*.095],hip=[0,y,s*.09];
     // Solve the bent knee from the hip and moving ankle.
     const l=Math.hypot(hip[0]-foot[0],y-foot[1]);
     const bend=Math.sqrt(Math.max(0,.436**2-l*l/4));
     const knee=[foot[0]/2+bend*(y-foot[1])/l,(y+foot[1])/2+bend*foot[0]/l,s*.095];
     limb(hip,knee,.093,.066,indigo);
     oval(...knee,.068,.069,.068,indigo);
     limb(knee,foot,.067,.046,indigo);
     oval(foot[0]+.046,foot[1]-.029,foot[2],.127,.06,.06,boot);
     let shoulder=[.035,y+.443,.174*s],elbow=[-.039-angle*.13,y+.177,.225*s];
     let hand=[.061-angle*.269,y-.057+Math.abs(angle)*.079,.204*s];
     limb(shoulder,elbow,.081,.062,ochre);
     oval(...elbow,.064,.064,.064,ochre);
     limb(elbow,hand,.064,.048,ochre);
     oval(...hand,.048,.068,.04,skin);
     limb([-.14,y+.437,.135*s],[.12,y+.38,.172*s],.028,.023,black);
     oval(.166,y+.719,.065*s,.015,.012,.012,black,0,6)
   }
 }
 function zebu(t,walking){
   const y=1.037+(walking?.019*Math.sin(2*t):0);
   const shade=[.72,.59,.43], muzzle=[.25,.203,.179];
   oval(.064,y,0,.734,.408,.306,ivory,0,16);
   oval(-.32,y+.314,0,.263,.235,.223,ivory);
   oval(.48,y+.03,0,.297,.364,.29,ivory);
   limb([-.32,y+.08,0],[-.83,y+.178,0],.29,.157,ivory,12);
   oval(-.565,y-.06,0,.166,.304,.13,shade);
   const dy=walking?.048*Math.cos(t):0;
   oval(-.835,y+.156+dy,0,.203,.234,.158,ivory);
   limb([-.879,y+.12+dy,0],[-1.074,y-.088+dy,0],.142,.091,ivory,12);
   oval(-1.079,y-.098+dy,0,.11,.075,.123,muzzle);
   limb([-.65,y+.15,0],[-.69,y+.16,0],.229,.218,[.75,.13,.044],12);
   oval(-.678,y-.093,0,.052,.071,.05,[.98,.58,.09]);
   for(let s of [-1,1]){
     const base=[-.803,y+.324+dy,.087*s],mid=[-.74,y+.43+dy,.166*s];
     limb(base,mid,.051,.035,muzzle);
     limb(mid,[-.686,y+.591+dy,.16*s],.036,.002,boot);
     limb([-.796,y+.211+dy,.112*s],[-.686,y+.146+dy,.319*s],.061,.018,shade);
     oval(-.93,y+.19+dy,s*.132,.021,.025,.017,black);
     oval(-1.155,y-.086+dy,s*.07,.019,.013,.018,black);
     for(let f of [-1,1]){
       const theta=t+(s<0?P:0)+(f>0?1.42:0);
       const step=walking?.19*Math.sin(theta):0;
       const lift=walking?.102*Math.max(0,-Math.cos(theta)):0;
       const ax=.036+f*.471;
       const knee=[ax+step*.45+f*.07,.443+.5*lift,.193*s],end=[ax+step,.093+lift,.189*s];
       limb([ax,y-.02,.175*s],knee,.126,.055,ivory);
       oval(...knee,.06,.07,.058,shade);
       limb(knee,end,.056,.039,ivory);
       oval(end[0]-.023,end[1]-.02,end[2],.089,.072,.054,boot)
     }
   }
   const tail=[.82,.5,.18*Math.sin(t)];
   limb([.71,y+.156,0],tail,.026,.018,shade);
   limb(tail,[.824,.29,tail[2]*1.3],.043,.023,boot)
 }
 function motorcycle(t){
   const jacket=[.084,.35,.405],tank=[.73,.111,.041];
   for(let z of [-.69,.69]){
    wheel(0,z,.318,.121);
    for(let k=0;k<6;k++){
     const a=k*P/3+t;
     for(const x of [-.067,.067])
      limb([x,.318,z],[x,.318+.188*Math.sin(a),z+.188*Math.cos(a)],.012,.012,chrome,5)
    }
    oval(0,.56,z,.093,.083,.274,black);
    for(const x of [-.08,.08])limb([x,.324,z],[x,z>0?1.06:.72,z*.66],.027,.023,chrome)
   }
   oval(0,.53,0,.174,.23,.22,[.247,.271,.279]);
   oval(0,.808,.238,.209,.144,.282,tank,5);
   oval(0,.768,-.338,.201,.094,.441,black);
   box(0,.719,-.752,.348,.067,.24,tank,5);
   box(0,.58,-.957,.26,.131,.03,ivory);
   sheet(0,.578,-.979,.25,.119,white,17);
   lamp(0,.712,-.908,.228,.081,red,1.36);
   limb([-.385,1.047,.413],[.385,1.047,.413],.022,.022,chrome);
   limb([.184,.316,-.04],[.18,.454,-.962],.054,.078,chrome);
   oval(.18,.451,-.962,.061,.061,.025,black);
   limb([0,.882,-.114],[0,1.371,.082],.192,.237,jacket,12);
   oval(0,1.359,.077,.239,.127,.174,jacket);
   oval(0,1.603,.117,.161,.183,.188,black,5,16);
   oval(0,1.599,.163,.17,.106,.17,black,2);
   oval(0,1.707,.117,.147,.088,.171,ivory);
   box(0,1.223,-.155,.366,.353,.144,[.13,.143,.172]);
   sheet(0,1.229,-.234,.337,.052,lightbulb,1);
   for(let s of [-1,1]){
     limb([s*.119,.893,-.12],[s*.231,.695,.167],.112,.087,indigo);
     limb([s*.231,.695,.167],[s*.224,.401,-.141],.089,.058,indigo);
     oval(s*.227,.397,-.088,.076,.061,.146,boot);
     limb([s*.207,1.35,.079],[s*.297,1.088,.138],.095,.073,jacket);
     limb([s*.297,1.088,.138],[s*.339,1.063,.407],.071,.042,jacket);
     oval(s*.346,1.058,.398,.053,.051,.06,black);
     limb([s*.322,1.051,.443],[s*.426,1.227,.492],.012,.012,chrome);
     oval(s*.428,1.222,.485,.091,.054,.027,black);
     lamp(.21*s,.69,-.826,.069,.051,amber,.219)
   }
 }
 function pothole(){
   // Irregular broken road lip, recessed core, exposed aggregate and radial cracks.
   const rng=randoms(285),n=29,ring=[];
   for(let i=0;i<n;i++){
     const u=i*T/n,r=.72+.29*rng()+.038*Math.cos(u*7);
     ring.push([.65*r*Math.cos(u),.015+rng()*.025,.83*r*Math.sin(u)])
   }
   const at=([x,y,z],r,h)=>[x*r,h,z*r];
   const core=[0,-.076,0];
   for(let j=0;j<n;j++){
     const a=ring[j],b=ring[(j+1)%n],rock=.25+.18*rng();
     const u=at(a,.71,-.052),v=at(b,.71,-.052);
     face(a,b,v,u,[.112,.086,.07]);
     face(u,v,core,core,[.053,.039,.034]);
     face(at(a,1.14,.004),at(b,1.14,.004),b,a,[rock,rock*.92,rock*.86]);
     if(j%3===0){
       const p=at(a,1.07,.011),q=at(a,1.39,.009),r=at(a,1.7+rng()*.5,.005);
       q[2]-=.108;
       limb(p,q,.019,.013,boot,4);limb(q,r,.013,.001,boot,4)
     }
     const [x,,z]=at(a,1.16+.3*rng(),0);
     oval(x,.018,z,.028+.046*rng(),.011+.024*rng(),.041,[rock,.86*rock,.71*rock],0,5)
   }
 }
 function breaker(){
   // No paint or sign. A worn asphalt crown catches the low light.
   const rng=randoms(720);
   const edge=(i,j)=>[-4+i*.25,.144*(.5-.5*Math.cos(T*j/18))+.002,2.1*(j/18-.5)];
   for(let i=0;i<31;i++)for(let j=0;j<18;j++){
     const g=.21+.037*rng()+.035*Math.cos(i*.84);
     face(edge(i,j),edge(i+1,j),edge(i+1,j+1),edge(i,j+1),[g,g*.98,g*.96],6)
   }
 }
 return (list,row)=>{
   const shadows=new Float32Array(12);
   for(let i=0;i<3;i++)shadows.set([0,-30,1,1],4*i);
   let k=0;
   for(const a of row.hazards||[]){
     if(a.gap<-6||a.gap>104)continue;
     const bike=a.kind==="bike",person=a.kind==="pedestrian",cow=a.kind==="cattle";
     const steps=bike?8:24,walk=Math.abs(a.vx)>.01;
     const frame=Math.round(a.phase*steps/T)%steps,key=a.kind+"-"+frame+"-"+walk;
     if(!cache.has(key)){
       const theta=T*frame/steps;
       if(person)walker(theta,walk);
       else if(cow)zebu(theta,walk);
       else if(bike)motorcycle(theta);
       else if(a.kind==="pothole")pothole();
       else if(a.kind==="breaker")breaker();
       else continue;
       cache.set(key,mesh())
     }
     const z=a.gap+1.45+(bike?1.025:person?.24:cow?.395:0);
     list.push([cache.get(key),a.x,z,1,bike?Math.atan2(a.vx,Math.max(.5,a.speed)):0]);
     if(k<3&&(person||cow||bike)){
       shadows.set([a.x,z,bike?2.6:cow?.9:2.35,bike?.98:2.1],4*k++)
     }
   }
   return shadows
 }
})();

const hazardNames={vehicle:"Forward collision",pedestrian:"Pedestrian crossing",cattle:"Cattle crossing",
  bike:"Motorcycle cut-in",pothole:"Pothole",breaker:"Unmarked speed breaker"};
const courseNames=["Traffic","Pothole","Pedestrian","Cattle","Motorcycle","Speed breaker"];

// Two-channel earcons. No recordings or external assets. Unlock on a driving key.
const hazardSound=(()=>{
 let ctx,pan,bus,muted=false,token="",last=-Infinity,urgent=false,tones=0;
 const notes={pedestrian:[932,1175],cattle:[494,659],bike:[740,988,740],
   vehicle:[880,880],pothole:[523,392],breaker:[440,554,440]};
 function unlock(){
   if(muted||!window.AudioContext)return;
   if(!ctx){
     ctx=new AudioContext();
     pan=ctx.createStereoPanner();bus=ctx.createGain();
     bus.gain.value=0;
     pan.connect(bus).connect(ctx.destination)
   }
   if(ctx.state==="suspended")ctx.resume().catch(()=>{})
 }
 const voices=new Set();
 function silence(){
   if(ctx&&voices.size){
     bus.gain.cancelScheduledValues(ctx.currentTime);
     bus.gain.setTargetAtTime(0,ctx.currentTime,.002);
     for(const o of voices)o.stop(ctx.currentTime+.012);
     voices.clear()
   }
   token="";urgent=false
 }
 function update(a,now){
   if(!a||muted||ctx?.state!=="running"){silence();return}
   const immediate=a.seconds!=null&&a.seconds<1.4;
   if(token===a.uid){
     pan.pan.setTargetAtTime(a.side*.91,ctx.currentTime,.025);
     if(!immediate||urgent||now-last<850)return
   }else{
     silence();
     if(now-last<340)return
   }
   token=a.uid;urgent=immediate;last=now;tones++;
   const start=ctx.currentTime+.015;
   pan.pan.setValueAtTime(.91*a.side,start);
   bus.gain.setValueAtTime(.85,start);
   notes[a.kind].forEach((hz,i)=>{
     const osc=ctx.createOscillator(),env=ctx.createGain(),t=start+i*(urgent?.098:.129);
     osc.type="sine";osc.frequency.value=hz*(urgent?1.15:1);
     env.gain.setValueAtTime(.0001,t);env.gain.linearRampToValueAtTime(.105,t+.01);
     env.gain.exponentialRampToValueAtTime(.0001,t+.108);
     osc.connect(env).connect(pan);
     voices.add(osc);osc.onended=()=>{osc.disconnect();env.disconnect();voices.delete(osc)};
     osc.start(t);osc.stop(t+.11)
   })
 }
 return {unlock,silence,update,toggle(){muted=!muted;if(muted)silence();else unlock()},
   get state(){return muted?"Muted":!window.AudioContext?"Unavailable":ctx?.state==="running"?"Stereo":"Audio ready"},
   get count(){return tones}}
})();
