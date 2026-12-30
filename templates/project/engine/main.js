// 渲染主循环：阴影 → 几何缓冲 → 铅笔/颜料合成 → 多次采样累加（抗锯齿 + 动态模糊）→ 出图
import * as THREE from 'three'
import { FullScreenQuad } from 'three/addons/postprocessing/Pass.js'
import cfg from '../project.js'
import { COMMON } from './glsl.js'
import { NE } from './materials.js'
import { buildWorld, loadBin, U, usedTiles } from './world.js'
import { checkParts } from './film.js'
import { FPS, FRAMES } from './util.js'
import ORNAMENTS from './ornaments.json' with { type: 'json' }

const q = new URLSearchParams(location.search), W = +(q.get('w') || cfg.width), H = +(q.get('h') || Math.round(W * cfg.height / cfg.width / 2) * 2), studio = q.has('studio')
const renderer = new THREE.WebGLRenderer({ antialias: false, preserveDrawingBuffer: true, powerPreference: 'high-performance' })
renderer.setPixelRatio(1); renderer.setSize(W, H, false); renderer.autoClear = false
renderer.debug.onShaderError = (gl, program, vs, fs) => {
  const bad = [fs, vs].find(s => /ERROR/.test(gl.getShaderInfoLog(s) || '')) || fs, log = gl.getShaderInfoLog(bad) || gl.getProgramInfoLog(program) || '', src = gl.getShaderSource(bad).split('\n'), m = /ERROR: 0:(\d+)/.exec(log)
  console.error('着色器编译失败 ' + log.slice(0, 600) + (m ? ' >> ' + (src[m[1] - 1] || '').slice(0, 300) : ''))
}
// 1 = 1080×1920 的一个像素。所有笔触、线条粗细都按它缩放，540p 预览和 1080p 成片看起来一样
U.PX.value = Math.sqrt(W * H / (1080 * 1920))

// ---------- 场景 ----------
const scene = new THREE.Scene(), bad = studio ? [] : checkParts(); if (bad.length) throw new Error('分镜时间有问题：\n' + bad.join('\n'))
if (studio) await Promise.all(q.get('models').split(',').map(loadBin))
const world = await buildWorld(scene, { studio, range: q.has('a') ? [+q.get('a'), +q.get('b')] : null })

// ---------- 纹样和文字 → 纹理数组 ----------
{
  const labels = (cfg.labels || []).map(l => typeof l === 'string' ? { text: l } : l), names = [...usedTiles].filter(f => !f.startsWith('label')), n = 1024, layers = Math.max(1, names.length + labels.length), D = new Uint8Array(n * n * 4 * layers)
  if (labels.length > 8) throw new Error('labels 最多 8 个')
  for (const f of usedTiles) if (f.startsWith('label') && !labels[+f.slice(5)]) throw new Error(`模型上贴了 ${f}，但 project.js 的 labels 里没有第 ${+f.slice(5) + 1} 条`)
  await Promise.all(names.map(async (f, i) => {
    const r = await fetch(`/assets/ornaments/${f}.raw`); if (!r.ok) throw new Error(`纹样 ${f} 还没生成：tools/ff.sh python models/ornaments.py ${f}`)
    D.set(new Uint8Array(await r.arrayBuffer()), i * n * n * 4); U.uOrn.value[ORNAMENTS[f]] = i
  }))
  if (labels.length) {
    const k = document.createElement('canvas'), c = k.getContext('2d', { willReadFrequently: true }); k.width = k.height = n
    for (const [i, { text, dir = 'v', aspect = dir === 'v' ? 1 / text.length : text.length, font = cfg.font.family, weight = 400, pad = .08 }] of labels.entries()) {
      // aspect 是牌子的实际宽高比：贴图是正方形，这里先反着压扁，贴上去字才不变形
      await document.fonts.load(`${weight} 200px "${font}"`, text); if (!document.fonts.check(`${weight} 200px "${font}"`, text)) throw new Error(`字体 ${font} 没装好`)
      const m = [...text].length, cell = dir === 'v' ? Math.min(1 / m, aspect) : Math.min(aspect / m, 1), size = cell * (1 - pad * 2) * n
      c.fillStyle = '#000'; c.fillRect(0, 0, n, n); c.fillStyle = '#fff'; c.textAlign = 'center'; c.textBaseline = 'middle'; c.font = `${weight} ${size}px "${font}"`;
      [...text].forEach((ch, j) => { const o = (j + .5) / m * (1 - pad * 2) + pad; c.save(); c.translate(dir === 'v' ? n / 2 : o * n, dir === 'v' ? o * n : n / 2); c.scale(1 / aspect, 1); c.fillText(ch, 0, size * .03); c.restore() })
      const a = c.getImageData(0, 0, n, n).data, l = names.length + i; U.uOrn.value[24 + i] = l
      for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) { const v = a[(y * n + x) * 4] / 255, o = l * n * n * 4 + ((n - 1 - y) * n + x) * 4; D[o] = (.25 + .6 * v) * 255; D[o + 1] = v > .15 && v < .85 ? 255 : 0; D[o + 2] = v * 255; D[o + 3] = 255 }
    }
  }
  const t = new THREE.DataArrayTexture(D, n, n, layers); Object.assign(t, { format: THREE.RGBAFormat, type: THREE.UnsignedByteType, wrapS: THREE.RepeatWrapping, wrapT: THREE.RepeatWrapping, minFilter: THREE.LinearMipmapLinearFilter, magFilter: THREE.LinearFilter, generateMipmaps: true, anisotropy: 8, colorSpace: THREE.NoColorSpace, needsUpdate: true }); U.tOrn.value = t
}

