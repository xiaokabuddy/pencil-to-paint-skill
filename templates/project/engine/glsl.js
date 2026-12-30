// 笔触引擎：每个表面都由一笔一笔的“笔触”铺满。
// 白描时这一笔是铅笔排线，上色后同一笔变成一块厚颜料（带高度，合成时打侧光做出浮雕）。
export const COMMON = /* glsl */`
#define S(a,b,x) smoothstep(a,b,x)
float sq(float x){return x*x;}
uvec3 pcg(uvec3 v){v=v*1664525u+1013904223u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;v^=v>>16u;v.x+=v.y*v.z;v.y+=v.z*v.x;v.z+=v.x*v.y;return v;}
vec3 H(ivec3 p){return vec3(pcg(uvec3(p)))*2.3283064e-10;}
float h21(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
float n2(vec2 p){
  vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);
  return mix(mix(h21(i),h21(i+vec2(1,0)),f.x),mix(h21(i+vec2(0,1)),h21(i+vec2(1,1)),f.x),f.y);
}
float fb2(vec2 p){return n2(p)*.55+n2(p*2.03+7.1)*.28+n2(p*4.1+3.3)*.17;}
vec3 ramp(float t,vec3 a,vec3 b,vec3 c,vec3 d){t=clamp(t,0.,1.)*3.;return t<1.?mix(a,b,t):t<2.?mix(b,c,t-1.):mix(c,d,t-2.);}
`

export const STROKE = /* glsl */`
// c 笔触中心  r/r2 这一笔的随机数  q 笔触内坐标(-1..1)  br 鬃毛  pri 谁压着谁  cell 格子大小
float gWrap=0.;   // >0 时横向每隔这么远接回来（天空绕一圈没有接缝）
struct Stk{vec2 c;vec3 r;vec3 r2;vec2 q;float br;float pri;float cell;};
// 铺一层：p 表面坐标，dir 行笔方向，cell 一笔占的格子，asp 半宽/格子
void lay(vec2 p,vec2 dir,float cell,int seed,float keep,float asp,float base,float wob,inout Stk s){
  vec2 g=p/cell;ivec2 i=ivec2(floor(g));vec2 nd=vec2(-dir.y,dir.x);
  for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){
    ivec2 ci=i+ivec2(x,y),hi=ci;if(gWrap>0.){int m=int(gWrap/cell+.5);hi.x=((ci.x%m)+m)%m;}vec3 r=H(ivec3(hi,seed));
    if(r.z>keep)continue;
    float pri=base+r.x*.9;if(pri<=s.pri)continue;
    vec2 c=vec2(ci)+.5+(r.xy-.5)*.9,d=g-c;vec3 r2=H(ivec3(hi,seed+911));
    vec2 D=normalize(dir+nd*(r2.x-.5)*wob),N=vec2(-D.y,D.x);
    vec2 q=vec2(dot(d,D)/(.86+.34*r2.y),dot(d,N)/(asp*(.62+.76*r2.z)));
    float ax=abs(q.x),ay=abs(q.y);if(ax>1.||ay>1.)continue;
    if(ax>1.-.55*n2(vec2(q.y*3.7+r.y*71.,r.x*13.+sign(q.x)*3.)))continue;   // 两头参差
    if(ay>1.-.25*n2(vec2(q.x*2.6+r.x*29.,r.z*41.+sign(q.y)*5.)))continue;   // 两边不齐
    float b=n2(vec2(q.y*4.2+r.x*57.,q.x*.9+r.y*33.))*.65+n2(vec2(q.y*10.+r.y*31.,q.x*1.3+r.x*17.))*.35;
    if(b<.24*S(-.2,.9,q.x)+.04&&base>.5)continue;                           // 收笔飞白
    s.c=c*cell;s.r=r;s.r2=r2;s.q=q;s.br=b;s.pri=pri;s.cell=cell;
  }
}
// px：一笔的格子在画面上占多少像素。远近自动换粗细，一笔一笔地换，不会整体渐变
Stk strokes(vec2 p,vec2 dir,float px,float asp,float wob,float fw){
  float L=log2(max(fw*px,1e-5)),l0=floor(L),f=L-l0,c0=exp2(l0);int k=int(l0)*37;
  Stk s;s.c=p;s.r=vec3(.5);s.r2=vec3(.5);s.q=vec2(0.);s.br=.5;s.pri=-1.;s.cell=c0*2.;
  lay(p,dir,c0*2.,k+38,1.,asp,0.,wob,s);lay(p,dir,c0*2.,k+39,1.,asp,1.,wob,s);
  lay(p,dir,c0,k+1,1.-f,asp,2.,wob,s);lay(p,dir,c0,k+2,1.-f,asp,3.,wob,s);
  return s;
}
// 颜料的高低：中间薄、两边和收笔处堆起来
float hgt(Stk s){
  float ay=abs(s.q.y);
  return fract(s.pri*.7)*.30+(.30+.70*s.br)*(1.-.45*ay*ay)+.34*S(.55,.86,ay)*(1.-S(.86,1.,ay))+.30*S(.35,.85,s.q.x)*(1.-S(.85,1.,s.q.x));
}
`
