"use strict";
// Road coordinates are in metres, with +Z pointing forward. No remote assets.
const statusBox=document.querySelector("#status");
window.addEventListener("error",e=>{statusBox.hidden=false;statusBox.textContent=String(e.message)});
const screen3=document.querySelector("#view");
const gl=screen3.getContext("webgl2",{alpha:false,antialias:false,powerPreference:"high-performance"});
if(!gl)throw Error("This view needs WebGL 2. Check hardware acceleration.");
const P=Math.PI,T=2*P,clamp=(v,l,h)=>Math.min(h,Math.max(l,v));
function randoms(seed){return ()=>((seed=Math.imul(seed,1664525)+1013904223>>>0)/4294967296)}
const rand=randoms(877);
const shader=(type,source)=>{
 const obj=gl.createShader(type);gl.shaderSource(obj,"#version 300 es\nprecision highp float;\n"+source);
 gl.compileShader(obj);if(!gl.getShaderParameter(obj,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(obj));return obj
};
function program(v,f){
 const p=gl.createProgram();gl.attachShader(p,shader(gl.VERTEX_SHADER,v));gl.attachShader(p,shader(gl.FRAGMENT_SHADER,f));
 gl.linkProgram(p);if(!gl.getProgramParameter(p,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(p));
 const loc={};return {use(){gl.useProgram(p)},loc(k){return loc[k]??(loc[k]=gl.getUniformLocation(p,k))}}
}
function texture(tile=true){
 const tx=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,tx);
 for(const k of [gl.TEXTURE_WRAP_S,gl.TEXTURE_WRAP_T])gl.texParameteri(gl.TEXTURE_2D,k,tile?gl.REPEAT:gl.CLAMP_TO_EDGE);
 for(const k of [gl.TEXTURE_MIN_FILTER,gl.TEXTURE_MAG_FILTER])gl.texParameteri(gl.TEXTURE_2D,k,gl.LINEAR);
 return tx
}
const noise=texture(),pixels=new Uint8Array(512*512*4);
for(let i=0;i<pixels.length;i++)pixels[i]=rand()*256;
gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,512,512,0,gl.RGBA,gl.UNSIGNED_BYTE,pixels);
gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
function surface(w,h){
 const c=document.createElement("canvas");c.width=w;c.height=h;return c.getContext("2d")
}
function atlas(){
 const c=surface(2048,2048);
 // 4 by 4 tiles with alpha penumbra on foliage, signs and reflective markings.
 for(let i=0;i<16;i++){
 c.save();c.translate((i%4)*512,Math.floor(i/4)*512);c.beginPath();c.rect(1,1,510,510);c.clip();
 function rect(x,y,w,h,color){c.fillStyle=color;c.fillRect(x,y,w,h)}
 function text(s,x,y,size,col,ff="Arial"){c.fillStyle=col;c.textAlign="center";c.font="bold "+size+"px "+ff;c.fillText(s,x,y,465)}
 if(i<4){
   // Roadside canopies. Random branching and correlated clusters of leaves.
   const greens=["#1c342c","#293e32","#324e3c","#425941","#4e6242","#5a6b4c"];
   function limb(x,y,a,len,depth){
    const xx=x+Math.cos(a)*len,yy=y+Math.sin(a)*len;
    c.strokeStyle="#26322e";c.lineWidth=.8+depth*depth*.54;c.beginPath();c.moveTo(x,y);c.lineTo(xx,yy);c.stroke();
    if(depth>0){for(let j=-1;j<=1;j++)limb(xx,yy,a+j*(.34+rand()*.55)+(rand()-.5)*.32,len*(.53+rand()*.18),depth-1)}
    else for(let j=0;j<55;j++){
      const d=rand()**.65*42,b=T*rand(),u=xx+Math.cos(b)*d,v=yy+Math.sin(b)*d*.68;
      c.fillStyle=greens[Math.floor(rand()*3+(Math.sin(b)<0?2:0))];
      c.beginPath();c.ellipse(u,v,2+rand()*9,1+rand()*6,b,0,T);c.fill()
    }
   }
   limb(253,518,-1.57+(rand()-.5)*.12,150+i*4,4);
 }else if(i===4){
   rect(0,0,512,512,"#192c31");rect(9,8,494,495,"#bc5225");
   for(let y=16;y<494;y+=95){
    rect(12,y,485,4,"#652614");rect(12,y+5,485,3,"#da7845");
   }
   for(const x of [12,243,480]){rect(x,6,16,490,"#713320");rect(x+2,8,8,484,"#ca6939")}
   for(const x of [39,274]){
    rect(x,38,198,162,"#ead6aa");rect(x+5,43,188,152,"#164d55");
    text(x===39?"HORN":"PLEASE",x+98,142,x===39?58:47,"#ffe49a","Georgia")
   }
   for(const x of [142,363]){
    c.fillStyle="#ecdaae";c.beginPath();c.arc(x,293,58,0,T);c.fill();
    c.fillStyle="#ce4525";c.beginPath();c.arc(x,293,49,0,T);c.fill();
    text(x<200?"OK":"OK",x,316,57,"#fff2c1");
   }
   rect(28,399,454,60,"#203c44");text("KEEP  DISTANCE",255,443,43,"#f5d597");
   for(let j=0;j<15000;j++)rect(rand()*512,rand()*512,rand()*3,rand()*6,"#15150e1a");
 }else if(i===5 || i===6){
    rect(0,0,512,512,"#dbefe5");rect(5,7,502,498,"#106452");
    rect(12,15,488,482,"#cbddd9");rect(15,19,482,474,"#0f5146");
    rect(34,46,111,90,"#d2a335");text("NH 48",90,106,32,"#121d29");
    text(i===5?"पुणे":"मुंबई",253,220,74,"#f4f6eb","Nirmala UI");
    text(i===5?"Pune":"Mumbai",255,316,76,"#f4f6eb");text("↑     ↑",250,458,128,"#dceadd");
 }else if(i===7){
    rect(0,0,512,512,"#f8b629");text("MH 12 KA 6174",256,335,65,"#241e13")
 }else if(i===8){
    rect(0,0,512,512,"#202d37");
    for(let k=0;k<54;k++){rect(k*10,0,1,512,"#5b687250");rect(0,k*10,512,2,"#080e1890")}
    for(let k=0;k<3000;k++)rect(rand()*512,rand()*512,1,rand()*30,"#45565c50");
 }else if(i===9){
    rect(0,0,512,512,"#e4a23d");for(let k=-1;k<5;k++){c.fillStyle="#211e19";c.beginPath();c.moveTo(k*142,0);c.lineTo(k*142+72,0);c.lineTo(k*142-45,512);c.lineTo(k*142-117,512);c.fill()}
 }else if(i===10){
    rect(0,0,512,512,"#242c34");for(let k=0;k<22;k++)rect(0,k*24,512,4,"#080d12");
 }else if(i===11){
    rect(0,0,512,512,"#dec995");text("PUNE",256,317,130,"#272528");
 }else{
    const g=c.createRadialGradient(256,256,0,256,256,254);
    for(let [s,a] of [[0,1],[.1,.65],[.24,.29],[.52,.085],[1,0]])g.addColorStop(s,"rgba(255,255,255,"+a+")");
    rect(0,0,512,512,g)
 }
 c.restore()
 }
 const tex=texture(false);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,c.canvas);
 gl.generateMipmap(gl.TEXTURE_2D);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);return tex
}
const art=atlas();
const shared=`
uniform vec4 motion; // longitudinal position, seconds, precipitation and fog
uniform vec2 driver; // road-relative lateral displacement and view heading
uniform vec4 cam; // aspect, focal length, horizon, eye height
uniform sampler2D grain;
float bend(float z){
 float a=motion.x*.009,b=motion.x*.019;
 return 10.*(sin(a+.009*z)-sin(a)-.009*z*cos(a))+2.3*(sin(b+.019*z)-sin(b)-.019*z*cos(b));
}
uniform float nightMode;
#define mist mix(vec3(.475,.556,.619),vec3(.054,.091,.144)+vec3(.064,.072,.092)*motion.w,nightMode)
float streetPool(float z){return exp(-.018*pow(abs(mod(z+motion.x+15.,30.)-15.),2.));}
float dipped(float x,float z){
 float u=abs(x)/(1.28+.29*z);
 return exp(-1.45*u*u)*(1.-smoothstep(16.,47.,z));
}
float visibility(float d){
 return exp(-pow(max(0.,d*(.0065+.013*motion.w+nightMode*(.002+.023*motion.w*motion.w))),1.22));
}
float tex(vec2 p){return texture(grain,p*.001953125).r;}
`;
const full=`out vec2 uv;
void main(){
  uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
  gl_Position=vec4(uv*2.-1.,0.,1.);
}`;
const world=program(shared+`
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 tint;
layout(location=3) in vec2 decal;
layout(location=4) in float kind;
uniform vec4 offset;
uniform float turn;
uniform float flip;
out vec3 N;out vec3 C;out vec3 V;out vec2 st;flat out float mat;
void main(){
 mat2 yaw=mat2(cos(turn),-sin(turn),sin(turn),cos(turn));
 vec3 pt=position;
 pt.xz=yaw*pt.xz;
 pt=pt*vec3(offset.w,1.,offset.w)+offset.xyz;
 pt.x+=bend(pt.z)-.32-driver.x-driver.y*pt.z;
 V=vec3(pt.x,pt.y-cam.w,pt.z);
 N=normal*vec3(offset.w,1.,offset.w);N.xz=yaw*N.xz;C=tint;st=decal;mat=kind;
 gl_Position=vec4(pt.x*cam.y/cam.x,(pt.y*flip-cam.w)*cam.y+cam.z*pt.z,pt.z*1.001-.20,pt.z);
}`,shared+`
in vec3 N;in vec3 C;in vec3 V;in vec2 st;flat in float mat;
uniform sampler2D art;out vec4 col;
void main(){
 float d=length(V),vis=visibility(d);
 vec3 c=C;vec3 n=normalize(N),v=normalize(V);
 vec3 sky=vec3(.72,.81,.92);
 float nDot=clamp(dot(n,normalize(vec3(-.52,.74,.2))),0.,1.);
 float gloss=pow(1.-abs(dot(n,v)),3.);
 if(mat>=10.){
    float idx=mat-10.;
    vec4 tile=texture(art,(vec2(mod(idx,4.),floor(idx/4.))+.006+st*.988)*.25);
    if(tile.a<.37)discard;
    c=tile.rgb*C;
 }
 if(mat==1.){ // lamps and reflective tape
    c=C*1.25;
 }else if(mat==2.){ // window glass
    float shine=smoothstep(.3,.8,st.y+.22*st.x);
    c=mix(vec3(.043,.073,.097),vec3(.26,.345,.40),shine*.66+gloss*.5);
 }else if(mat==3.){ // additive light scatter
    float r=length(st-.5)*2.;
    float strength=exp(-r*5.)*.95+exp(-r*r*19.)*.26;
    if(nightMode>.5){
      strength*=V.y>4.?1.28:.94;
      vis=exp(-.021*d);
      if(V.y>4.)c*=vec3(1.,.6,.32);
    }
    col=vec4(c*strength*vis,1.);return;
 }else if(mat==4.){
    float r=length(st-.5)*2.;
    float n1=tex(st*17.+vec2(motion.y*3.,-motion.y*5.));
    col=vec4(c*max(0.,1.-r*r)*vis*n1*motion.z,1.);return;
 }else if(mat==6.){ // Worn crown, wet aggregate and a low grazing reflection.
    float grit=tex(vec2(V.x,V.z+motion.x)*.69);
    float ridge=pow(max(0.,1.-abs(n.z)*4.4),2.);
    c*=.65+.42*grit+.95*abs(n.z);
    c+=sky*(.05+.18*ridge)*(.48+.65*grit);
 }else if(mat==5.){ // painted bodywork
    c=c*(.45+.38*nDot+.23*n.y)+sky*(gloss*.31+max(0.,n.y)*.16);
    c+=vec3(.22,.24,.25)*pow(max(0.,dot(reflect(v,n),normalize(vec3(-.6,.8,.05)))),12.);
 }else{
    c*=vec3(.84,.92,1.)*(.72+.28*nDot+.1*n.y);
    if(mat>=10.&&mat<=13.)c*=.77;
    if(mat==14.||mat==17.||mat==19.)c*=1.18;
 }
 if(nightMode>.5){
    float pool=streetPool(V.z);
    float height=V.y+cam.w;
    float front=dipped(V.x,V.z)*(1.-smoothstep(1.,2.1+.013*V.z,height));
    if(mat==1.){
       // Retroreflectors and lit windows stay visible a little beyond bodywork.
       if(height>6.)c*=vec3(1.,.77,.48);
       vis=max(vis,exp(-.025*d));
    }else{
       vec3 ambient=vec3(.086,.124,.174);
       vec3 tungsten=vec3(.63,.363,.143)*pool*(.55+.45*n.y);
       c*=ambient+tungsten+vec3(.93,1.,1.12)*front*(.9-.2*n.z);
       if(mat==5.)c+=gloss*vec3(.108,.145,.19)*(.45+pool);
       if(mat==15.||mat==16.)c+=C*.06;
    }
 }
 col=vec4(mix(mist,c,vis),1.);
}`);
const landscape=program(full,shared+`
uniform sampler2D mirror;
uniform vec4 contact[3];
uniform vec4 lamps; // gap, passing car, opposite vehicle 1 and 2
in vec2 uv;out vec4 col;
float line(float x,float target,float width,float blur){
 return 1.-smoothstep(width,width+blur,abs(x-target));
}
vec3 reflection(vec3 tint,float x,float z,float xx,float zz,float grit,float a){
 float u=abs(x-xx)/(1.+abs(zz-z)*.055);
 return tint*exp(-u*u*4.)*exp(-abs(zz-z)*.095)*step(z,zz+.2)*grit*a;
}
void main(){
 vec2 a=2.*uv-1.;
 vec3 ray=vec3(a.x*cam.x,a.y-cam.z,cam.y);
 float ny=ray.y;
 if(ny>=0.){
    vec2 q=ray.xy*4.+vec2(motion.x*.001,0.);
    float cloud=tex(q)*.6+tex(q*2.3)*.25+tex(q*5.)*.15;
    vec3 c=mix(mist,vec3(.18,.251,.35)+cloud*.17,smoothstep(0.,1.12,ny));
    float ridge=.08+.21*tex(vec2(q.x*1.2,20.))+.07*tex(vec2(q.x*6.,13.));
    c-=vec3(.078,.073,.071)*(1.-smoothstep(ridge-.04,ridge+.01,ny))*smoothstep(.0,.11,ny);
    if(nightMode>.5){
      c=mix(mist,vec3(.009,.015,.037)+cloud*.024,smoothstep(0.,.53,ny));
      c+=vec3(.064,.029,.013)*cloud*exp(-ny*3.);
    }
    col=vec4(c,1);return;
 }
 float z=cam.w*cam.y/-ny;
 if(z>205.){col=vec4(mist,1);return;}
 float x=ray.x*z/cam.y+.32+driver.x+driver.y*z-bend(z);
 float s=motion.x+z;
 vec2 p=vec2(x,s);
 float coarse=tex(p*vec2(2.,.7));
 float sand=tex(p*vec2(139.,110.));
 float ripple=tex(p*vec2(7.,27.));
 float micro=tex(p*vec2(25.,62.));
 float rough=(ripple-.5)*.6+(micro-.5)*.3+(sand-.5)*.45;
 float film=smoothstep(.1,.87,coarse*.6+tex(p*vec2(.9,.28))*.4);
 float groove=smoothstep(.09,.40,abs(abs(mod(x+1.8,3.6)-1.8)-.82));
 float road=smoothstep(-3.5,-3.35,x)*(1.-smoothstep(14.3,14.6,x));
 vec3 base=mix(vec3(.105,.147,.115),vec3(.091,.11,.137)+coarse*.034+rough*.072,road);
 float blur=min(.14,.008+.0012*z);
 float dashed=smoothstep(.03,.13,mod(s,9.))*(1.-smoothstep(3.28,3.38,mod(s,9.)));
 float marking=max(max(line(x,-1.95,.065,blur),line(x,5.25,.062,blur)),line(x,1.80,.071,blur)*dashed);
 marking+=line(x,9.65,.075,blur)*dashed+line(x,6.32,.06,blur)+line(x,13.4,.06,blur);
 base=mix(base,vec3(.74,.78,.78),min(1.,marking)*(.64+.36*sand));
 base+=vec3(.57,.42,.15)*line(x,5.43,.05,blur);
 float nail=step(.95,cos(s*.698))*max(line(x,1.8,.044,blur),line(x,-1.95,.041,blur));
 base+=nail*vec3(.67,.6,.41);
 // Projective reflection from a second camera under the road. Sample a roughness cone.
 vec2 texel=vec2(rough*.009,(rough+.27*(coarse-.5))*.077)*min(1.,12./z);
 vec3 refl=texture(mirror,uv+texel).rgb*.48+texture(mirror,uv-.68*texel).rgb*.31+texture(mirror,uv+texel*1.62).rgb*.21;
 float fresnel=.13+.43*pow(1.-clamp(-ny*.5,0.,1.),4.);
 float wet=road*clamp(fresnel*(.45+.75*film+.25*groove+.3*rough),.05,.82);
 if(nightMode>.5){
   base*=vec3(.145,.18,.24)+vec3(.53,.31,.18)*streetPool(z);
   wet*=.81;
 }
 vec3 color=mix(base,refl,wet*(1.-marking*.56));
 float glare=smoothstep(.18,.93,sand*.32+ripple*.43+micro*.25)*(.8+film);
 float shade=1.-.73*exp(-max(0.,abs(x)-.67)*2.-max(0.,abs(z-lamps.x-2.)-2.4)*1.2);
 for(int i=0;i<3;i++){
   vec2 q=(vec2(x,z)-contact[i].xy)*contact[i].zw;
   shade*=1.-.67*exp(-dot(q,q));
 }
 color*=shade;
 for(float side=-1.;side<1.1;side+=2.){
   color+=reflection(vec3(1.,.055,.008),x,z,.94*side,lamps.x,glare,1.8);
   color+=reflection(vec3(.94,.044,.017),x,z,3.6+.7*side,lamps.y,glare,1.35);
   color+=reflection(vec3(1.,.84,.64),x,z,8.05+.7*side,lamps.z,glare,1.65);
   color+=reflection(vec3(.93,.92,1.),x,z,11.7+.7*side,lamps.w,glare,1.45);
 }
 float head=exp(-pow(abs(x-.2-driver.x-driver.y*z)*1.8/(1.4+.32*z),2.))*smoothstep(1.,5.,z)*(1.-smoothstep(15.,43.,z));
 color+=head*(.07+marking*.22)*vec3(.95,1.,1.08);
 color+=vec3(.74,.41,.14)*glare*.18*max(0.,1.-abs(x-5.8)*.25);
 if(nightMode>.5){
    float across=x+bend(z)-driver.x-driver.y*z;
    float cone=dipped(across,z);
    float pavement=.6+.35*film+.4*rough;
    color+=vec3(.64,.81,1.)*cone*(marking*.39+.046+nail*.46)*pavement;
    float path=abs(3.01-x+.68*rough);
    float pool=streetPool(z);
    color+=vec3(1.,.45,.093)*exp(-path*(1.6+rough))*(.12+.67*glare)*(.26+.74*pool);
    color+=vec3(.21,.34,.58)*glare*.22*exp(-abs(x-5.12))*(1.-marking);
 }
 col=vec4(mix(mist,color,visibility(z)),1.);
}`);