// ---------- 画布 ----------
const cam = new THREE.PerspectiveCamera(70, W / H, .08, 1200), sunCam = new THREE.OrthographicCamera(-20, 20, 20, -20, 1, 260)
const flt = { type: THREE.FloatType, minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter, generateMipmaps: false }, SM = 4096
if (!renderer.extensions.get('EXT_color_buffer_float')) throw new Error('这块显卡不支持浮点画布（EXT_color_buffer_float），渲不了')
renderer.extensions.get('OES_texture_float_linear')
const gbuf = new THREE.WebGLRenderTarget(W, H, { ...flt, count: 3 }), one = new THREE.WebGLRenderTarget(W, H, { ...flt, depthBuffer: false }), acc = new THREE.WebGLRenderTarget(W, H, { ...flt, depthBuffer: false, minFilter: THREE.LinearFilter, magFilter: THREE.LinearFilter })
const shadowRT = new THREE.WebGLRenderTarget(SM, SM, { minFilter: THREE.NearestFilter, magFilter: THREE.NearestFilter }); shadowRT.depthTexture = new THREE.DepthTexture(SM, SM, THREE.FloatType); shadowRT.depthTexture.minFilter = shadowRT.depthTexture.magFilter = THREE.NearestFilter
const FULL = 'out vec2 v;void main(){v=uv;gl_Position=vec4(position.xy,0.,1.);}', quad = o => new FullScreenQuad(new THREE.ShaderMaterial({ glslVersion: THREE.GLSL3, vertexShader: FULL, depthTest: false, depthWrite: false, ...o }))

