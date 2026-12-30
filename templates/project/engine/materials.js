// 材质：同一个表面同时算出“铅笔排线”和“厚涂颜料”两个版本，再由染色遮罩决定显示哪个。
// 五种：PROP 道具/地面/山（模型都用它） WATER 水面 SPLASH 水花 SKY 天空 DAB 颜料碎片
import { COMMON, STROKE } from './glsl.js'

/** 同一时刻最多几条染色事件 */
export const NE = 6
export const KINDS = ['PROP', 'WATER', 'SPLASH', 'SKY', 'DAB']

// 水面高度。world.js 里的 seaY() 是同一条公式的 JS 版，改这里必须一起改，否则船会飘在空中
const HEIGHTS = /* glsl */`
uniform float T;
uniform vec4 uSea;    // 浪高, 尖锐, 速度, 泡沫
uniform vec4 uRing;   // 水面冲击：x, z, 过了几秒, 浪高
uniform vec4 uShock;  // 地面冲击：x, z, 过了几秒, 高度
float ringH(vec2 p){
  if(uRing.z<=0.)return 0.;
  float a=uRing.z,r=distance(p,uRing.xy),R=2.5+a*30.,w=2.6+a*3.4,on=S(0.,.06,a),h=uRing.w*exp(-a*1.7)*on;
  return h*exp(-sq((r-R)/w))+.4*h*exp(-a*1.5)*exp(-sq((r-R*.55)/w))-.45*uRing.w*exp(-r*r/22.)*exp(-a*2.2)*on;
}
float seaH(vec2 p){
  float t=T*uSea.z;vec2 q=p+vec2(1.1*sin(p.y*.21+t*.7),.9*sin(p.x*.17-t*.6));
  float a=.50*sin(q.x*.10+q.y*.40+t*1.6)+.34*sin(-q.x*.31+q.y*.25-t*1.9+1.3)+.20*sin(q.x*.60+q.y*.48+t*2.7)
         +.16*sin(q.x*.83-q.y*.71+t*3.1+.4)+.10*sin(-q.x*1.37-q.y*1.10+t*3.9+2.);
  return (a+uSea.y*(a*a-.25))*uSea.x+ringH(p);
}
float shockH(vec2 p){
  if(uShock.z<=0.)return 0.;
  float a=uShock.z,D=distance(p,uShock.xy),R=2.+a*62.,w=2.2+a*7.;
  return uShock.w*exp(-a*2.1)*exp(-sq((D-R)/w))*S(0.,.05,a);
}
`