// Polygon builders for road furniture, rolling stock, and light scatter.
let opaque=[],light=[];
const white=[1,1,1], black=[.05,.061,.078], chrome=[.62,.65,.65],red=[1,.048,.013],amber=[1,.55,.16],lightbulb=[1,.91,.73],rubber=[.054,.06,.065];
function face(a,b,c,d,rgba,mat=0){
 let h=b[0]-a[0],i=b[1]-a[1],j=b[2]-a[2],k=d[0]-a[0],l=d[1]-a[1],m=d[2]-a[2];
 let x=i*m-j*l,y=j*k-h*m,z=h*l-i*k,r=Math.hypot(x,y,z)||1;
 let v=mat===3||mat===4?light:opaque;
 // a,b are the lower edge. Front-facing sheet points towards camera.
 function point(p,u,w){v.push(...p,-x/r,-y/r,-z/r,...rgba,u,w,mat)}
 point(a,0,1);point(b,1,1);point(c,1,0);point(a,0,1);point(c,1,0);point(d,0,0)
}
function sheet(x,y,z,w,h,c,mat=0){
 face([x-w/2,y-h/2,z],[x+w/2,y-h/2,z],[x+w/2,y+h/2,z],[x-w/2,y+h/2,z],c,mat)
}
function box(x,y,z,w,h,d,c,mat=0){
 let a=x-w/2,b=x+w/2,r=y-h/2,s=y+h/2,t=z-d/2,u=z+d/2;
 sheet(x,y,t,w,h,c,mat);sheet(x,y,u,w,h,c,mat);
 face([a,s,t],[b,s,t],[b,s,u],[a,s,u],c,mat);
 for(let f of [a,b])face([f,r,t],[f,r,u],[f,s,u],[f,s,t],c,mat)
}
function mesh(){
 const output=[];
 for(let v of [opaque,light]){
  const vao=gl.createVertexArray();gl.bindVertexArray(vao);
  gl.bindBuffer(gl.ARRAY_BUFFER,gl.createBuffer());gl.bufferData(gl.ARRAY_BUFFER,new Float32Array(v),gl.STATIC_DRAW);
  let offset=0;
  [3,3,3,2,1].forEach((n,k)=>{gl.enableVertexAttribArray(k);gl.vertexAttribPointer(k,n,gl.FLOAT,false,48,offset);offset+=n*4});
  output.push([vao,v.length/12])
 }
 opaque=[];light=[];return output
}
function wheel(x,z,r,w){
 for(let j=0;j<16;j++){
  let a=T*j/16,b=a+T/16;
  function at(x0,t,s=1){return [x0,r+s*r*Math.cos(t),z+s*r*Math.sin(t)]}
  face(at(x-w/2,a),at(x+w/2,a),at(x+w/2,b),at(x-w/2,b),rubber);
  let o=x+Math.sign(x)*w/2;
  face(at(o,a),at(o,b),at(o,b,.58),at(o,a,.58),black);
  face(at(o,a,.58),at(o,b,.58),at(o,b,0),at(o,a,0),j%2?[.19,.2,.21]:chrome)
 }
}
function lamp(x,y,z,w,h,color,size){
 sheet(x,y,z,w,h,color,1);sheet(x,y,z-.025,size,size,color,3);
 sheet(x,y,z-.03,size*1.28,size*.125,color,3)
}
function lorry(){
 const paint=[.72,.265,.074], steel=[.22,.26,.28], gold=[.88,.59,.25];
 box(0,.66,3.8,2.15,.52,6.9,black);
 for(let s of [-1,1]){
  for(let z of [1.03,2.21,6.24])wheel(s*.95,z,.507,.49);
  box(s*.94,.49,.44,.51,.69,.065,rubber);
  sheet(s*.94,.34,.402,.4,.046,chrome);
  for(let k=0;k<4;k++)sheet(s*.94,.40+k*.046,.401,.37,.021,steel)
 }
 box(0,1.82,3.01,2.47,1.72,5.82,paint,5);
 box(0,1.80,6.66,2.37,1.77,1.55,gold,5);
 box(0,2.21,6.66,2.43,.57,1.35,black,2);
 box(0,2.96,2.98,2.40,.89,5.74,[.12,.18,.21]);
 sheet(0,2.99,.085,2.4,.82,white,18);
 sheet(0,1.92,.04,2.39,1.47,white,14);
 for(let x of [-1.18,-.60,0,.60,1.18]){
  let p=[x,2.49,.024],q=[x*.70,3.42,.024];
  face(p,[p[0]+.022,p[1],p[2]],[q[0]+.022,q[1],q[2]],q,[.42,.39,.30])
 }
 for(let x of [-1.22,1.22]){
  box(x,1.96,.032,.072,1.66,.08,steel);
  for(let k=0;k<8;k++)box(x,1.85,.38+k*.74,.11,1.68,.085,gold);
  box(x,1.07,3.04,.14,.15,5.91,chrome);
  box(x,1.82,3.04,.14,.07,5.91,amber,1);
  sheet(x,2.09,-.017,.045,.85,lightbulb,1);
  lamp(x,2.61,-.03,.089,.09,amber,.68)
 }
 for(let x of [-1.09,-.19,.19,1.09]){
   box(x,1.92,-.006,.036,1.45,.061,chrome);
   for(let y of [1.31,1.8,2.47])box(x,y,-.046,.16,.042,.032,steel)
 }
 box(0,.995,.023,2.45,.34,.12,black);
 box(0,.725,0,2.42,.13,.12,steel);
 sheet(0,.723,-.062,2.28,.094,white,19);
 sheet(0,.986,-.043,.55,.17,white,17);
 for(let x of [-1,1]){
  sheet(.91*x,.995,-.053,.60,.198,[.21,.025,.01]);
  lamp(1.07*x,1.,-.068,.17,.135,red,1.64);
  lamp(.83*x,1.,-.068,.18,.135,red,1.38);
  sheet(.5*x,1.147,-.07,.87,.047,red,1);
  sheet(1.24*x,.52,-.67,2.6,1.56,[.38,.44,.47],4)
 }
 return mesh()
}
const truck=lorry();
function car(paint,suv=false){
 const base=suv?1.01:.83,roof=base+.63;
 for(let s of [-1,1])for(const z of [-1.4,1.43])wheel(s*.813,z,.333,.207);
 box(0,.35,0,1.76,.20,4.13,black);
 const levels=[[.28,.8,2.17],[.45,.931,2.295],[base-.17,.935,2.32],[base,.895,2.19],
    [base+.087,.85,suv?1.96:1.71],[roof-.08,.717,1.19],[roof,.648,1.006]];
 function points([y,w,d]){
   return [[-w+.16,y,-d],[w-.16,y,-d],[w,y,-d+.28],[w,y,d-.37],[w-.16,y,d],[-w+.16,y,d],[-w,y,d-.37],[-w,y,-d+.28]]
 }
 let last;
 for(let j=0;j<levels.length;j++){
  const e=points(levels[j]);
  if(j)for(let k=0;k<8;k++){
   let l=(k+1)%8;
   face(last[k],last[l],e[l],e[k],j===1?black:paint,j===5&&k%2===0?2:5)
  }
  last=e
 }
 box(0,roof-.025,0,1.27,.052,2,paint,5);
 box(0,base-.28,-2.267,1.68,.095,.12,black);
 sheet(0,base-.19,-2.34,.44,.113,white,17);
 for(let s of [-1,1]){
  box(.883*s,base+.27,.16,.05,.48,.11,black);
  box(.98*s,base+.124,.97,.24,.125,.18,paint,5);
  box(.913*s,base-.038,0,.031,.026,3.69,chrome);
  for(let k of [-1,1])box(.917*s,base-.13,k*.86,.07,.035,.17,chrome);
  lamp(.635*s,base-.11,-2.321,.34,.079,red,1.46);
  lamp(.754*s,base-.157,-2.32,.094,.103,red,.62);
  lamp(.655*s,base-.16,2.343,.35,.12,lightbulb,3.1);
  sheet(.65*s,base-.16,2.4,1.4,.18,white,3);
  sheet(.95*s,.25,-2.49,2.19,1.2,[.45,.48,.51],4)
 }
 sheet(0,.55,2.35,.8,.207,white,20);
 sheet(0,.4,2.36,.38,.11,white,21);
 return mesh()
}
const cars=[car([.71,.75,.78],true),car([.19,.32,.45]),car([.55,.11,.08]),car([.72,.69,.63])];
// Repeat a 240 metre section of dual carriageway and frontage.
function verge(){
 for(let i=0;i<80;i++){
  const z=i*3;
  box(5.8,.38,z,.51,.76,3.015,i%2?[.48,.49,.46]:[.18,.192,.195]);
  box(5.8,.797,z,.37,.11,3.02,chrome);
  box(-3.64,.46,z,.135,.92,.16,black);
  for(let y of [.51,.71])box(-3.57,y,z,.115,.169,3.018,chrome);
  if(i%2===0){
    box(-3.55,.914,z,.16,.31,.105,black);
    sheet(-3.54,.99,z-.06,.124,.094,amber,1);
    sheet(5.51,.60,z,.084,.16,amber,1)
  }
  for(let side of [-1,1]){
   let x=side<0?-7-rand()*9:17+rand()*14;
   let h=5.5+rand()*9;
   sheet(x,h/2-.22,z,h*(.6+rand()*.38),h,white,10+Math.floor(rand()*4));
   sheet(side<0?-5.4:15,1.24,z,4.7,3.42,[.64,.8,.84],10+Math.floor(rand()*4))
  }
 }
 for(let i=0;i<8;i++){
  let z=30*i;
  box(5.80,5.07,z,.133,9.12,.133,[.21,.24,.27]);
  box(5.8,9.64,z,5.68,.093,.1,[.26,.29,.33]);
  for(let side of [-1,1]){
    let x=5.8+side*2.79;
    box(x,9.56,z,.91,.143,.48,black);
    lamp(x,9.44,z-.09,.83,.09,[1,.72,.36],6.2);
    sheet(x,9.36,z-.14,1.9,.59,[.92,.8,.48],3)
  }
  if(i%2===1){
    let a=-5-rand()*2;
    box(a,3.5,z,.16,7,.16,black);
    box(a,6.89,z,2.14,.1,.13,black);
    for(let k of [-1,0,1])box(a+k*.86,7.03,z,.102,.32,.102,chrome)
  }
 }
 for(let i=0;i<32;i++){
   let z=i*7.5,h=4+rand()*14,x=16+rand()*10;
   box(x,h/2,z,7,h,7,[.21+.13*rand(),.27,.30]);
   for(let j=0;j<4;j++)if(rand()>.3)sheet(x+2*j-3,h-1.7,z-3.52,.95,.71,[.91,.69,.40],1)
 }
 for(let j of [0,1]){
   const z=40+120*j;
   box(-3.9,3.94,z,.25,7.9,.25,chrome);
   box(-.6,7.85,z,6.8,.21,.27,chrome);
   box(-.68,7.36,z,5.86,2.74,.21,[.07,.20,.16]);
   sheet(-.68,7.36,z-.12,5.79,2.67,white,15+j);
   for(let x of [-2.78,1.36])lamp(x,8.8,z-.1,.45,.11,lightbulb,1.53)
 }
 return mesh()
}
const envModel=verge();