const CU = { t0: { value: gbuf.textures[0] }, t1: { value: gbuf.textures[1] }, t2: { value: gbuf.textures[2] }, PX: U.PX, T: U.T, res: { value: new THREE.Vector2(W, H) }, mode: { value: 0 }, imp: { value: 0 }, wh: { value: 0 }, fog: { value: new THREE.Vector4(.8, .85, .98, 900) }, foc: { value: new THREE.Vector2(.5, .5) }, seed: { value: 0 }, pr: { value: 1000 }, ja: { value: 0 }, aoK: { value: 1 }, paper: { value: new THREE.Vector3(...(cfg.paper || [.965, .955, .930])) }, pencilC: { value: new THREE.Vector3(...(cfg.pencil || [.105, .100, .125])) }, inkC: { value: new THREE.Vector3(...(cfg.ink || [.075, .045, .115])) } }
const comp = quad({ uniforms: CU, fragmentShader: /* glsl */`
precision highp float;precision highp int;in vec2 v;out vec4 o;uniform sampler2D t0,t1,t2;uniform float PX,T,mode,imp,seed,wh,pr,ja,aoK;uniform vec2 res,foc;uniform vec4 fog;uniform vec3 paper,pencilC,inkC;
${COMMON}
float hh(ivec2 p){return texelFetch(t0,clamp(p,ivec2(0),ivec2(res)-1),0).a;}
void main(){
  ivec2 ip=ivec2(gl_FragCoord.xy);vec4 A=texelFetch(t0,ip,0),B=texelFetch(t1,ip,0),C=texelFetch(t2,ip,0);bool bg=C.z<.5;float z=C.w,dye=B.y,own=B.w;vec2 pp=gl_FragCoord.xy/PX;
  // 颜料浮雕：高度差打一束左上侧光
  int k=max(1,int(round(1.25*PX))),k2=max(1,int(round(3.*PX)));
  vec2 g=vec2(hh(ip+ivec2(k,0))-hh(ip-ivec2(k,0)),hh(ip+ivec2(0,k))-hh(ip-ivec2(0,k)))+.5*vec2(hh(ip+ivec2(k2,0))-hh(ip-ivec2(k2,0)),hh(ip+ivec2(0,k2))-hh(ip-ivec2(0,k2)));
  vec3 n=normalize(vec3(-g*1.45,1.));float li=dot(n,normalize(vec3(-.52,.62,.58))),sp=pow(max(dot(n,normalize(vec3(-.36,.46,.81))),0.),26.);
  vec3 paint=A.rgb*(.60+.70*li)+vec3(1.,.96,.88)*sp*.20*S(.25,.9,dot(A.rgb,vec3(.33)));
  // 角落压暗（屏幕空间遮蔽）
  float ao=1.;vec3 nc=vec3(C.xy,sqrt(max(0.,1.-dot(C.xy,C.xy)))),P0=vec3((gl_FragCoord.xy-res*.5)/pr,-1.)*z;
  if(!bg&&aoK>0.){float s0=0.,rot=h21(gl_FragCoord.xy+ja*17.3)*6.2832;
    for(int i=0;i<9;i++){float a=rot+float(i)*2.39996,rr=(6.+58.*pow((float(i)+.5)/9.,1.2))*PX;ivec2 p=clamp(ip+ivec2(vec2(cos(a),sin(a))*rr),ivec2(0),ivec2(res)-1);vec4 q=texelFetch(t2,p,0);if(q.z<.5)continue;
      vec3 d=vec3((vec2(p)+.5-res*.5)/pr,-1.)*q.w-P0;float l=length(d)+1e-6,R0=.075*z;s0+=max(0.,dot(d,nc)/l-.10)*S(R0*1.6,R0*.3,l);}
    ao=clamp(1.-s0/9.*2.1*aoK,0.,1.);}
  paint*=mix(vec3(.40,.30,.66),vec3(1.),ao);
  // 轮廓线：周围 3 圈 × 8 个点，物体编号、深度、法线有突变就画
  float e=0.,hg=max(B.z-1.,0.),wob=n2(pp*.021+7.)*.7+n2(pp*.07)*.6,Rm=5.2*PX;
  for(int j=0;j<3;j++){float rr=(float(j)+1.)/3.*Rm;for(int i=0;i<8;i++){float a=(float(i)+float(j)*.5)*.785398;ivec2 p=ip+ivec2(round(vec2(cos(a),sin(a))*rr));
    if(p.x<0||p.y<0||p.x>=int(res.x)||p.y>=int(res.y))continue;vec4 s=texelFetch(t2,p,0);bool sb=s.z<.5;if(bg&&sb)continue;
    float zn=max(bg?s.w:sb?z:min(z,s.w),1e-3),rel=abs(z-s.w)/zn,Wd=2.7*PX*clamp(pow(10./zn,.45),.30,1.9)*(.35+wob),lim=0.;
    if(bg!=sb)lim=1.;else if(abs(s.z-C.z)>.02&&rel>.004)lim=mix(.45,1.,S(.01,.12,rel));else if(rel>.09)lim=S(.09,.22,rel)*.85;
    else if(j==0){vec3 ns=vec3(s.xy,sqrt(max(0.,1.-dot(s.xy,s.xy))));float dd=dot(ns,nc);if(dd<.72)lim=.34;
      if(hg>0.){lim=max(lim,hg*S(.86,.55,dd)*.8);vec3 d=vec3((vec2(p)+.5-res*.5)/pr,-1.)*s.w-P0;lim=max(lim,S(.004,.016,abs(dot(d,nc))/z)*S(.12,.35,nc.z));}}
    lim*=min(!sb&&(bg||s.w<z)?texelFetch(t1,p,0).z:B.z,1.);if(lim>.01)e=max(e,clamp((Wd*lim+.35*PX-rr)/(Rm/3.)+.65,0.,1.));}}
  // 纸和铅笔
  float fib=n2(pp*vec2(.55,.10))*.5+n2(pp.yx*vec2(.50,.09)+9.)*.5,tooth=n2(pp*.62);vec3 pap=paper*(.975+.05*(fib-.5)+.035*(tooth-.5));
  float sk=clamp(B.x+(li-.60)*.42,0.,1.)*mix(.50,1.,ao);sk=mix(sk,1.,S(.35,.75,tooth)*(1.-B.x)*.34);vec3 pen=mix(mix(pencilC,pap,sk),pencilC*.7,e*(.80+.20*S(.30,.55,tooth))*.96);
  float far=bg?0.:S(fog.w*.35,fog.w,z);pen=mix(pen,pap*.985,max(far*.75,wh*.94));
  // 颜料
  vec3 pc=mix(paint,inkC,e*(.90-.35*far)*(.80+.20*S(.2,.5,n2(pp*.35))));pc=mix(pc,fog.rgb*(.8+.35*li),far*.62);
  float D=clamp(max(dye,own),0.,1.);if(mode>1.5)D=own;else if(mode>.5)D=1.;D=mix(D,own,wh);vec3 col=mix(pen,pc,D);
  // 重击那一帧：黑底白刻线
  if(imp>0.){vec2 d=(v-foc)*vec2(res.x/res.y,1.);float a=atan(d.y,d.x+1e-5),r=length(d),L=n2(vec2(a*26.,seed))*.65+n2(vec2(a*90.,seed+3.))*.35,ray=S(.60,.66,L+.10*S(0.,.8,r))*S(.10,.34,r+.25*(L-.5)),lum=dot(pen,vec3(.33));
    vec3 neg=mix(vec3(.05,.02,.09),vec3(1.,.97,.90),clamp((1.-lum)*1.5+e*1.2,0.,1.)*.9);neg=mix(mix(neg,vec3(1.,.97,.90),ray),pc,own);col=mix(col,neg,imp);}
  o=vec4(max(col,0.),1.);}` })