export const VERT = custom => /* glsl */`
in vec2 uv1;in vec4 aP;              // uv1=(纹样号, 部件号)  aP=(颜色, 摆动权重)
#ifdef USE_INSTANCING
in vec4 iA;                          // 每一件的染色 rgb；w=1 表示这一件已经上色
#endif
uniform float mid,uFollow;uniform vec4 uSway,uX;uniform vec2 uFlap;uniform vec4 uSpl;
out vec3 vW,vN,vO;out vec2 vUv;out vec4 vA;flat out float vI,vTile,vPart,vDy;out float vZ;
${COMMON}${HEIGHTS}
#ifdef SPINE   // 沿一条曲线弯的身子：position=(左右,上下,前后偏移)，aP.w=离头多远
uniform sampler2D tSp;uniform float spL;
void spine(float s,out vec3 C,out vec3 T3,out vec3 U3,out float k){
  float n=float(textureSize(tSp,0).x),x=clamp(s/spL,0.,1.)*(n-1.);int i=int(min(floor(x),n-2.));float f=x-float(i);
  vec4 a=mix(texelFetch(tSp,ivec2(i,0),0),texelFetch(tSp,ivec2(i+1,0),0),f),b=mix(texelFetch(tSp,ivec2(i,1),0),texelFetch(tSp,ivec2(i+1,1),0),f),c=mix(texelFetch(tSp,ivec2(i,2),0),texelFetch(tSp,ivec2(i+1,2),0),f);
  C=a.xyz;T3=normalize(b.xyz);U3=normalize(c.xyz-T3*dot(c.xyz,T3));k=c.w;
}
#endif
void main(){
  vec3 p=position,n=normal;vUv=uv;vA=aP;vTile=uv1.x;vPart=uv1.y;vDy=0.;vI=mid*23.;
#ifdef SPINE
  {vec3 C,T3,U3;float k;spine(aP.w,C,T3,U3,k);vec3 B3=cross(U3,T3);p=C+(B3*p.x+U3*p.y+T3*p.z)*k;n=normalize(B3*n.x+U3*n.y+T3*n.z);}
#endif
  mat4 M=modelMatrix;
#ifdef USE_INSTANCING
  M=modelMatrix*instanceMatrix;vI+=float(gl_InstanceID);vDy=iA.w;
#ifdef KIND_PROP
  vA=vec4(aP.rgb*iA.rgb,aP.w);
#else
  vA=iA;
#endif
#endif
  ${custom || ''}
  vec3 sc=vec3(length(M[0].xyz),length(M[1].xyz),length(M[2].xyz));vO=p*sc;
  vec3 w=(M*vec4(p,1.)).xyz;n=normalize(mat3(M)*(n/max(sc*sc,vec3(1e-9))));
#ifdef KIND_PROP
  {float q=aP.w;
   if(uFlap.x!=0.){float f=T*uFlap.y+vI*1.7;w+=M[1].xyz*uFlap.x*abs(q)*(sin(f)+.35*abs(q)*cos(f-.6));}
   else w+=q*(uSway.xyz+uSway.w*vec3(sin(T*5.3+w.y*.9+w.x*1.3),.5*sin(T*6.7+w.x*1.1+w.z),cos(T*4.6+w.z*1.2+w.y*.6)));
   if(uFollow>2.5)w.y+=seaH(M[3].xz);else if(uFollow>1.5)w.y+=shockH(M[3].xz);else if(uFollow>.5)w.y+=shockH(w.xz);}
#endif
#ifdef KIND_WATER
  {float e=.18;w.y+=seaH(w.xz);n=normalize(vec3(seaH(w.xz-vec2(e,0))-seaH(w.xz+vec2(e,0)),2.*e,seaH(w.xz-vec2(0,e))-seaH(w.xz+vec2(0,e))));}
#endif
#ifdef KIND_SPLASH   // 水冠：uv=(一圈, 从下到上) uSpl=(高, 底半径, 外扩速度, 外翻) uX=(中心, 过了几秒)
  {float age=uX.w,ph=uv.x*6.28318,v=uv.y,sp=n2(vec2(uv.x*26.,1.7+mid))*.6+n2(vec2(uv.x*71.,4.1+mid))*.4;
   float up=S(0.,.16,age)*exp(-max(0.,age-.30)*1.7)*(1.-S(.75,1.35,age)),Hh=uSpl.x*(.55+.85*sp)*up,Rb=uSpl.y+age*uSpl.z,lean=uSpl.w*(.5+age*2.2),a1=v*1.75;
   float rr=Rb+lean*(1.-cos(a1))*1.1+Hh*.25*v+.5*sin(ph*17.+v*3.)*v,yy=Hh*sin(a1)/.98-.5-age;
   w=uX.xyz+vec3(cos(ph)*rr,yy,sin(ph)*rr);float cv=cos(a1),sv=sin(a1);n=normalize(vec3(-cos(ph)*cv*Hh,lean*sv+.3,-sin(ph)*cv*Hh));
   vUv=vec2(ph*(Rb+2.),v*max(Hh,1.)*1.2);vA=vec4(uv.x,v,sp,age);}
#endif
#ifdef KIND_SKY
  w=cameraPosition+position*380.;
#endif
  vW=w;vN=n;vec4 v4=viewMatrix*vec4(w,1.);vZ=-v4.z;gl_Position=projectionMatrix*v4;
#ifdef KIND_SKY
  gl_Position.z=gl_Position.w*.99999;
#endif
}`