// Rain on two focal planes. Wipers clear a moving sector without affecting the world.
const windshield=program(full,shared+`
in vec2 uv;uniform sampler2D scene;uniform vec2 blade;
out vec4 col;
vec3 hash(vec2 p){
 vec3 a=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973));
 a+=dot(a,a.yzx+33.33);return fract((a.xxy+a.yzz)*a.zyx);
}
vec3 beads(vec2 p,float cell,float phase,float coverage){
 vec2 g=p*cell;
 vec3 rnd=hash(floor(g)+phase);
 vec2 q=fract(g)-.18-.64*rnd.xy;
 q.y*=.84;
 float radius=(.035+.192*rnd.z*rnd.z)*min(1.,coverage*1.3);
 float m=1.-smoothstep(radius*.62,radius+.011,length(q));
 m*=step(rnd.x,coverage);
 return vec3(q*m,m);
}
// Project lamps with the same eye point, road curvature and yaw as the mesh pass.
uniform vec2 opposingZ;
uniform vec3 beamGain;
vec2 lampDelta(float x,float y,float z){
 vec2 screen=vec2(x+bend(z)-.32-driver.x-driver.y*z,y-cam.w);
 return .5*(vec2((2.*uv.x-1.)*cam.x,2.*uv.y-1.-cam.z)-cam.y*screen/z);
}
// Cool oncoming pair. A diffuse veil, a tight core and a wet-glass streak have
// different falloffs. The high-beam portion fades as the vehicle draws level.
float headPair(float x,float z,float gain,vec2 wetOffset,float scatter){
 z-=2.343;
 if(z<1.5||z>93.)return 0.;
 vec2 q=lampDelta(x,.85,z);
 float fade=exp(-z*(.009+.012*motion.w))*(1.-smoothstep(76.,93.,z));
 float radius=.029+.116*gain+.03*motion.w;
 float v=length(q);
 float halo=(.066*fade+.36*gain)*exp(-v/radius);
 float size=.002+.079/z+.0036*gain;
 float sep=.655*cam.y*.5/z;
 q+=wetOffset*.033;
 vec2 u=vec2(abs(q.x)-sep,q.y);
 float d=length(u);
 float star=exp(-abs(q.y+.086*q.x)/(.0013+.002*gain)-abs(q.x)/(.045+.112*gain));
 float crossbeam=exp(-abs(u.x-.43*u.y)*380.-abs(u.y)*22.);
 float core=exp(-d/size)*2.+.39*exp(-d/(size*3.));
 return halo*scatter+(.42*fade+gain)*(core+.225*star+.098*crossbeam);
}
vec3 nightScatter(vec2 n,float coverage){
 float haze=.77+motion.w*.18+coverage*.29;
 float head=headPair(8.04,opposingZ.x,beamGain.x,n,haze)
          +headPair(8.04,opposingZ.x+69.,beamGain.y,n,haze)
          +headPair(11.71,opposingZ.y,beamGain.z,n,haze);
 vec3 light=vec3(.76,.885,1.)*head;
 float first=30.-mod(motion.x,30.);
 for(int i=0;i<4;i++){
   float z=first+30.*float(i);
   if(z<6.)continue;
   for(int k=0;k<2;k++){
     vec2 q=lampDelta(k==0?3.01:8.59,9.44,z)+n*.023;
     float d=length(q);
     float halo=exp(-d*13.)*.37+exp(-d*66.)*.85;
     float column=exp(-abs(q.x)*24.-abs(q.y)*7.)*smoothstep(.0,.045,-q.y);
     light+=vec3(1.,.535,.176)*(halo+.18*column)*exp(-z*.021)*haze;
   }
 }
 return light;
}

float swept(vec2 p,float center){
 vec2 o=p-vec2(center,.147);o.x*=cam.x;
 float r=length(o),a=atan(o.x,o.y);
 float age=mod(blade.y-acos(clamp((a+.55)/1.02,-1.,1.))+6.28319,6.28319);
 age=min(age,mod(blade.y+acos(clamp((a+.55)/1.02,-1.,1.)),6.28319));
 return smoothstep(.094,.114,r)*(1.-smoothstep(.679,.694,r))*smoothstep(-1.57,-1.5,a)*(1.-smoothstep(.41,.466,a))*(.9-.25*age);
}
void main(){
 vec2 p=uv*vec2(cam.x,1.);
 float time=motion.y;
 float clear=blade.x*max(swept(uv,.71),swept(uv,.33));
 float occ=clamp((1.-clear)*motion.z,0.,1.);
 vec2 drift=vec2(.006*sin(p.y*23.+time),.027*time);
 vec3 drop=beads(p+drift,20.,27.,occ*.76)+beads(p,54.,54.,occ)+beads(p,116.,19.,occ*.7);
 vec2 n=drop.xy;
 vec3 c=texture(scene,uv+n*.098).rgb;
 vec3 scatter=vec3(0.);
 if(nightMode>.5){
   scatter=nightScatter(n,drop.z);
   // Headlight backscatter and windscreen film bloom in dense fog.
   vec2 horizon=vec2((uv.x-.5)*cam.x,uv.y-.5-.5*cam.z);
   float veil=exp(-5.*abs(horizon.x)-18.*abs(horizon.y+.044));
   c+=vec3(.105,.156,.203)*veil*motion.w;
   c+=scatter;
 }
 c=mix(c,c*vec3(.64,.75,.83)+max(0.,-n.y*3.2)*vec3(.64,.71,.74)*mix(1.,.34,nightMode)+mix(.07,.019,nightMode)+scatter*.45,clamp(drop.z,0.,1.));
 // Small chromatic highlights on the water edge.
 c+=clamp(6.*n.y,0.,1.)*vec3(.28,.31,.34)*smoothstep(.08,.16,length(n));
 for(float i=0.;i<2.;i++){
    vec2 v=p-vec2(cam.x*.5,.56);
    float depth=1.0+.6*i;
    vec2 g=vec2((v.x+v.y*(.22-v.x*.72))*105.*depth,v.y*8.*depth+time*(11.+i*4.));
    vec3 h=hash(floor(g)+i);
    float s=(1.-smoothstep(.015,.075,abs(fract(g.x)-h.x)))*smoothstep(.22,.8,fract(g.y))*step(.76,h.y);
    c+=s*(vec3(.095,.11,.13)+.36*scatter)*motion.z;
    if(nightMode>.5){
      vec2 q=vec2((v.x+v.y*(.12-.75*v.x))*155.,v.y*12.+time*17.);
      vec3 r=hash(floor(q)+i);
      float streak=(1.-smoothstep(.012,.078,abs(fract(q.x)-r.x)))*smoothstep(.44,.96,fract(q.y))*step(.77,r.y);
      c+=streak*motion.z*motion.z*(vec3(.094,.119,.157)+scatter*.38);
    }
 }
 // Driver's pupil adaptation and optical rolloff.
 c=pow(max(c,vec3(.001)),vec3(1.055,1.037,1.004));
 c*=1.-.32*dot(uv-.5,uv-.5);
 c+=.018*(tex(uv*1300.+time*11.)-.5);
 col=vec4(c,1.);
}`);
function target(){
 const fb=gl.createFramebuffer(),color=texture(false),depth=gl.createRenderbuffer();
 gl.bindFramebuffer(gl.FRAMEBUFFER,fb);
 gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,color,0);
 gl.bindRenderbuffer(gl.RENDERBUFFER,depth);
 gl.framebufferRenderbuffer(gl.FRAMEBUFFER,gl.DEPTH_ATTACHMENT,gl.RENDERBUFFER,depth);
 return {fb,color,depth}
}
const reflection=target(),mainFrame=target();
function resizeTarget(t,w,h){
 t.w=w;t.h=h;gl.bindTexture(gl.TEXTURE_2D,t.color);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
 gl.bindRenderbuffer(gl.RENDERBUFFER,t.depth);gl.renderbufferStorage(gl.RENDERBUFFER,gl.DEPTH_COMPONENT24,w,h);
 gl.bindFramebuffer(gl.FRAMEBUFFER,t.fb);
 if(gl.checkFramebufferStatus(gl.FRAMEBUFFER)!==gl.FRAMEBUFFER_COMPLETE)throw Error("Offscreen view unavailable")
}
function resizeRoad(){
 const scale=Math.min(devicePixelRatio,1920/innerWidth,1152/innerHeight);
 const w=screen3.width=Math.floor(innerWidth*scale),h=screen3.height=Math.floor(innerHeight*scale);
 resizeTarget(mainFrame,w,h);resizeTarget(reflection,Math.floor(w*.6),Math.floor(h*.6))
}
function sampler(p,name,unit,tex){
 gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,tex);gl.uniform1i(p.loc(name),unit)
}
const empty=gl.createVertexArray();
function fullscreen(){
 gl.bindVertexArray(empty);gl.drawArrays(gl.TRIANGLES,0,3)
}
const focal=2.08;
function drawRoad(row,rain,fog,wipe,phase){
 const s=row.s,t=row.t;
 const x=row.x??0, yaw=(row.steer??0)*.019;
 const pitch=.134+(row.pitch||0)+.002*Math.sin(s*1.73)+.003*Math.sin(s*.38);
 // The same rear-bumper distances select radar targets and place the meshes.
 const traffic=row.vehicles??[[0,-1,row.gap],[1,0,(t*22.6-s+88)%100-87.77],
      [1,1,(t*22.6-s+88)%100+12.23],[1,3,(t*22.6-s+88)%100-29.77],[0,2,row.gap+32.68]];
 const lamps=[350,350];
 const night=!!row.lights;
 const opposing=night?row.lights[0]:105-((t*19+s+69)%128);
 const farLane=night?row.lights[1]:136-((t*24+s+83)%160);
 const here=-(s%240);
 const list=night?[[cars[0],8.04,opposing,-1],[cars[0],8.04,opposing+69,-1],
     [cars[0],11.71,farLane,-1],[cars[0],11.71,farLane+88,-1]]:
     [[cars[3],8.04,opposing,-1],[cars[1],8.04,opposing+128,-1],
     [cars[2],11.71,farLane,-1],[cars[0],11.7,farLane+160,-1]];
 list.push(
     [envModel,0,here,1],[envModel,0,here+240,1]);
 for(const [lane,type,gap] of traffic){
    const rear=gap+1.45;
    if(rear>0)lamps[lane]=Math.min(lamps[lane],rear);
    if(rear>-8)list.push([type<0?truck:cars[type],3.6*lane,rear+(type<0?0:2.32),1])
 }
 const shadows=roadObjects(list,row);
 if(here>-12)list.push([envModel,0,here-240,1]);
 function set(p){
  p.use();gl.uniform4f(p.loc("motion"),s,t,rain,fog);
  gl.uniform1f(p.loc("nightMode"),night?1:0);
  gl.uniform2f(p.loc("driver"),x,yaw);
  gl.uniform4f(p.loc("cam"),innerWidth/innerHeight,focal,pitch,1.49+.006*Math.sin(2*s));
  sampler(p,"grain",0,noise)
 }
 function render(target,flip){
  gl.bindFramebuffer(gl.FRAMEBUFFER,target.fb);gl.viewport(0,0,target.w,target.h);
  if(night)gl.clearColor(.053,.081,.127,1);else gl.clearColor(.475,.556,.619,1);gl.clear(gl.COLOR_BUFFER_BIT|gl.DEPTH_BUFFER_BIT);
  gl.disable(gl.DEPTH_TEST);
  if(flip>0){
    set(landscape);sampler(landscape,"mirror",1,reflection.color);
    gl.uniform4fv(landscape.loc("contact[0]"),shadows);
    gl.uniform4f(landscape.loc("lamps"),lamps[0],lamps[1],opposing-2.35,farLane-2.35);fullscreen()
  }
  set(world);sampler(world,"art",1,art);gl.uniform1f(world.loc("flip"),flip);
  gl.enable(gl.DEPTH_TEST);gl.depthFunc(gl.LEQUAL);
  for(let pass=0;pass<2;pass++){
   if(pass){gl.enable(gl.BLEND);gl.blendFunc(gl.ONE,gl.ONE);gl.depthMask(false)}
   for(let [model,x,z,dir,turn=0] of list){
    const [v,n]=model[pass];if(!n)continue;
    gl.uniform1f(world.loc("turn"),turn);
    gl.uniform4f(world.loc("offset"),x,0,z,dir);gl.bindVertexArray(v);gl.drawArrays(gl.TRIANGLES,0,n)
   }
  }
  gl.disable(gl.BLEND);gl.depthMask(true)
 }
 render(reflection,-1);render(mainFrame,1);
 gl.bindFramebuffer(gl.FRAMEBUFFER,null);gl.viewport(0,0,screen3.width,screen3.height);gl.disable(gl.DEPTH_TEST);
 set(windshield);sampler(windshield,"scene",1,mainFrame.color);
 gl.uniform2f(windshield.loc("opposingZ"),opposing,farLane);
 gl.uniform3fv(windshield.loc("beamGain"),night?row.lights.slice(2):[0,0,0]);
 gl.uniform2f(windshield.loc("blade"),wipe?1:0,phase);fullscreen()
}
resizeRoad();window.addEventListener("resize",resizeRoad);