const addPass = quad({ uniforms: { t: { value: one.texture }, k: { value: 1 } }, fragmentShader: 'precision highp float;in vec2 v;out vec4 o;uniform sampler2D t;uniform float k;void main(){vec3 c=texelFetch(t,ivec2(gl_FragCoord.xy),0).rgb;o=vec4(c*c*k,k);}', blending: THREE.CustomBlending, blendSrc: THREE.OneFactor, blendDst: THREE.OneFactor, transparent: true })
// 出图：广角边缘的放射拖影、一点锐化、暗角
const OU = { t: { value: acc.texture }, res: CU.res, rb: { value: 0 }, foc: CU.foc, PX: U.PX, vig: { value: cfg.vignette ?? .22 }, sat: { value: cfg.saturation ?? 1.10 } }
const outPass = quad({ uniforms: OU, fragmentShader: /* glsl */`precision highp float;in vec2 v;out vec4 o;uniform sampler2D t;uniform vec2 res,foc;uniform float rb,PX,vig,sat;
vec3 g(vec2 p){return texture(t,clamp(p,.5/res,1.-.5/res)).rgb;}float h(vec2 p){vec3 q=fract(vec3(p.xyx)*.1031);q+=dot(q,q.yzx+33.33);return fract((q.x+q.y)*q.z);}
void main(){vec2 d=v-foc;float r=length(d*vec2(min(res.x/res.y,1.),min(res.y/res.x,1.))*1.25),a=rb*smoothstep(.28,1.05,r);vec3 c;
  if(a<.002){c=g(v);vec2 px=PX/res;vec3 b=(g(v+vec2(px.x,0.))+g(v-vec2(px.x,0.))+g(v+vec2(0.,px.y))+g(v-vec2(0.,px.y)))*.25;c=max(c+(c-b)*.35,0.);}
  else{c=vec3(0.);float j=h(gl_FragCoord.xy)-.5;for(int i=0;i<24;i++)c+=g(foc+d*(1.+((float(i)+.5+j)/24.-.5)*a));c/=24.;}
  c=sqrt(clamp(c,0.,1.2));c*=1.-vig*smoothstep(.45,1.15,r);o=vec4(clamp(mix(vec3(dot(c,vec3(.3,.59,.11))),c,sat),0.,1.),1.);}` })