export const FRAG = /* glsl */`
precision highp float;precision highp int;precision highp sampler2DArray;
in vec3 vW,vN,vO;in vec2 vUv;in vec4 vA;flat in float vI,vTile,vPart,vDy;in float vZ;
uniform float PX,shOn,front,uSplit,uFlow;uniform vec3 sunDir,camP,uShade;uniform sampler2D tShadow;uniform mat4 mShadow,uVP;
uniform sampler2DArray tOrn;uniform int uOrn[32];
uniform float hgl[12];uniform vec3 hgc[12];           // 部件发光：强度、颜色
uniform vec4 uSurf,uRec,uMix;uniform vec3 uPal[4],uSpk[2];
uniform vec3 uWat[4],uFoam;uniform float uArc;
uniform vec3 uSkL[4],uSkH[4],uSunC,uHalo;uniform vec4 uSkS,uSunD;uniform float uPolar;
uniform int nE;uniform vec4 eO[${NE}],eK[${NE}];      // 染色事件：(中心,半径) (目标,天空角度,毛边,天空中心抬高)
layout(location=0) out vec4 o0;                       // 颜料颜色 + 笔触高低
layout(location=1) out vec4 o1;                       // 铅笔明暗, 上色程度, 线条轻重, 始终有颜色
layout(location=2) out vec4 o2;                       // 法线 xy, 物体编号, 深度
${COMMON}${HEIGHTS}${STROKE}
float sh(vec3 w){
  vec4 q=mShadow*vec4(w,1.);vec3 c=q.xyz/q.w*.5+.5;
  if(any(lessThan(c.xy,vec2(.01)))||any(greaterThan(c.xy,vec2(.99)))||c.z>1.)return 1.;
  float s=0.;vec2 px=1./vec2(textureSize(tShadow,0));
  for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++)s+=step(c.z-.0018,texture(tShadow,c.xy+vec2(i,j)*px*1.5).r);
  return mix(1.,s/9.,shOn);
}
// ---------- 染色：在三维空间里从爆点往外炸，前沿是一根根放射的尖刺 ----------
// 在每一笔的中心判断，所以颜色是一笔一笔翻过来的。返回 (上色程度, 前沿强度)
vec2 dyeW(vec3 wp,vec3 r){
  float d=0.,f=0.;
  for(int i=0;i<nE;i++){
    vec3 v=wp-eO[i].xyz;float rr=length(v*vec3(1.,.8,1.)),A=eK[i].z,ph=atan(v.z,v.x+1e-5);
    float sp=n2(vec2(ph*9.,float(i)*7.+rr*.05))*.6+n2(vec2(ph*27.,rr*.10))*.4;
    float e=eO[i].w-rr+(sp-.5)*A*2.2+(r.y-.5)*A*.5,m=S(0.,.30,e);
    d=mix(d,eK[i].x,m);f=mix(f,eK[i].x*S(A,A*.25,e),m);
  }
  return vec2(d,f);
}
// 天空没有距离，用角度：从爆点方向往四周铺
vec2 dyeS(vec3 rd,vec3 r){
  float d=0.,f=0.;
  for(int i=0;i<nE;i++){
    vec3 c=normalize(eO[i].xyz+vec3(0,eK[i].w,0)-camP+1e-4);float a=acos(clamp(dot(c,rd),-1.,1.));
    vec3 X=normalize(cross(c,vec3(0,1,.01))),Y=cross(X,c);float ph=atan(dot(rd,Y),dot(rd,X)+1e-5);
    float sp=n2(vec2(ph*7.,a*1.5+float(i)*3.))*.6+n2(vec2(ph*21.,a*2.))*.4;
    float e=eK[i].y-a+(sp-.5)*.85+(r.y-.5)*.16,m=S(0.,.012,e);
    d=mix(d,eK[i].x,m);f=mix(f,eK[i].x*S(.34,.10,e),m);
  }
  return vec2(d,f);
}
// 半染色定帧：画面左半铅笔、右半颜料，按笔触中心分，所以分界是一笔一笔的
vec2 split(vec2 d,vec3 wc){if(uSplit<=0.)return d;vec4 q=uVP*vec4(wc,1.);return vec2(step(uSplit,q.x/q.w*.5+.5),0.);}
vec3 accent(float r){return r<.2?vec3(1.,.80,.05):r<.4?vec3(1.,.16,.36):r<.58?vec3(1.,.44,.05):r<.76?vec3(.05,.80,.86):r<.88?vec3(.98,.96,.90):vec3(.50,.16,.86);}
// 三段明暗：亮部偏暖，暗部偏 uShade，交界被笔触打碎
vec3 tone(vec3 b,float l,vec3 r,vec3 shd){
  l+=(r.y-.5)*.26;vec3 hi=min(b*1.12+vec3(.13,.10,.02),1.1),sd=mix(b*vec3(.40,.34,.62),shd,.42);
  return mix(mix(sd,b,S(.30,.36,l)),hi,S(.70,.76,l));
}
void put(vec3 paint,float h,float sk,vec2 dy,float line,float own,vec3 N,float id){
  vec3 vn=(viewMatrix*vec4(N,0.)).xyz;
  o0=vec4(max(paint,0.),h);o1=vec4(clamp(sk,0.,1.),own>.5?1.:dy.x,line,own);o2=vec4(vn.xy,id,vZ);
}
#ifdef KIND_SKY
vec2 swirl(vec2 p){   // 天空的行笔方向：几个大漩涡
  float e=.05,a=fb2(p*1.15+3.),bx=fb2((p+vec2(e,0))*1.15+3.),by=fb2((p+vec2(0,e))*1.15+3.);vec2 g=vec2(bx-a,by-a)/e,d=vec2(-g.y,g.x);
  vec2 c1=p-vec2(-.62,.55),c2=p-vec2(.70,.95),c3=p-vec2(.1,1.75);
  d+=uSkS.z*(5.7*vec2(-c1.y,c1.x)*exp(-dot(c1,c1)*5.)+5.7*vec2(c2.y,-c2.x)*exp(-dot(c2,c2)*6.)+3.2*vec2(-c3.y,c3.x)*exp(-dot(c3,c3)*3.));
  return normalize(d+vec2(.55,.10)+1e-5);
}
vec3 skyCol(vec2 p,vec3 r){
  float v=fb2(p*vec2(1.25,2.)+1.3+.35*fb2(p*2.3)),k=clamp((uPolar>.5?1.6-length(p):p.y)*.55+.12,0.,1.),b=v*1.25-.12+(r.z-.5)*.13;
  vec3 c=mix(ramp(b,uSkL[0],uSkL[1],uSkL[2],uSkL[3]),ramp(b,uSkH[0],uSkH[1],uSkH[2],uSkH[3]),S(uSkS.x,uSkS.y,k+(r.y-.5)*.3));
  if(r.x>1.-uSkS.w)c=r.y<.6?vec3(1.,.95,.72):vec3(.72,.90,1.);
  return c;
}
// 天空横着绕一圈正好是 8，笔触的格子能对上；快到背后那条接缝时，两边的走向和颜色互相渗透
float edge(vec2 p){return uPolar>.5?0.:.5*S(1.4,0.,4.-abs(p.x));}
vec2 other(vec2 p){return vec2(p.x-(p.x<0.?-8.:8.),p.y);}
vec2 skyP(vec3 d){return vec2(atan(d.x,-d.z)*1.2732395,asin(clamp(d.y,-1.,1.))*1.15);}
vec3 skyDir(vec2 p){
  if(uPolar>.5){float a=length(p)/1.15;vec2 d=p/max(length(p),1e-4);return vec3(d.x*sin(a),cos(a),-d.y*sin(a));}
  p/=vec2(1.2732395,1.15);return vec3(sin(p.x)*cos(p.y),sin(p.y),-cos(p.x)*cos(p.y));
}
#endif
void main(){
  vec3 Ng=normalize(vN),V=normalize(camP-vW);
#ifndef KIND_SKY
  if(dot(Ng,V)<0.)Ng=-Ng;
#endif
  vec3 N=Ng;
#ifdef KIND_DAB   // 一笔颜料：两头参差、带鬃毛
  {vec2 q=vUv*2.-1.;float ay=abs(q.y),ax=abs(q.x),b=n2(vec2(q.y*5.+vI*3.7,q.x*1.2+vI))*.65+n2(vec2(q.y*13.+vI,q.x*1.6))*.35;
   if(ay>1.-.30*n2(vec2(q.x*3.+vI*1.3,vI*2.1+sign(q.y)*4.))-.55*S(.2,1.,ax)*ax||ax>1.-.45*n2(vec2(q.y*4.+vI*5.,sign(q.x)*3.)))discard;
   if(b<.30*S(0.,.95,q.x))discard;
   float L=clamp(dot(N,sunDir)*.35+.75,0.,1.2);vec2 dy=split(dyeW(vW,vec3(.5)),vW);
   put(vA.rgb*(.80+.42*b)*L,b*(1.-.4*ay*ay)+.35*S(.5,.85,ay),mix(.50+.45*b,1.,vA.w),dy,.35,vA.w,N,2.+fract(vI*.1731)*200.);return;}
#endif
  // ---------- 每种表面：p 表面坐标，dir 行笔方向，px 一笔多大 ----------
  vec2 p=vUv,dir=vec2(0,1);float px=62.*PX,asp=.27,wob=.7,lineW=1.,own=0.,id=1.+fract((floor(vI)*7.13)*.1731)*200.,pencil=1.;vec3 shd=uShade;
#ifdef KIND_PROP
  dir=normalize(vec2(.10*sin(vUv.y*2.),1.));px=uSurf.x*PX;wob=.40;lineW=1.72;own=uSurf.z;pencil=1.05;
  if(uFlow>.5){   // 地面、石头：按三个方向投影，行笔顺着坡往下
    vec3 a=abs(Ng),q=uFlow>1.5?vW:vO,fl=normalize(vec3(.15*sin(q.y*.7),-1.,.12*sin(q.x*.6)));wob=.8;
    if(a.y>a.x&&a.y>a.z){p=q.xz;dir=normalize(vec2(-Ng.z,Ng.x)+vec2(.06*sin(q.x*.05),.03));}
    else if(a.x>a.z){p=q.zy;dir=normalize(fl.zy);}else{p=q.xy;dir=normalize(fl.xy);}
  }
#endif
#ifdef KIND_WATER
  p=vW.xz;{float e=.6;vec2 g=vec2(seaH(p+vec2(e,0))-seaH(p-vec2(e,0)),seaH(p+vec2(0,e))-seaH(p-vec2(0,e)));dir=normalize(vec2(-g.y,g.x)+vec2(.35,.05));
   if(uRing.z>0.){vec2 q=p-uRing.xy;float r=length(q);dir=normalize(mix(dir,vec2(-q.y,q.x)/max(r,.1)*sign(dir.x*-q.y+dir.y*q.x+.001),.75*exp(-uRing.z*1.1)));}}
  px=74.*PX;asp=.25;shd=mix(uShade,uWat[0]*.6,.7);
#endif
#ifdef KIND_SPLASH
  dir=normalize(vec2(.18*sin(vUv.x*2.),1.));px=78.*PX;asp=.24;if(vA.y>.62+.42*n2(vec2(vA.x*90.,2.)))discard;shd=mix(uShade,uWat[0]*.7,.7);
#endif
#ifdef KIND_SKY
  vec3 rd=normalize(vW-camP);vec2 sunP=vec2(0.);
  if(uPolar>.5){float r9=acos(clamp(rd.y,-1.,1.))*1.15;vec2 d9=normalize(vec2(rd.x,-rd.z)+1e-5);p=d9*r9;dir=normalize(vec2(-d9.y,d9.x)-d9*.30);}
  else{gWrap=8.;p=skyP(rd);dir=swirl(p);float e=edge(p);if(e>0.)dir=normalize(mix(dir,swirl(other(p)),e)+1e-4);
    if(uSunD.w>0.){sunP=skyP(uSunD.xyz);vec2 q=p-sunP;q.x-=8.*floor(q.x/8.+.5);dir=normalize(mix(dir,normalize(vec2(-q.y,q.x)+1e-5),S(uSunD.w*4.5,uSunD.w*1.5,length(q))));}}
  px=96.*PX;asp=.24;wob=.35;lineW=0.;id=0.;
#endif
  // ---------- 找到这个像素属于哪一笔 ----------
  vec2 da=dFdx(p),db=dFdy(p);if(gWrap>0.){da.x-=gWrap*floor(da.x/gWrap+.5);db.x-=gWrap*floor(db.x/gWrap+.5);}float mx=max(length(da),length(db)),fw=max(sqrt(abs(da.x*db.y-da.y*db.x)+1e-12),mx*.30);
  vec3 Tw,Bw;{float det=da.x*db.y-da.y*db.x;det=abs(det)<1e-12?1e-12:det;vec3 wx=dFdx(vW),wy=dFdy(vW);Tw=(wx*db.y-wy*da.y)/det;Bw=(wy*da.x-wx*db.x)/det;}
  Stk s=strokes(p,dir,px,asp,wob,fw);vec2 dc=clamp(s.c-p,-s.cell*1.2,s.cell*1.2);
  vec3 wc=vW+clamp(Tw*dc.x+Bw*dc.y,-4.,4.),r=s.r,r2=s.r2,col=vec3(.8);
  float lit=clamp(dot(N,sunDir)*.55+.45,0.,1.),shf=1.,spec=0.,ink=0.,glow=0.,skyDk=0.;
#ifndef KIND_SKY
  shf=mix(.40,1.,sh(mix(vW,wc,.5)+Ng*.06));lit*=shf;
#endif
  // ---------- 颜色 ----------
#ifdef KIND_PROP
  {vec4 q=vec4(.6,0.,1.,1.);int lay=vTile<-.5?-1:uOrn[int(vTile+.5)];
   if(lay>=0){   // 纹样：r 高低 g 墨线 b 凸起处 a 凹处阴影
     vec2 gx=dFdx(vUv),gy=dFdy(vUv);float e=1.4/1024.,l=float(lay);q=textureGrad(tOrn,vec3(vUv,l),gx,gy);
     vec2 g=vec2(textureGrad(tOrn,vec3(vUv+vec2(e,0),l),gx,gy).r-textureGrad(tOrn,vec3(vUv-vec2(e,0),l),gx,gy).r,textureGrad(tOrn,vec3(vUv+vec2(0,e),l),gx,gy).r-textureGrad(tOrn,vec3(vUv-vec2(0,e),l),gx,gy).r)/(2.*e);
     if(uFlow<.5)N=normalize(N-uSurf.y*(g.x*normalize(Tw+1e-9)+g.y*normalize(Bw+1e-9)));if(dot(N,V)<.02)N=normalize(N+V*(.03-dot(N,V)));
     lit=clamp(dot(N,sunDir)*.62+.42,0.,1.)*shf*mix(.45,1.,q.a);
   }
   vec3 b0=vA.rgb;
   if(uMix.x>0.){float k=.10+lit*uMix.y+(r.z-.5)*.32+uMix.z*(n2(s.c*.09+3.)-.5);b0=mix(b0,ramp(k,uPal[0],uPal[1],uPal[2],uPal[3]),uMix.x);
     float cl=n2(s.c*.12+20.);if(r2.y<uMix.w*(.25+1.5*S(.5,.75,cl)))b0=r2.x<.62?uSpk[0]:uSpk[1];}
   vec3 rc=mix(b0*vec3(.34,.26,.42),uRec.rgb,uRec.a);col=mix(rc,b0,q.b);
   col=mix(col,min(b0*1.18+vec3(.06,.05,.0),1.),S(.62,.95,q.r)*q.b*.7);col*=.93+.16*r.x;ink=q.g*.95;col=mix(col,vec3(.07,.03,.10),q.g*.80);
   vec3 hv=normalize(sunDir+V);spec=uSurf.w*S(.965,.995,dot(N,hv))*.8*q.b;
   float rim=S(.62,.95,1.-abs(dot(N,V)))*S(0.,.5,dot(N,normalize(vec3(sunDir.x,.2,-sunDir.z))));col=mix(col,min(b0*1.35+.12,1.),rim*.45*uSurf.w);
   int pt=int(vPart+.5);if(pt>0&&pt<12&&hgl[pt]>0.){glow=min(hgl[pt],1.);col=mix(col,hgc[pt]*(1.05+.5*r.x),glow);lit=mix(lit,1.,glow);ink*=1.-.7*glow;}
   shd=mix(uShade,b0*vec3(.44,.28,.62),.62);}
#endif
#ifdef KIND_WATER
  {float h=seaH(s.c)+(r.z-.5)*.7;vec2 g2=vec2(seaH(s.c+vec2(.5,0))-seaH(s.c-vec2(.5,0)),seaH(s.c+vec2(0,.5))-seaH(s.c-vec2(0,.5)));
   float k=.30+.22*clamp(h,-1.5,1.3)+.02*S(1.3,4.5,h)+.55*(n2(s.c*.55+vec2(0,T*.6))-.5)+g2.y*.22;col=ramp(k,uWat[0],uWat[1],uWat[2],uWat[3]);
   float fo=S(.80,.90,k+.34*(n2(s.c*1.1)-.5))*uSea.w;if(uRing.z>0.){float rel=h/(uRing.w*exp(-uRing.z*1.7)*1.25+.01);fo=max(fo*(1.-S(1.4,2.6,h)*.8),S(.74,.98,rel+(r.x-.5)*.35)*S(1.2,2.2,h));}
   float nr=S(4.,15.,distance(vec3(s.c.x,vW.y,s.c.y),camP));fo*=mix(.12,1.,nr);   // 紧贴镜头的浪沫压暗，不然脚下一亮一暗地闪
   col=mix(col,mix(uWat[3],uFoam,S(.35,.75,r.x)),fo);if(r2.y<.045)col=accent(r2.x);}
#endif
#ifdef KIND_SPLASH
  {float v=vA.y+(r.z-.5)*.20;col=ramp(v*1.12,uWat[0],uWat[1],uWat[2],uWat[3]);
   col=mix(col,uFoam,S(.52,.66,n2(vec2(s.c.x*.55,s.c.y*.16+vI))+.22*(r.x-.5)+.16*(vA.y-.6))*S(.35,.75,vA.y));
   float nr=S(7.,22.,distance(vW,camP));col=mix(mix(uWat[1],col,.34),col,nr);if(r2.y<.07)col=accent(r2.x);lit=max(lit,.42);}
#endif
#ifdef KIND_SKY
  {if(uPolar<.5)s.c.x-=8.*floor(s.c.x/8.+.5);
   float e=edge(s.c),cl=fb2(s.c*2.2+4.),cd=fb2(s.c*1.7+9.);col=skyCol(s.c,r);if(e>0.){vec2 o=other(s.c);col=mix(col,skyCol(o,r),e);cl=mix(cl,fb2(o*2.2+4.),e);cd=mix(cd,fb2(o*1.7+9.),e);}
   skyDk=cd;   if(uSunD.w>0.){float d=acos(clamp(dot(skyDir(s.c),uSunD.xyz),-1.,1.))+(r.x-.5)*.05;col=mix(col,uHalo,.75*S(uSunD.w*3.2,uSunD.w,d));col=mix(col,uSunC,S(uSunD.w+.01,uSunD.w-.01,d));}
   lit=.52+.45*(cl-.5);wc=camP+skyDir(s.c)*380.;}
#endif
  // ---------- 颜料版 ----------
  vec2 dy;vec3 pt;
#ifdef KIND_SKY
  dy=split(dyeS(rd,r),wc);pt=col;
#else
  dy=split(dyeW(wc,r),wc);pt=tone(col,lit,r,shd);
#endif
  pt*=.86+.28*r.x;pt+=(r2-.5)*vec3(.10,.07,.10);pt*=.90+.20*s.br;pt=mix(pt,accent(r2.y),dy.y*front*step(own,.5)*.85);pt+=spec*vec3(1.,.93,.75);
  // ---------- 铅笔版 ----------
  float dk=clamp((.86-lit)*1.45*pencil,0.,1.),sk;
#ifdef KIND_PROP   // 铜版画式排线：线距跟着画面走，粗细跟着明暗走，暗处再交叉一层
  {float l2=log2(max(8.5*PX*fw,1e-6)),l0=floor(l2),f2=l2-l0,c0=exp2(l0),aa=.75*fw/c0;vec2 nd=vec2(dir.y,-dir.x);
   float t0=clamp(dk*1.05-.10+(n2(p/c0*.11)-.5)*.16,0.,1.),x=dot(p,nd)/c0+1.1*(n2(p/c0*.045+3.)-.5),i=floor(x+.5),odd=mod(i,2.);
   float hw=.50*clamp(t0*.78,0.,.60)*mix(1.,1.-f2,odd)*mix(1.,1.32,f2*(1.-odd)),L1=S(hw+aa,hw-aa,abs(x-i))*step(.012,hw);
   vec2 n3x=normalize(nd*.52+dir*.86);x=dot(p,n3x)/c0+(n2(p/c0*.05+9.)-.5);i=floor(x+.5);odd=mod(i,2.);
   hw=.42*clamp((t0-.58)*1.2,0.,.5)*mix(1.,1.-f2,odd);L1=max(L1,S(hw+aa,hw-aa,abs(x-i))*step(.012,hw));
   sk=1.-.10*S(.2,.95,dk)-.84*L1*(.80+.35*n2(p/c0*.3))-.78*ink;own=max(own,step(.5,glow));dy.x=max(max(dy.x,step(.5,glow)),step(r.y*.96+.02,vDy));}
#else
  float w1=1.10/max(asp*s.cell/fw/PX,1.),on=step(r.x*.92,dk*1.1+.30*pencil);
#ifdef KIND_WATER   // 水面的铅笔：一圈圈错开的弧
  {float h=seaH(s.c);dk=clamp(.26-.16*h+.4*(n2(s.c*.5)-.5),0.,.50);on=step(r.x*.92,dk*1.1+.12)*mix(1.,.45,uArc);
   if(uArc>.5){vec2 pw=vW.xz+vec2(n2(vW.xz*.22)-.5,n2(vW.xz*.22+9.)-.5)*2.6;const float CS=15.;vec2 qs=pw/CS;float jb=floor(qs.y*4.)+2.,sc=0.;
     for(int j=0;j<5;j++){float jj=jb-float(j),off=.5*mod(jj,2.);vec2 cc=vec2(floor(qs.x-off)+.5+off,jj*.25);float dd=length(qs-cc);if(dd<.5){sc=dd*2.;break;}}
     float dl=abs(fract(sc*4.+.5)-.5)/4.*.5*CS,wl=mix(1.,1.9,step(.94,sc));
     ink=(1.-S(.8*wl,2.3*wl,dl/(mx*.62)/PX))*S(9.,30.,CS/mx/PX)*(.70+.45*n2(vW.xz*1.1));dk=clamp(dk+.34*(1.-sc)*S(9.,30.,CS/mx/PX)-.08,0.,1.);}}
#endif
#ifdef KIND_SKY
  dk=(.18+.5*S(.45,.75,skyDk))*.55;on=step(r.x*.92,dk);
#endif
  float ln=0.;for(int i=0;i<3;i++){if(float(i)*.32>dk*1.5+.12)continue;ln=max(ln,1.-S(w1*.55,w1*1.35,abs(s.q.y-(float(i)-1.)*.52-(r2.y-.5)*.3)));}
  ln*=on*(.42+.58*dk)*S(1.,.55,abs(s.q.x))*(.55+.75*s.br);
  sk=1.-.33*S(.20,.95,dk+(r.y-.5)*.22)-.92*ln-.74*ink;
#endif
  put(pt,hgt(s),sk,dy,lineW,own,N,id);
}`

export const DEPTH_FRAG = 'precision highp float;void main(){}'