const halton = (i, b) => { let f = 1, r = 0; while (i > 0) { f /= b; r += f * (i % b); i = Math.floor(i / b) } return r }
// 镜头表里的视角是画面长边的角度；three.js 要的是竖直方向的
const vfov = f => W > H ? 2 * Math.atan(Math.tan(f * Math.PI / 360) * H / W) * 180 / Math.PI : f
function setCam(c) {
  cam.position.set(...c.p); cam.fov = vfov(Math.min(Math.max(c.fov, 4), 150)); const f = new THREE.Vector3(...c.t).sub(cam.position).normalize(), up = new THREE.Vector3(...(c.up || [0, 1, 0]))
  up.applyAxisAngle(f, c.roll || 0); cam.up.copy(up); cam.lookAt(...c.t); cam.updateMatrixWorld()
}
function castShadow(focus, r) {
  sunCam.position.copy(focus).addScaledVector(U.sunDir.value, 120); sunCam.lookAt(focus); sunCam.left = sunCam.bottom = -r; sunCam.right = sunCam.top = r; sunCam.updateProjectionMatrix(); sunCam.updateMatrixWorld(); U.mShadow.value.multiplyMatrices(sunCam.projectionMatrix, sunCam.matrixWorldInverse)
  const vis = world.meshes.map(m => m.visible); world.meshes.forEach(m => { m.material = m.userData.mats[1]; if (!m.userData.shadow) m.visible = false })
  U.tShadow.value = null; renderer.setRenderTarget(shadowRT); renderer.clear(); renderer.render(scene, sunCam); world.meshes.forEach((m, i) => { m.material = m.userData.mats[0]; m.visible = vis[i] }); U.tShadow.value = shadowRT.depthTexture
}
/** 画一帧。N 次采样；o.mode 0 正常 1 全颜料 2 全铅笔；o.half 0..1 半染色分界 */
function frame(t, N, o = {}) {
  const c0 = o.cam || world.camera(t), sh = (o.shutter ?? c0.shutter ?? .30) / FPS
  renderer.setRenderTarget(acc); renderer.setClearColor(0, 0); renderer.clear(); CU.mode.value = o.mode || 0; U.uSplit.value = o.half || 0; let env
  for (let j = 0; j < N; j++) {
    const tj = t + ((j + .5) / N - .5) * sh; if (j === 0 || sh > 0) env = studio ? { dye: [], fx: { imp: 0, blur: 0, white: 0 }, shadow: o.shadow || {} } : world.update(tj)
    for (const m of world.meshes) m.visible = m.userData.on
    setCam(o.cam || world.camera(tj))
    if (j === 0 || (sh > 0 && j % 4 === 0)) { const d = cam.getWorldDirection(new THREE.Vector3()), s = env.shadow; castShadow(s.focus ? new THREE.Vector3(...s.focus) : cam.position.clone().addScaledVector(d, 26).setY(Math.max(2, cam.position.y + d.y * 26)), s.radius || 40) }
    if (j === 0) {
      const { fx } = env, p = new THREE.Vector3(...(fx.focus || c0.t)).project(cam); CU.foc.value.set(p.x * .5 + .5, p.y * .5 + .5).clampScalar(.15, .85)
      CU.imp.value = o.half ? 0 : fx.imp; CU.wh.value = fx.white; OU.rb.value = fx.blur; CU.seed.value = Math.floor(t * FPS) * 1.7; CU.fog.value.set(...(fx.fog || [.8, .85, .98, 900]))
    }
    cam.setViewOffset(W, H, halton(j + 1, 2) - .5, halton(j + 1, 3) - .5, W, H); cam.updateProjectionMatrix(); U.camP.value.copy(cam.position); U.uVP.value.multiplyMatrices(cam.projectionMatrix, cam.matrixWorldInverse); CU.pr.value = H / 2 / Math.tan(cam.fov * Math.PI / 360); CU.ja.value = j
    const E = env.dye; if (E.length > NE) throw new Error(`${t.toFixed(2)} 秒同时有 ${E.length} 条染色事件，最多 ${NE} 条：把已经铺满的去掉`)
    U.nE.value = E.length; E.forEach((e, i) => { U.eO.value[i].set(...e.o, e.R); U.eK.value[i].set(e.to, e.sky, e.A, e.lift) })
    renderer.setRenderTarget(gbuf); renderer.setClearColor(0, 0); renderer.clear(); renderer.render(scene, cam); renderer.setRenderTarget(one); comp.render(renderer); addPass.material.uniforms.k.value = 1 / N; renderer.setRenderTarget(acc); addPass.render(renderer)
  }
  cam.clearViewOffset(); cam.updateProjectionMatrix(); renderer.setRenderTarget(null); outPass.render(renderer)
}

// ---------- 给 tools/ 里的脚本用 ----------
const cv = document.createElement('canvas'); cv.width = W; cv.height = H; document.body.appendChild(cv); const ctx = cv.getContext('2d', { willReadFrequently: true })
// 显存不够时浏览器会丢掉画布，之后全是黑的还不报错。发现就停，让外面的脚本重试
let lost = false; renderer.domElement.addEventListener('webglcontextlost', () => { lost = true })
const alive = () => { if (lost || renderer.getContext().isContextLost()) throw new Error('显存不够，画布丢了') }
const okBlack = t => (cfg.allowBlack || []).some(([a, b]) => t >= a && t <= b)
function notBlack(d, t) { let m = 0; for (let i = 0; i < d.length; i += 4 * 977) m = Math.max(m, d[i], d[i + 1], d[i + 2]); if (m < 10 && !okBlack(t)) throw new Error(`${t.toFixed(3)} 秒整帧全黑（真要黑场就写进 project.js 的 allowBlack）`) }
const grab = () => { ctx.drawImage(renderer.domElement, 0, 0); return ctx.getImageData(0, 0, W, H).data }
window.still = async (t, N, name, o = {}) => {
  if (studio) { const h = await world.show(o.model, o.look), lo = h.lo, hi = h.hi, c = lo.map((v, i) => (v + hi[i]) / 2), r = Math.max(.01, Math.hypot(...hi.map((v, i) => v - lo[i])) / 2), a = o.turn ?? .6, e = o.tilt ?? .32, d = r / Math.sin((o.fov || 40) * Math.PI / 360) / (o.zoom || 1); o = { ...o, shutter: 0, shadow: { focus: c, radius: r * 1.4 }, cam: { p: [c[0] + d * Math.sin(a) * Math.cos(e), c[1] + d * Math.sin(e), c[2] + d * Math.cos(a) * Math.cos(e)], t: c, fov: o.fov || 40 } } }
  frame(t, N, o); alive(); notBlack(grab(), t); const b = await new Promise(r => cv.toBlob(r, name.endsWith('png') ? 'image/png' : 'image/jpeg', .94)), r = await fetch('/still/' + encodeURIComponent(name), { method: 'POST', body: b }); if (!r.ok) throw new Error('静帧没存上')
}
window.range = async (a, b, N, o = {}) => {
  let last = Promise.resolve()
  for (let i = a; i < b; i++) { frame(i / FPS, N, o); alive(); const d = grab(); notBlack(d, i / FPS); await last; last = fetch('/frame/' + i, { method: 'POST', body: d.buffer }).then(r => { if (!r.ok) throw new Error('帧没送到') }) }
  await last
}
window.info = { W, H, FPS, FRAMES }; window.ready = true
