// 首页首屏的三维场景：一块程序生成的虚拟辖区（不对应任何真实地区，地形、海岸、边界、城镇全部由固定种子的噪声算出）。
// 场景顺序与 app.js 的 window.atlas.k 对应：0 总览、1 监测、2 预报、3 溯源、4 评估；window.atlas.t 是当前场景内的进度。
// 画法：地形、海面、夜间灯火、辖区边界、排放网格、模式网格都画在同一个地形着色器里（贴着地形，不会穿插）；
//       云、气象流场、输送箭头、监测设备是叠在上面的独立对象；最后过一遍辉光。
// three.js 及后期处理从 CDN 加载（见 build.py 里的 importmap）；加载失败时首屏只剩深色底和文字，功能不受影响。
const host = document.querySelector('.atlas');
if (host) boot();

async function boot() {
  let THREE, pp = null;
  try { THREE = await import('three'); } catch (e) { host.classList.add('nogl'); console.warn('atlas: three.js 未加载', e); return; }
  try {
    const [a, b, c, d] = await Promise.all([
      import('three/addons/postprocessing/EffectComposer.js'), import('three/addons/postprocessing/RenderPass.js'),
      import('three/addons/postprocessing/UnrealBloomPass.js'), import('three/addons/postprocessing/OutputPass.js')]);
    pp = { EffectComposer: a.EffectComposer, RenderPass: b.RenderPass, UnrealBloomPass: c.UnrealBloomPass, OutputPass: d.OutputPass };
  } catch (e) { console.warn('atlas: 后期处理未加载，按无辉光渲染', e); }
  try { run(THREE, pp); } catch (e) { host.classList.add('nogl'); console.warn('atlas:', e); }
}

function run(THREE, pp) {
  const canvas = host.querySelector('.at-gl'), stage = host.querySelector('.at-stage'), labelBox = host.querySelector('.at-labels');
  const reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
  const small = matchMedia('(max-width: 900px)').matches;
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: !pp, powerPreference: 'high-performance' });
  let pr = Math.min(window.devicePixelRatio || 1, small ? 1.25 : 1.5);
  renderer.setPixelRatio(pr);
  renderer.setClearColor('#02060e');
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(30, 1, 2, 4000);

  // ---------- 随机数与噪声（固定种子，每次打开都是同一块辖区） ----------
  let seed = 73591;
  const rnd = () => { seed |= 0; seed = seed + 0x6D2B79F5 | 0; let t = Math.imul(seed ^ seed >>> 15, 1 | seed); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  const gauss = () => Math.sqrt(-2 * Math.log(rnd() + 1e-9)) * Math.cos(2 * Math.PI * rnd());
  const perm = new Uint8Array(512);
  { const p = Array.from({ length: 256 }, (_, i) => i); for (let i = 255; i > 0; i--) { const j = Math.floor(rnd() * (i + 1)); [p[i], p[j]] = [p[j], p[i]]; } for (let i = 0; i < 512; i++) perm[i] = p[i & 255]; }
  const GX = [1, -1, 1, -1, 1, -1, 0, 0], GY = [1, 1, -1, -1, 0, 0, 1, -1];
  // 二维梯度噪声，约 [-1,1]；per 不为 0 时按该周期平铺
  function pn(x, y, per = 0) {
    let xi = Math.floor(x), yi = Math.floor(y); const xf = x - xi, yf = y - yi;
    let x1 = xi + 1, y1 = yi + 1;
    if (per) { xi = ((xi % per) + per) % per; yi = ((yi % per) + per) % per; x1 = ((x1 % per) + per) % per; y1 = ((y1 % per) + per) % per; }
    xi &= 255; yi &= 255; x1 &= 255; y1 &= 255;
    const u = xf * xf * xf * (xf * (xf * 6 - 15) + 10), v = yf * yf * yf * (yf * (yf * 6 - 15) + 10);
    const g = (ix, iy, dx, dy) => { const h = perm[perm[ix] + iy] & 7; return GX[h] * dx + GY[h] * dy; };
    const a = g(xi, yi, xf, yf), b = g(x1, yi, xf - 1, yf), c = g(xi, y1, xf, yf - 1), d = g(x1, y1, xf - 1, yf - 1);
    return (a + (b - a) * u + (c - a) * v + (a - b - c + d) * u * v) * 1.2;
  }
  const fbm = (x, y, o = 4) => { let s = 0, a = 0.5, f = 1; for (let i = 0; i < o; i++) { s += a * pn(x * f, y * f); f *= 2.03; a *= 0.5; } return s; };
  // 脊状多重分形：山脊尖、沟谷呈树枝状，比普通噪声更像被侵蚀过的地形
  const ridged = (x, y, o = 6) => { let s = 0, a = 0.5, f = 1, w = 1; for (let i = 0; i < o; i++) { let n = 1 - Math.abs(pn(x * f, y * f)); n *= n * w; w = Math.min(1, n * 2.2); s += n * a; f *= 2.07; a *= 0.5; } return s; };
  const clamp = (v, a = 0, b = 1) => v < a ? a : v > b ? b : v;
  const sstep = (x, a, b) => { const t = clamp((x - a) / (b - a)); return t * t * (3 - 2 * t); };
  const ease = t => 1 - Math.pow(1 - clamp(t), 3);

  // ---------- 地形：西北多山，中部河谷盆地，东南临海，近岸有岛（x 向东，z 向南） ----------
  function rawHeight(x, z) {
    const wx = x + 22 * fbm(x * 0.006 + 3.7, z * 0.006 + 1.3, 3), wz = z + 22 * fbm(x * 0.006 - 8.1, z * 0.006 + 5.9, 3);
    let s = (40 + 34 * fbm(wx * 0.009 + 1.7, wz * 0.009 - 4.2, 4) - (0.82 * wx + 0.42 * wz)) / 30;   // 大于 0 是陆地
    s += 0.55 * fbm(x * 0.045 + 9, z * 0.045 + 2, 4);                                              // 曲折海岸与近岸岛屿
    s = Math.max(s, 1.1 - Math.hypot(x - 215, z - 165) / 50 + 0.5 * fbm(x * 0.03, z * 0.03 + 7, 4));   // 远处另一块陆地
    const land = sstep(s, -0.06, 0.2), inland = sstep(s, 0.25, 3.4);
    const basin = Math.exp(-(x * x + z * z) / (2 * 28 * 28));
    const amp = (0.24 + 0.76 * inland) * (1 - 0.74 * basin);
    const hl = 0.5 + 2.4 * sstep(s, 0, 0.9) + ridged(wx * 0.015 + 2.2, wz * 0.015 + 6.1) * 40 * amp + (fbm(x * 0.035, z * 0.035, 4) + 0.5) * 2.6 * (0.3 + inland);
    const hs = -0.8 - 6.5 * sstep(-s, 0, 1.3);
    return land * hl + (1 - land) * hs;
  }
  const IN = 104, OUT = 380;                          // 内层（精细）、外层（粗）高度图各自覆盖的半径
  const NI = small ? 384 : 640, NO = small ? 256 : 400;
  const bake = (ext, n) => { const a = new Float32Array(n * n); for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) a[j * n + i] = rawHeight(-ext + 2 * ext * (i + 0.5) / n, -ext + 2 * ext * (j + 0.5) / n); return a; };
  const hIn = bake(IN, NI), hOut = bake(OUT, NO);
  function bilinear(a, n, ext, x, z) {
    const fx = clamp((x + ext) / (2 * ext) * n - 0.5, 0, n - 1.001), fz = clamp((z + ext) / (2 * ext) * n - 0.5, 0, n - 1.001);
    const i = Math.floor(fx), j = Math.floor(fz), u = fx - i, v = fz - j, k = j * n + i;
    return a[k] + (a[k + 1] - a[k]) * u + (a[k + n] - a[k]) * v + (a[k] - a[k + 1] - a[k + n] + a[k + n + 1]) * u * v;
  }
  function hAt(x, z) {
    const w = sstep(Math.max(Math.abs(x), Math.abs(z)), IN * 0.84, IN * 0.97);
    if (w >= 1) return bilinear(hOut, NO, OUT, x, z);
    const a = bilinear(hIn, NI, IN, x, z);
    return w <= 0 ? a : a + (bilinear(hOut, NO, OUT, x, z) - a) * w;
  }
  const D0 = 110, CURV = 0.0016;                      // 辖区以外地面按“地球曲率”下沉，远处出现弧形地平线
  const drop = (x, z) => { const d = Math.hypot(x, z) - D0; return d > 0 ? CURV * d * d : 0; };
  const ground = (x, z) => Math.max(0, hAt(x, z));
  const gy = (x, z, off = 0) => ground(x, z) + off - drop(x, z);
  // 方框模糊（可重复几遍近似高斯）
  function blur(src, n, r, passes = 2) {
    let a = src; const w = 2 * r + 1, cl = k => k < 0 ? 0 : k > n - 1 ? n - 1 : k;
    for (let p = 0; p < passes; p++) {
      const b = new Float32Array(n * n), c = new Float32Array(n * n);
      for (let j = 0; j < n; j++) { let s = 0; const o = j * n; for (let k = -r; k <= r; k++) s += a[o + cl(k)]; for (let i = 0; i < n; i++) { b[o + i] = s / w; s += a[o + cl(i + r + 1)] - a[o + cl(i - r)]; } }
      for (let i = 0; i < n; i++) { let s = 0; for (let k = -r; k <= r; k++) s += b[cl(k) * n + i]; for (let j = 0; j < n; j++) { c[j * n + i] = s / w; s += b[cl(j + r + 1) * n + i] - b[cl(j - r) * n + i]; } }
      a = c;
    }
    return a;
  }
  const heightTex = (h, n, r) => {
    const soft = blur(h, n, r, 2), d = new Uint16Array(n * n * 2);
    for (let k = 0; k < n * n; k++) { d[k * 2] = THREE.DataUtils.toHalfFloat(h[k]); d[k * 2 + 1] = THREE.DataUtils.toHalfFloat(soft[k]); }
    const t = new THREE.DataTexture(d, n, n, THREE.RGFormat, THREE.HalfFloatType);
    t.minFilter = t.magFilter = THREE.LinearFilter; t.needsUpdate = true; return t;
  };
  const tIn = heightTex(hIn, NI, Math.round(NI / 52)), tOut = heightTex(hOut, NO, 2);

  // ---------- 辖区：不规则边界，靠海一侧沿海岸线收进；内部按城镇分成几个区县 ----------
  const NA = 720, rAt = new Float32Array(NA);
  for (let i = 0; i < NA; i++) {
    const a = i / NA * Math.PI * 2, ca = Math.cos(a), sa = Math.sin(a);
    let r = 51 + 12 * fbm(ca * 1.3 + 11, sa * 1.3 + 11, 3) + 6.5 * fbm(ca * 4 + 3, sa * 4 + 7, 3) + 3.4 * fbm(ca * 11, sa * 11 + 2, 2) + 1.7 * fbm(ca * 31 + 5, sa * 31, 2);
    while (r > 14 && hAt(ca * r, sa * r) < 0.5) r -= 0.4;
    rAt[i] = r;
  }
  const rOf = (x, z) => { let a = Math.atan2(z, x); if (a < 0) a += Math.PI * 2; const f = a / (Math.PI * 2) * NA, i = Math.floor(f) % NA; return rAt[i] + (rAt[(i + 1) % NA] - rAt[i]) * (f - Math.floor(f)); };
  const inRegion = (x, z, m = 0) => Math.hypot(x, z) < rOf(x, z) - m;
  const settle = (x, z, m = 3) => { for (let s = 0; s < 40 && !(inRegion(x, z, m) && hAt(x, z) > 0.6); s++) { x *= 0.92; z *= 0.92; } return [x, z]; };
  const cities = [[8, 7, 1], [-25, -14, 0.6], [21, -23, 0.55], [-13, 27, 0.5], [31, 15, 0.5], [-36, 9, 0.4]].map(([x, z, w]) => { [x, z] = settle(x, z, 6); return { x, z, w }; });
  const hot = [[-29, 14], [25, -7]].map(([x, z]) => { [x, z] = settle(x, z, 5); return { x, z }; });

  const MB = 80, MN = small ? 512 : 1024;             // 边界贴图覆盖 ±MB
  const mpos = i => -MB + 2 * MB * (i + 0.5) / MN;
  const maskTex = (() => {
    const inside = new Float32Array(MN * MN), ids = new Uint8Array(MN * MN), eo = new Float32Array(MN * MN), ed = new Float32Array(MN * MN);
    for (let j = 0; j < MN; j++) for (let i = 0; i < MN; i++) {
      const x = mpos(i), z = mpos(j);
      if (!inRegion(x, z)) continue;
      const wx = x + 7 * fbm(x * 0.05 + 1, z * 0.05 + 2, 3), wz = z + 7 * fbm(x * 0.05 + 7, z * 0.05 - 3, 3);
      let best = 1e9, id = 0;
      cities.forEach((c, n) => { const d = (wx - c.x) ** 2 + (wz - c.z) ** 2; if (d < best) { best = d; id = n; } });
      inside[j * MN + i] = 1; ids[j * MN + i] = id + 1;
    }
    for (let j = 0; j < MN - 1; j++) for (let i = 0; i < MN - 1; i++) {
      const k = j * MN + i;
      for (const q of [k + 1, k + MN]) {
        if (inside[k] !== inside[q]) eo[k] = eo[q] = 1;
        else if (inside[k] && ids[k] !== ids[q]) ed[k] = ed[q] = 1;
      }
    }
    const f = MN / 1024, line = blur(eo, MN, 1, 2), halo = blur(eo, MN, Math.max(2, Math.round(9 * f)), 3), dl = blur(ed, MN, 1, 2), ia = blur(inside, MN, 1, 1);
    const d = new Uint8Array(MN * MN * 4);
    for (let k = 0; k < MN * MN; k++) { d[k * 4] = ia[k] * 255; d[k * 4 + 1] = clamp(halo[k] * 9) * 255; d[k * 4 + 2] = clamp(dl[k] * 2.6) * 255; d[k * 4 + 3] = clamp(line[k] * 3.2) * 255; }
    const t = new THREE.DataTexture(d, MN, MN, THREE.RGBAFormat);
    t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.anisotropy = 4; t.needsUpdate = true; return t;
  })();

  // ---------- 排放网格：每格一个强度（R）、措施落实后的削减比例（G）、闪烁相位（B） ----------
  const EN = 72, CELL = 2 * MB / EN, spikes = [];
  const emisTex = (() => {
    const e = new Float32Array(EN * EN); let mx = 0;
    for (let j = 0; j < EN; j++) for (let i = 0; i < EN; i++) {
      const x = -MB + (i + 0.5) * CELL, z = -MB + (j + 0.5) * CELL;
      if (!inRegion(x, z) || hAt(x, z) < 0.3) continue;
      let v = 0.07 + 0.09 * fbm(x * 0.07 + 5, z * 0.07, 3) + 0.34 * Math.exp(-((x - 20) ** 2 / (2 * 26 ** 2) + (z - 6) ** 2 / (2 * 34 ** 2)));
      for (const c of cities) v += 0.62 * c.w * Math.exp(-((x - c.x) ** 2 + (z - c.z) ** 2) / (2 * (3.5 + 7 * c.w) ** 2));
      for (const h of hot) v += 0.9 * Math.exp(-((x - h.x) ** 2 + (z - h.z) ** 2) / (2 * 3.6 ** 2));
      v *= (0.62 + 0.76 * rnd()) * (1 - 0.6 * sstep(hAt(x, z), 8, 22));
      e[j * EN + i] = Math.max(0.02, v); mx = Math.max(mx, v);
    }
    const d = new Uint8Array(EN * EN * 4);
    for (let k = 0; k < EN * EN; k++) {
      const v = e[k] ? Math.pow(Math.min(1, e[k] / (mx * 0.9)), 0.95) : 0, cut = clamp(0.1 + 0.5 * v);
      d[k * 4] = v * 255; d[k * 4 + 1] = cut * 255; d[k * 4 + 2] = rnd() * 255; d[k * 4 + 3] = 255;
      if (v > 0.74) { const x = -MB + (k % EN + 0.5) * CELL, z = -MB + (Math.floor(k / EN) + 0.5) * CELL; spikes.push({ x, z, v, cut }); }
    }
    const t = new THREE.DataTexture(d, EN, EN, THREE.RGBAFormat); t.minFilter = t.magFilter = THREE.NearestFilter; t.needsUpdate = true; return t;
  })();

  // ---------- 夜间灯火：城镇、沿路的灯带，画在一张画布上交给地形着色器 ----------
  const LE = 230, LN = small ? 1024 : 2048, towns = [];
  const lightTex = (() => {
    const c = document.createElement('canvas'); c.width = c.height = LN;
    const g = c.getContext('2d'), px = v => (v + LE) / (2 * LE) * LN, u = LN / (2 * LE);
    g.fillStyle = '#000'; g.fillRect(0, 0, LN, LN); g.globalCompositeOperation = 'lighter';
    const ok = (x, z) => { const h = hAt(x, z); return h > 0.35 && h < 15; };
    const dot = (x, z, r, a) => { if (!ok(x, z)) return; g.fillStyle = `rgba(255,255,255,${a})`; g.beginPath(); g.arc(px(x), px(z), r, 0, 6.3); g.fill(); };
    const glow = (x, z, r, a) => { const gr = g.createRadialGradient(px(x), px(z), 0, px(x), px(z), r * u); gr.addColorStop(0, `rgba(255,255,255,${a})`); gr.addColorStop(1, 'rgba(255,255,255,0)'); g.fillStyle = gr; g.fillRect(px(x) - r * u, px(z) - r * u, 2 * r * u, 2 * r * u); };
    const town = (x, z, w) => {
      const n = Math.round((small ? 260 : 520) * w), sd = 1.6 + 4.2 * w;
      for (let i = 0; i < n; i++) dot(x + gauss() * sd, z + gauss() * sd, (0.45 + rnd() * 0.75) * u * 0.34, 0.35 + rnd() * 0.65);
      for (let i = 0; i < n * 0.07; i++) dot(x + gauss() * sd * 0.45, z + gauss() * sd * 0.45, u * 0.36, 1);
      if (ok(x, z)) glow(x, z, 2 + 5 * w, 0.08 + 0.12 * w);
    };
    const road = (a, b, alpha) => {
      const mx = (a.x + b.x) / 2 + gauss() * 5, mz = (a.z + b.z) / 2 + gauss() * 5, n = Math.ceil(Math.hypot(b.x - a.x, b.z - a.z) / 0.9);
      for (let i = 0; i <= n; i++) {
        const t = i / n, x = (1 - t) * (1 - t) * a.x + 2 * t * (1 - t) * mx + t * t * b.x, z = (1 - t) * (1 - t) * a.z + 2 * t * (1 - t) * mz + t * t * b.z;
        dot(x, z, u * 0.22, alpha * (0.5 + 0.5 * rnd()));
        if (rnd() < 0.16) dot(x + gauss() * 0.5, z + gauss() * 0.5, u * 0.36, alpha * 1.6);
      }
    };
    for (let i = 0; i < 400 && towns.length < 64; i++) {
      const x = (rnd() - 0.5) * 2 * (LE - 12), z = (rnd() - 0.5) * 2 * (LE - 12), h = hAt(x, z);
      if (h > 0.6 && h < 9 && !inRegion(x, z, -6)) towns.push({ x, z, w: 0.1 + 0.4 * rnd() * rnd() });
    }
    cities.forEach(c => town(c.x, c.z, c.w));
    towns.forEach(t => town(t.x, t.z, t.w));
    cities.forEach((c, i) => { if (i) road(cities[0], c, 0.55); road(c, cities[(i + 1) % cities.length], 0.3); });
    towns.forEach((t, i) => {
      const near = [...towns, ...cities].filter(o => o !== t).sort((p, q) => Math.hypot(p.x - t.x, p.z - t.z) - Math.hypot(q.x - t.x, q.z - t.z));
      if (near[0] && Math.hypot(near[0].x - t.x, near[0].z - t.z) < 70) road(t, near[0], 0.3);
      if (i % 3 === 0 && near[1]) road(t, near[1], 0.2);
    });
    for (let i = 0; i < (small ? 500 : 1300); i++) { const x = (rnd() - 0.5) * 2 * LE, z = (rnd() - 0.5) * 2 * LE; dot(x, z, u * 0.2, inRegion(x, z) ? 0.6 : 0.4); }
    const t = new THREE.CanvasTexture(c); t.flipY = false; t.colorSpace = THREE.NoColorSpace; t.anisotropy = 4; return t;
  })();

  // ---------- 可平铺的细节噪声（三个通道三套），给地表肌理和云用 ----------
  const noiseTex = (() => {
    const n = 256, d = new Uint8Array(n * n * 4);
    for (let j = 0; j < n; j++) for (let i = 0; i < n; i++) for (let ch = 0; ch < 3; ch++) {
      let s = 0, a = 0.5, f = 8;
      for (let o = 0; o < 5; o++) { s += a * pn(i / n * f + ch * 37.3, j / n * f + ch * 11.7, f); f *= 2; a *= 0.5; }
      d[(j * n + i) * 4 + ch] = clamp(0.5 + s * 0.62) * 255; d[(j * n + i) * 4 + 3] = 255;
    }
    const t = new THREE.DataTexture(d, n, n, THREE.RGBAFormat);
    t.wrapS = t.wrapT = THREE.RepeatWrapping; t.minFilter = THREE.LinearMipmapLinearFilter; t.magFilter = THREE.LinearFilter; t.generateMipmaps = true; t.needsUpdate = true; return t;
  })();

  // ---------- 地形着色器 ----------
  const f1 = v => v.toFixed(4);
  const GL_H = `
    uniform sampler2D tIn, tOut;
    vec2 HH(vec2 p){
      vec2 a = texture2D(tIn, p / ${f1(2 * IN)} + .5).rg, b = texture2D(tOut, p / ${f1(2 * OUT)} + .5).rg;
      return mix(a, b, smoothstep(${f1(IN * 0.84)}, ${f1(IN * 0.97)}, max(abs(p.x), abs(p.y))));
    }
    float dropAt(vec2 p){ float d = max(0., length(p) - ${f1(D0)}); return ${f1(CURV)} * d * d; }`;
  const GL_OUT = `
    #include <tonemapping_fragment>
    #include <colorspace_fragment>`;
  const U = {
    tIn: { value: tIn }, tOut: { value: tOut }, tMask: { value: maskTex }, tLights: { value: lightTex }, tNoise: { value: noiseTex }, tEmis: { value: emisTex },
    uTime: { value: 0 }, uHeat: { value: 0 }, uCut: { value: 0 }, uGrid: { value: 0 }, uScan: { value: 0 }, uDistrict: { value: 0 }, uStag: { value: 0 },
    uSwath: { value: 0 }, uSwathOn: { value: 0 }, uSwDir: { value: new THREE.Vector2(0.6, 0.8) }, uFar: { value: 1 },
  };
  const terrainMat = new THREE.ShaderMaterial({
    uniforms: U,
    vertexShader: `${GL_H}
      varying vec3 vW; varying vec3 vP;
      void main(){
        vec3 p = position; float h = HH(p.xz).r;
        vW = vec3(p.x, h, p.z);
        p.y = max(h, 0.) - dropAt(p.xz); vP = p;
        gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.);
      }`,
    fragmentShader: `${GL_H}
      uniform sampler2D tMask, tLights, tNoise, tEmis;
      uniform float uTime, uHeat, uCut, uGrid, uScan, uDistrict, uStag, uSwath, uSwathOn, uFar;
      uniform vec2 uSwDir;
      varying vec3 vW; varying vec3 vP;
      vec3 ramp(float v){
        vec3 c0 = vec3(.015,.05,.5), c1 = vec3(.0,.4,.95), c2 = vec3(.04,.7,.42), c3 = vec3(.95,.82,.08), c4 = vec3(1.,.36,.03), c5 = vec3(.92,.04,.03);
        v = clamp(v, 0., 1.) * 5.;
        return v < 1. ? mix(c0, c1, v) : v < 2. ? mix(c1, c2, v - 1.) : v < 3. ? mix(c2, c3, v - 2.) : v < 4. ? mix(c3, c4, v - 3.) : mix(c4, c5, v - 4.);
      }
      float gridLine(vec2 p, float s){ vec2 q = abs(fract(p / s - .5) - .5) * s; vec2 w = fwidth(p) * 1.3; return max(1. - smoothstep(0., w.x, q.x), 1. - smoothstep(0., w.y, q.y)); }
      void main(){
        vec2 p = vW.xz; vec2 hh = HH(p); float h = hh.r;
        float e = .45;
        float hx = HH(p + vec2(e, 0.)).r - HH(p - vec2(e, 0.)).r, hz = HH(p + vec2(0., e)).r - HH(p - vec2(0., e)).r;
        vec3 nz = texture2D(tNoise, p * .019).rgb, nz2 = texture2D(tNoise, p * .071 + .37).rgb, nz3 = texture2D(tNoise, p * .23 + .11).rgb;
        float land = smoothstep(-.06, .1, h);
        vec3 n = normalize(vec3(-hx * 2., 2. * e, -hz * 2.));
        float slope = 1. - n.y;
        vec3 nz4 = texture2D(tNoise, p * .61 + .53).rgb;
        n.xz += ((nz2.xy - .5) * .8 + (nz3.xy - .5) * .75 + (nz4.xy - .5) * .5) * land * (.3 + 1.8 * slope);
        n = normalize(n);
        vec3 L = normalize(vec3(-.62, .5, -.42));
        float sh = clamp(dot(n, L), 0., 1.);
        float curv = clamp((h - hh.g) * .16, -.55, .6);

        // 地表：低地深绿、丘陵橄榄、山脊赭石，陡坡偏岩石色；凹处压暗、脊线提亮
        vec3 alb = mix(vec3(.028,.075,.03), vec3(.05,.105,.035), smoothstep(.5, 7., h + (nz.b - .5) * 5.));
        alb = mix(alb, vec3(.11,.12,.05), smoothstep(8., 20., h + (nz2.b - .5) * 9.));
        alb = mix(alb, vec3(.2,.17,.1), smoothstep(20., 36., h + (nz2.r - .5) * 10.));
        alb = mix(alb, vec3(.17,.15,.12), smoothstep(.2, .55, slope) * .6);
        alb *= (.7 + .6 * nz3.g) * (.8 + .4 * nz4.b); alb *= 1. + curv;
        vec3 col = alb * (.22 + 1.75 * sh) + alb * vec3(.2, .34, .7) * (.35 + .4 * n.y);

        // 海面：近岸青绿浅滩，向外变深蓝
        float depth = clamp(-h / 7., 0., 1.);
        vec3 sea = mix(vec3(.012,.2,.24), vec3(.006,.035,.1), smoothstep(.04, .5, depth));
        sea = mix(sea, vec3(.003,.014,.05), smoothstep(.5, 1., depth));
        float wv = texture2D(tNoise, p * .05 + vec2(uTime * .006, uTime * .004)).g * texture2D(tNoise, p * .13 - vec2(uTime * .008, 0.)).r;
        sea += vec3(.02,.06,.1) * smoothstep(.3, .6, wv);
        col = mix(sea, col, land);
        col += vec3(.04,.5,.55) * (1. - smoothstep(0., .5, abs(h - .02))) * .35;

        // 辖区内外：里面保持鲜明，外面压暗偏蓝
        vec2 muv = p / ${f1(2 * MB)} + .5;
        vec4 m = texture2D(tMask, muv) * step(abs(p.x), ${f1(MB)}) * step(abs(p.y), ${f1(MB)});
        float ins = m.r;
        col = mix(col * vec3(.5, .62, .86) * .78, col * 1.55 + alb * vec3(.1,.16,.02), ins);

        // 夜间灯火
        float lit = texture2D(tLights, p / ${f1(2 * LE)} + .5).r * land * step(abs(p.x), ${f1(LE)}) * step(abs(p.y), ${f1(LE)});
        vec3 lights = (vec3(1., .5, .16) * lit * 1.15 + vec3(1., .82, .55) * lit * lit * lit * .8) * mix(.75, 1.15, ins);
        float dim = max(uHeat, uDistrict * .6) * ins;
        col += lights * (1. - .9 * dim);

        // 静稳区：辖区上空的暖色停滞气团
        col += vec3(1., .16, .05) * exp(-dot(p - vec2(2., 3.), p - vec2(2., 3.)) / 1700.) * uStag * (.25 + .5 * nz.r) * (.3 + .7 * ins);

        // 排放网格：贴在地形上的发光像元
        if (uHeat > .001) {
          vec2 g = muv * ${f1(EN)}; vec2 id = floor(g), f = fract(g);
          vec4 E = texture2D(tEmis, (id + .5) / ${f1(EN)});
          float on = step(.004, E.r) * step(abs(p.x), ${f1(MB)}) * step(abs(p.y), ${f1(MB)});
          float ev = E.r * (1. - E.g * uCut);
          ev *= 1. + .14 * sin(uTime * 1.6 + E.b * 6.283) * (1. - uCut);
          vec2 fw = fwidth(g) * 1.2;
          float cellIn = smoothstep(.06 - fw.x, .06 + fw.x, f.x) * smoothstep(.06 - fw.x, .06 + fw.x, 1. - f.x) * smoothstep(.06 - fw.y, .06 + fw.y, f.y) * smoothstep(.06 - fw.y, .06 + fw.y, 1. - f.y);
          vec3 hc = ramp(ev) * (.62 + .7 * smoothstep(.45, 1., ev)) * (.8 + .45 * sh);
          vec3 heat = mix(vec3(.03, .16, .7), hc, cellIn);
          // 评估：每格外框保留措施前的颜色，内芯是措施后的颜色，一眼看出降了多少
          float core = smoothstep(.25 - fw.x, .25 + fw.x, f.x) * smoothstep(.25 - fw.x, .25 + fw.x, 1. - f.x) * smoothstep(.25 - fw.y, .25 + fw.y, f.y) * smoothstep(.25 - fw.y, .25 + fw.y, 1. - f.y);
          vec3 before = ramp(E.r) * (.62 + .7 * smoothstep(.45, 1., E.r)) * (.8 + .45 * sh);
          heat = mix(heat, before, cellIn * (1. - core) * smoothstep(.0, .25, uCut) * smoothstep(.2, .34, E.r));
          col = mix(col, heat, on * uHeat * .93);
        }

        // 模式嵌套网格与滚动扫描
        if (uGrid > .001) {
          float inner = step(abs(p.x), 62.) * step(abs(p.y), 62.);
          float box = (1. - smoothstep(0., fwidth(p.x) * 2.5, abs(max(abs(p.x), abs(p.y)) - 62.)));
          float sy = (p.y - uScan) / 7.; float sc = exp(-sy * sy) * inner;
          float gl = gridLine(p, 15.5) * .13 * (1. - inner) * smoothstep(250., 120., length(p)) + gridLine(p, 3.875) * inner * (.13 + 1.1 * sc) + box * .8;
          col += vec3(.2, .7, 1.) * (gl + sc * .1) * uGrid;
        }

        // 卫星扫描带
        if (uSwathOn > .001) {
          float sd = dot(p, uSwDir) - uSwath, across = abs(dot(p, vec2(-uSwDir.y, uSwDir.x)));
          float band = exp(-sd * sd * 1.6) * .8 + .09 * smoothstep(-16., 0., sd) * step(sd, 0.);
          col += vec3(.25, .75, 1.) * band * step(across, 56.) * uSwathOn;
        }

        // 边界：外圈亮线加光晕，区县界细线
        col += vec3(.55, .9, 1.) * (m.a * 1.05 + m.g * .13) + vec3(.4, .8, 1.) * m.b * (.3 + 1.3 * uDistrict);

        // 远处：大气霾与弧形地平线上的辉光
        float d = length(p); vec3 V = normalize(cameraPosition - vP);
        float k2 = 2. * ${f1(CURV)} * max(0., d - ${f1(D0)});
        vec3 nc = normalize(vec3(k2 * p.x / max(d, 1.), 1., k2 * p.y / max(d, 1.)));
        float fres = pow(1. - clamp(dot(nc, V), 0., 1.), 5.);
        col = mix(col, vec3(.012, .05, .13), smoothstep(105., 300., d) * .94 * uFar);
        col += vec3(.1, .42, 1.) * fres * 2.6 * smoothstep(120., 260., d);
        gl_FragColor = vec4(max(col, 0.), 1.);
        ${GL_OUT}
      }`,
  });
  {
    const half = 400, seg = small ? 170 : 300, g = new THREE.PlaneGeometry(2, 2, seg, seg);
    g.rotateX(-Math.PI / 2);
    const pos = g.attributes.position, w = v => half * (0.28 * v + 0.72 * v * Math.pow(Math.abs(v), 1.3));   // 中间密、四周疏
    for (let k = 0; k < pos.count; k++) pos.setXYZ(k, w(pos.getX(k)), 0, w(pos.getZ(k)));
    const mesh = new THREE.Mesh(g, terrainMat); mesh.frustumCulled = false; scene.add(mesh);
  }
  // 星空与地平线外的夜空
  {
    const sky = new THREE.Mesh(new THREE.SphereGeometry(2600, 32, 20), new THREE.ShaderMaterial({
      side: THREE.BackSide, depthWrite: false,
      vertexShader: 'varying vec3 vD; void main(){ vD = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
      fragmentShader: `varying vec3 vD;
        float hash(vec3 p){ return fract(sin(dot(p, vec3(12.9898, 78.233, 37.719))) * 43758.5453); }
        void main(){
          vec3 d = normalize(vD); vec3 cell = floor(d * 260.);
          float st = step(.9972, hash(cell)) * (.4 + .6 * hash(cell + 3.));
          vec3 col = vec3(.004, .008, .02) + vec3(.7, .82, 1.) * st * .9;
          vec3 sd = normalize(vec3(.42, -.32, -.85)); float s = max(dot(d, sd), 0.);
          col += vec3(.04, .16, .45) * pow(s, 6.) * .4;
          gl_FragColor = vec4(col, 1.);
          ${GL_OUT}
        }`,
    }));
    sky.renderOrder = -10; sky.frustumCulled = false; scene.add(sky);
  }
  scene.add(new THREE.HemisphereLight('#cfe4ff', '#1a2c4a', 1.1));
  const sun = new THREE.DirectionalLight('#ffffff', 1.3); sun.position.set(-120, 150, 80); scene.add(sun);

  // ---------- 分层：每层一个 0..1 的显示量，按场景淡入淡出 ----------
  const layers = {};
  const uni = name => { layers[name] = { cur: 0, tgt: 0, apply: v => { U[name].value = v; } }; };
  function layer(name, ...objs) {
    const mats = [];
    for (const o of objs) {
      scene.add(o); o.visible = false;
      o.traverse(c => { if (c.material) for (const m of [].concat(c.material)) if (!mats.some(x => x.m === m)) { m.transparent = true; mats.push({ m, base: m.uniforms && m.uniforms.uOpacity ? m.uniforms.uOpacity.value : m.opacity }); } });
    }
    return layers[name] = { cur: 0, tgt: 0, objs, apply(v) {
      const on = v > 0.01; objs.forEach(o => { o.visible = on; });
      mats.forEach(({ m, base }) => { if (m.uniforms && m.uniforms.uOpacity) m.uniforms.uOpacity.value = base * v; else m.opacity = base * v; });
    } };
  }
  ['uHeat', 'uGrid', 'uDistrict', 'uSwathOn'].forEach(uni);
  const glow = (color, opacity, extra = {}) => new THREE.MeshBasicMaterial({ color, transparent: true, opacity, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, ...extra });

  // ---------- 云：两层缓慢漂移的云，辖区上空留出晴空 ----------
  const cloudMat = (y, scale, off, op) => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, side: THREE.DoubleSide,
    uniforms: { tNoise: U.tNoise, uTime: U.uTime, uOpacity: { value: op } },
    vertexShader: `${GL_H} varying vec2 vXZ; void main(){ vec3 p = position; vXZ = p.xz; p.y = ${f1(y)} - dropAt(p.xz); gl_Position = projectionMatrix * modelViewMatrix * vec4(p, 1.); }`,
    fragmentShader: `uniform sampler2D tNoise; uniform float uTime, uOpacity; varying vec2 vXZ;
      void main(){
        vec2 q = vXZ * ${f1(scale)} + vec2(${f1(off)}, ${f1(off * 1.7)}) + vec2(uTime * .0016, uTime * .0007);
        float n = texture2D(tNoise, q).r * .56 + texture2D(tNoise, q * 2.3 + .2).g * .29 + texture2D(tNoise, q * 5.1 + .5).b * .15;
        float big = texture2D(tNoise, q * .31 + .7).b;
        float dn = smoothstep(.47, .9, n + (big - .5) * .5);
        float d = length(vXZ - vec2(-4., 0.));
        float a = clamp(dn * smoothstep(62., 150., d) * (1. - smoothstep(300., 390., d)) * uOpacity, 0., 1.);
        vec3 c = mix(vec3(.2, .27, .42), vec3(.62, .7, .86), smoothstep(.55, .95, n + (big - .5) * .4));
        gl_FragColor = vec4(c, a * .62);
        ${GL_OUT}
      }`,
  });
  const cloudGeo = new THREE.PlaneGeometry(800, 800, 48, 48).rotateX(-Math.PI / 2);
  const cloudA = new THREE.Mesh(cloudGeo, cloudMat(36, 0.0021, 0.13, 1));
  cloudA.frustumCulled = false; cloudA.renderOrder = 2;
  layer('cloud', cloudA);

  // ---------- 气象流场：沿风场积分出的流线带，颜色区分天气系统；外加几支大箭头 ----------
  const cw = (cx, cz) => (x, z) => [-(z - cz), x - cx];      // 绕 (cx,cz) 顺时针（反气旋）
  function stream(field, x, z, n, ds) { const pts = []; for (let i = 0; i < n; i++) { pts.push([x, z]); const [u, v] = field(x, z), m = Math.hypot(u, v) || 1; x += u / m * ds; z += v / m * ds; } return pts; }
  const flowMat = (color, rep, speed, op = 1) => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { uTime: U.uTime, uColor: { value: new THREE.Color(color) }, uOpacity: { value: op }, uRep: { value: rep }, uSpeed: { value: speed } },
    vertexShader: 'attribute float aPh; varying vec2 vUv; varying float vPh; void main(){ vUv = uv; vPh = aPh; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `uniform float uTime, uOpacity, uRep, uSpeed; uniform vec3 uColor; varying vec2 vUv; varying float vPh;
      void main(){
        float f = fract(vUv.x * uRep - uTime * uSpeed + vPh);
        float c = pow(f, 1.7);                                               // 拖尾渐亮
        float wd = f < .8 ? mix(.22, .42, f / .8) : f < .86 ? 1. : (1. - f) / .14;   // 细尾、头部展开成箭头再收尖
        c *= 1. - smoothstep(wd - .12, wd + .04, abs(vUv.y));
        // 开了多重采样后，细带边缘的插值会外推出界，这里都钳住，否则会冒出极亮的像素
        float a = clamp(c * pow(max(sin(3.14159 * clamp(vUv.x, 0., 1.)), 0.), .7) * uOpacity, 0., 1.);
        gl_FragColor = vec4(mix(uColor, vec3(1.), smoothstep(.75, 1., f) * .45) * a * 2., a);
        ${GL_OUT}
      }`,
  });
  function ribbons(lines, width, lift) {
    const pos = [], uv = [], ph = [], idx = [];
    for (const pts of lines) {
      const base = pos.length / 3, phase = rnd(), n = pts.length;
      for (let i = 0; i < n; i++) {
        const a = pts[Math.max(0, i - 1)], b = pts[Math.min(n - 1, i + 1)], tx = b[0] - a[0], tz = b[1] - a[1], m = Math.hypot(tx, tz) || 1;
        const sx = -tz / m * width, sz = tx / m * width, [x, z] = pts[i], y = gy(x, z, lift);
        pos.push(x + sx, y, z + sz, x - sx, y, z - sz); uv.push(i / (n - 1), 1, i / (n - 1), -1); ph.push(phase, phase);
        if (i) idx.push(base + i * 2 - 2, base + i * 2 - 1, base + i * 2, base + i * 2 - 1, base + i * 2 + 1, base + i * 2);
      }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setAttribute('aPh', new THREE.Float32BufferAttribute(ph, 1));
    g.setIndex(idx); return g;
  }
  // 大箭头：沿一条三维路径的宽带，末端是箭头
  const arrowMat = (color, op = 1) => new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, depthTest: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
    uniforms: { uTime: U.uTime, uColor: { value: new THREE.Color(color) }, uOpacity: { value: op } },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `uniform float uTime, uOpacity; uniform vec3 uColor; varying vec2 vUv;
      void main(){
        float body = smoothstep(0., .5, vUv.x), rim = smoothstep(.45, 1., abs(vUv.y));
        float st = .5 + .5 * sin((vUv.x * 5. - uTime * 1.1) * 6.283);
        float a = clamp(body * body * (.45 + .25 * st) * (1. - smoothstep(.35, 1., abs(vUv.y))) * uOpacity, 0., 1.);
        gl_FragColor = vec4(mix(uColor, vec3(1.), st * .1) * a * 1.5, a);
        ${GL_OUT}
      }`,
  });
  function arrows(paths, W) {
    const pos = [], uv = [], idx = [], up = new THREE.Vector3(0, 1, 0), t = new THREE.Vector3(), s = new THREE.Vector3(), HS = 0.84;
    for (const P of paths) {
      const base = pos.length / 3, rows = [];
      for (let i = 0; i <= 40; i++) { const u = HS * i / 40; rows.push([u, W * (0.18 + 0.82 * sstep(u, 0, 0.45))]); }
      for (let i = 0; i <= 8; i++) rows.push([HS + (1 - HS) * i / 8, W * 2.1 * (1 - i / 8)]);
      rows.forEach(([u, w], r) => {
        const p = P(u); t.copy(P(Math.min(1, u + 0.01))).sub(P(Math.max(0, u - 0.01))).normalize(); s.crossVectors(t, up).normalize().multiplyScalar(w);
        pos.push(p.x + s.x, p.y + s.y, p.z + s.z, p.x - s.x, p.y - s.y, p.z - s.z); uv.push(u, 1, u, -1);
        if (r) idx.push(base + r * 2 - 2, base + r * 2 - 1, base + r * 2, base + r * 2 - 1, base + r * 2 + 1, base + r * 2);
      });
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3)); g.setAttribute('uv', new THREE.Float32BufferAttribute(uv, 2)); g.setIndex(idx); return g;
  }
  const along = (pts, lift) => u => { const f = u * (pts.length - 1), i = Math.min(pts.length - 2, Math.floor(f)), k = f - i, x = pts[i][0] + (pts[i + 1][0] - pts[i][0]) * k, z = pts[i][1] + (pts[i + 1][1] - pts[i][1]) * k; return new THREE.Vector3(x, gy(x, z, lift), z); };
  const NS = small ? 0.5 : 1, polar = (c, r, a) => [c[0] + r * Math.cos(a), c[1] + r * Math.sin(a)];
  const CC = [-120, -240], CWm = [150, 250], CS = [84, 58];        // 冷高压、暖侧高压、海上涡旋的中心
  const fCold = cw(...CC), fWarm = cw(...CWm), fSwirl = cw(...CS);
  const mk = (n, f) => Array.from({ length: Math.round(n * NS) }, f).filter(l => l.length >= 10);
  // 暖湿气流只画到辖区外：辖区内是静稳气团，应当看起来平静
  const outside = pts => { const i = pts.findIndex(([x, z]) => inRegion(x, z, -6)); return i < 0 ? pts : pts.slice(0, i); };
  const cold = new THREE.Mesh(ribbons(mk(96, () => stream(fCold, ...polar(CC, 205 + rnd() * 135, 0.15 + rnd() * 0.6), 46, 3.2)), 0.8, 6), flowMat('#4aa3ff', 1.6, 0.2, 0.62));
  const coldAr = new THREE.Mesh(arrows([[236, 0.5], [270, 0.56], [306, 0.6]].map(([r, a]) => along(stream(fCold, ...polar(CC, r, a), 22, 3.4), 10)), 2.4), arrowMat('#4f9dff'));
  const warm = new THREE.Mesh(ribbons(mk(64, () => outside(stream(fWarm, ...polar(CWm, 185 + rnd() * 125, 3.5 + rnd() * 0.5), 56, 3.2))), 0.62, 6), flowMat('#ffab3d', 1.5, 0.16, 0.6));
  const warmAr = new THREE.Mesh(arrows([[236, 3.74], [264, 3.72], [294, 3.7]].map(([r, a]) => along(outside(stream(fWarm, ...polar(CWm, r, a), 20, 3.4)), 10)), 2.2), arrowMat('#ffa53a'));
  const swirl = new THREE.Mesh(ribbons(mk(54, () => { const r = 7 + rnd() * 30; return stream(fSwirl, ...polar(CS, r, rnd() * 6.28), Math.round(16 + r * 1.1), 2.2); }), 0.6, 4), flowMat('#a987ff', 2, 0.3));
  const swirlAr = new THREE.Mesh(arrows([[15, 0.4], [25, 2.6], [35, 4.6]].map(([r, a]) => along(stream(fSwirl, ...polar(CS, r, a), Math.round(r * 0.8), 2.4), 6)), 2.4), arrowMat('#b294ff'));
  // 大箭头单独成层，只在“预报”里出现；总览只留细流线
  const coldL = layer('cold', cold), warmL = layer('warm', warm); layer('swirl', swirl, swirlAr); layer('bigAr', coldAr, warmAr);

  // 冷锋：一条带三角的弧线，随“预报”进度从西北向辖区推进
  const front = new THREE.Group(), FD = [0.76, 0.65], FP = [0.65, -0.76];
  {
    const pos = [], P = s => { const b = 26 * (1 - s * s); return [FP[0] * s * 150 + FD[0] * b, FP[1] * s * 150 + FD[1] * b]; };
    for (let i = 22; i < 80; i++) {            // 西南一段不画，免得伸进左侧文字栏
      const a = P(-1 + i / 40), b = P(-1 + (i + 1) / 40), w = 1.1;
      pos.push(a[0], 0, a[1], b[0], 0, b[1], b[0] + FD[0] * w, 0, b[1] + FD[1] * w, a[0], 0, a[1], b[0] + FD[0] * w, 0, b[1] + FD[1] * w, a[0] + FD[0] * w, 0, a[1] + FD[1] * w);
      if (i % 5 === 1) { const d = P(-1 + (i + 3) / 40), mx = (b[0] + d[0]) / 2 + FD[0] * 6, mz = (b[1] + d[1]) / 2 + FD[1] * 6; pos.push(b[0], 0, b[1], d[0], 0, d[1], mx, 0, mz); }
    }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    front.add(new THREE.Mesh(g, glow('#3d8bff', 0.95)));
  }
  layer('front', front);

  // 模式的垂直分层：嵌套区域上空几层方框
  {
    const v = [], E = 62;
    for (const y of [16, 27, 38]) v.push(-E, y, -E, E, y, -E, E, y, -E, E, y, E, E, y, E, -E, y, E, -E, y, E, -E, y, -E);
    for (const [sx, sz] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) v.push(sx * E, ground(sx * E, sz * E), sz * E, sx * E, 38, sz * E);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(v, 3));
    layer('levels', new THREE.LineSegments(g, new THREE.LineBasicMaterial({ color: '#59c8ff', transparent: true, opacity: 0.5, depthWrite: false, blending: THREE.AdditiveBlending })));
  }

  // ---------- 区域输送：四面汇入的弧形箭头；本地排放在主城区一圈圈扩散 ----------
  const inflow = [[-46, -112], [26, -122], [100, -74], [124, 20], [86, 104], [4, 122]].map(([sx, sz]) => {
    const m = Math.hypot(sx, sz), ex = sx / m, ez = sz / m, r = rOf(sx, sz) + 5, bend = 24 * (rnd() - 0.5) * 2;
    const a = new THREE.Vector3(sx, gy(sx, sz, 10), sz), b = new THREE.Vector3(ex * r, ground(ex * r, ez * r) + 3, ez * r);
    const mid = a.clone().lerp(b, 0.5).add(new THREE.Vector3(-ez * bend, 12, ex * bend));
    return new THREE.QuadraticBezierCurve3(a, mid, b);
  });
  const inflowAr = new THREE.Mesh(arrows(inflow.map(c => u => c.getPoint(u)), 3.2), arrowMat('#7cc4ff'));
  const pulses = [0, 1, 2].map(i => { const m = new THREE.Mesh(new THREE.RingGeometry(0.9, 1, 64).rotateX(-Math.PI / 2), glow('#ffc070', 0.9)); m.position.set(cities[0].x, ground(cities[0].x, cities[0].z) + 1.2, cities[0].z); m.userData.ph = i / 3; return m; });
  layer('arcs', inflowAr, ...pulses);
  // 排放高值格上的光柱
  const spikeMesh = new THREE.InstancedMesh(new THREE.BoxGeometry(0.34, 1, 0.34).translate(0, 0.5, 0), glow('#ffffff', 0.55, { depthTest: true }), spikes.length);
  {
    const c = new THREE.Color(), R = ['#19b4ff', '#ffe04a', '#ff5a2a'].map(x => new THREE.Color(x));
    spikes.forEach((s, i) => { const f = clamp((s.v - 0.74) / 0.26) * 2, k = Math.min(1, Math.floor(f)); spikeMesh.setColorAt(i, c.copy(R[k]).lerp(R[k + 1], f - k)); });
    if (spikeMesh.instanceColor) spikeMesh.instanceColor.needsUpdate = true;
  }
  // 措施前的光柱留一层淡影，实心光柱在它里面回落
  const ghostMat = glow('#ffffff', 0.3, { depthTest: true }), ghostMesh = new THREE.InstancedMesh(spikeMesh.geometry, ghostMat, spikes.length);
  const spikeL = layer('spikes', spikeMesh), M4 = new THREE.Matrix4();
  const ghostL = layer('ghost', ghostMesh);
  spikes.forEach((s, i) => { M4.makeScale(1.5, Math.max(0.01, (s.v - 0.5) * 22), 1.5); M4.setPosition(s.x, ground(s.x, s.z) + 0.3, s.z); ghostMesh.setMatrixAt(i, M4); ghostMesh.setColorAt(i, spikeMesh.instanceColor ? new THREE.Color().fromBufferAttribute(spikeMesh.instanceColor, i) : new THREE.Color('#fff')); });
  let lastCut = -1;
  function setSpikes(cut) {
    spikes.forEach((s, i) => { const v = s.v * (1 - s.cut * cut); M4.makeScale(1, Math.max(0.01, (v - 0.5) * 22), 1); M4.setPosition(s.x, ground(s.x, s.z) + 0.3, s.z); spikeMesh.setMatrixAt(i, M4); });
    spikeMesh.instanceMatrix.needsUpdate = true; lastCut = cut;
  }
  setSpikes(0);

  // ---------- 监测网络：地面四类站点（图标与图例一致）、雷达、走航车、无人机、监测船、卫星 ----------
  const netObjs = [], rings = [];
  const icon = draw => {
    const c = document.createElement('canvas'); c.width = c.height = 96; const g = c.getContext('2d'); g.translate(48, 48);
    const h = g.createRadialGradient(0, 0, 6, 0, 0, 46); h.addColorStop(0, 'rgba(8,20,40,.75)'); h.addColorStop(1, 'rgba(8,20,40,0)'); g.fillStyle = h; g.fillRect(-48, -48, 96, 96);
    g.lineJoin = 'round'; g.lineWidth = 4; g.strokeStyle = '#fff'; draw(g);
    const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace; return t;
  };
  const poly = (g, pts, fill) => { g.beginPath(); pts.forEach(([x, y], i) => i ? g.lineTo(x, y) : g.moveTo(x, y)); g.closePath(); g.fillStyle = fill; g.fill(); g.stroke(); };
  const ICONS = {
    normal: icon(g => { poly(g, [[0, -26], [9, -9], [26, 0], [9, 9], [0, 26], [-9, 9], [-26, 0], [-9, -9]], '#ff9f2e'); }),
    region: icon(g => { poly(g, [[0, -25], [24, 19], [-24, 19]], '#b08cff'); }),
    trans: icon(g => { g.beginPath(); g.arc(0, 0, 19, 0, 6.3); g.fillStyle = '#3d9bff'; g.fill(); g.stroke(); g.beginPath(); g.arc(0, 0, 6, 0, 6.3); g.fillStyle = '#fff'; g.fill(); }),
    super: icon(g => { const p = []; for (let i = 0; i < 10; i++) { const r = i % 2 ? 12 : 29, a = -Math.PI / 2 + i * Math.PI / 5; p.push([Math.cos(a) * r, Math.sin(a) * r]); } poly(g, p, '#ff5d73'); }),
  };
  const stemMat = new THREE.LineBasicMaterial({ color: '#bfe6ff', transparent: true, opacity: 0.55, depthWrite: false });
  const ringGeo = new THREE.RingGeometry(0.86, 1, 40).rotateX(-Math.PI / 2);
  const stPos = {};
  function station(kind, x, z, size = 4.4, ringColor = '#7fd4ff') {
    [x, z] = settle(x, z, 2);
    const y = ground(x, z), sp = new THREE.Sprite(new THREE.SpriteMaterial({ map: ICONS[kind], transparent: true, depthTest: false, depthWrite: false }));
    sp.scale.setScalar(size); sp.position.set(x, y + 5, z); sp.renderOrder = 20;
    const stem = new THREE.Line(new THREE.BufferGeometry().setFromPoints([new THREE.Vector3(x, y + 0.2, z), new THREE.Vector3(x, y + 3.6, z)]), stemMat);
    const ring = new THREE.Mesh(ringGeo, glow(ringColor, 0.7)); ring.position.set(x, y + 0.5, z); ring.userData = { ph: rnd(), r: 3.2 };
    netObjs.push(sp, stem, ring); rings.push(ring);
    (stPos[kind] = stPos[kind] || []).push(new THREE.Vector3(x, y, z));
  }
  cities.forEach((c, i) => { station('normal', c.x + 2.5, c.z - 1.5); if (c.w > 0.5) station('normal', c.x - 4, c.z + 3.5); if (i < 2) station('super', c.x - 1.5, c.z - 4.5, 5.4, '#ff9aa8'); });
  [[-40, -22], [-6, -34], [-30, 30], [14, 30]].forEach(([x, z]) => station('region', x, z, 4.6, '#c7b0ff'));
  [200, 250, 292, 335, 115].forEach(deg => { const a = deg / 180 * Math.PI, r = rAt[Math.round(deg / 360 * NA) % NA] - 7; station('trans', Math.cos(a) * r, Math.sin(a) * r); });
  const white = new THREE.MeshLambertMaterial({ color: '#e8f1fa' }), blue = new THREE.MeshLambertMaterial({ color: '#2f6fd6' }), dark = new THREE.MeshLambertMaterial({ color: '#33465f' });
  // 雷达：塔身加球形天线罩，脚下一片旋转的扫描扇面
  const sweeps = [], radarPos = [];
  [[-18, 4], [16, -8], [4, 24]].forEach(([x, z]) => {
    [x, z] = settle(x, z, 4); const y = ground(x, z), g = new THREE.Group();
    const tower = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.62, 4.2, 10), white); tower.position.y = 2.1;
    const dome = new THREE.Mesh(new THREE.SphereGeometry(1.15, 16, 12), white); dome.position.y = 4.9;
    const sweep = new THREE.Mesh(new THREE.CircleGeometry(13, 24, 0, 0.9).rotateX(-Math.PI / 2), glow('#59c8ff', 0.2)); sweep.position.y = 1;
    const rim = new THREE.Mesh(new THREE.RingGeometry(12.8, 13, 64).rotateX(-Math.PI / 2), glow('#59c8ff', 0.4)); rim.position.y = 1;
    g.add(tower, dome, sweep, rim); g.position.set(x, y, z); netObjs.push(g); sweeps.push(sweep); radarPos.push(new THREE.Vector3(x, y + 8, z));
  });
  // 走航车：沿主城区到西北城镇的路来回
  const van = new THREE.Group();
  { const b = new THREE.Mesh(new THREE.BoxGeometry(3.4, 1.5, 1.6), white); b.position.y = 1; const s = new THREE.Mesh(new THREE.BoxGeometry(3.45, 0.35, 1.65), blue); s.position.y = 0.9; const m = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.08, 1.6, 6), dark); m.position.set(-0.8, 2.4, 0); van.add(b, s, m); }
  const vanRing = new THREE.Mesh(ringGeo, glow('#8fe0ff', 0.8)); vanRing.userData = { ph: 0.3, r: 4 };
  netObjs.push(van, vanRing); rings.push(vanRing);
  // 无人机：机身、四个旋翼，下面一束探测光锥
  const drone = new THREE.Group(), DR = settle(-8, -18);
  {
    drone.add(new THREE.Mesh(new THREE.BoxGeometry(1.5, 0.5, 1.5), white));
    for (const [sx, sz] of [[1, 1], [1, -1], [-1, 1], [-1, -1]]) { const arm = new THREE.Mesh(new THREE.BoxGeometry(0.22, 0.14, 2.6), dark); arm.rotation.y = Math.atan2(sx, sz); arm.position.set(sx * 0.9, 0, sz * 0.9); const rotor = new THREE.Mesh(new THREE.CylinderGeometry(1, 1, 0.06, 18), glow('#cfeaff', 0.5, { depthTest: true })); rotor.position.set(sx * 1.8, 0.25, sz * 1.8); drone.add(arm, rotor); }
    const cone = new THREE.Mesh(new THREE.ConeGeometry(6.5, 15, 36, 1, true), glow('#59c8ff', 0.2, { depthTest: true })); cone.position.y = -7.6; drone.add(cone);
  }
  const droneFoot = new THREE.Mesh(ringGeo, glow('#59c8ff', 0.8)); droneFoot.scale.setScalar(6.5); droneFoot.position.set(DR[0], ground(...DR) + 0.6, DR[1]);
  netObjs.push(drone, droneFoot);
  // 监测船：近海两艘
  const shipPos = [];
  [[0.25, 0], [1.0, 0]].forEach(([a]) => {
    let r = rAt[Math.round(a / (Math.PI * 2) * NA)] + 4; while (r < 160 && hAt(Math.cos(a) * r, Math.sin(a) * r) > -1.5) r += 2;
    const x = Math.cos(a) * (r + 4), z = Math.sin(a) * (r + 4), g = new THREE.Group(), y = -drop(x, z);
    const hull = new THREE.Mesh(new THREE.BoxGeometry(5.2, 0.9, 1.5), white); hull.position.y = 0.45;
    const bow = new THREE.Mesh(new THREE.ConeGeometry(0.75, 1.8, 4), white); bow.rotation.z = -Math.PI / 2; bow.rotation.x = Math.PI / 4; bow.position.set(3.4, 0.45, 0);
    const cabin = new THREE.Mesh(new THREE.BoxGeometry(1.8, 1, 1.1), blue); cabin.position.set(-0.5, 1.3, 0);
    const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.07, 0.07, 2, 6), dark); mast.position.set(0.2, 2.4, 0);
    g.add(hull, bow, cabin, mast); g.position.set(x, y, z); g.rotation.y = a + 2.2;
    const ring = new THREE.Mesh(ringGeo, glow('#8fe0ff', 0.6)); ring.position.set(x, y + 0.3, z); ring.userData = { ph: rnd(), r: 8 };
    netObjs.push(g, ring); rings.push(ring); shipPos.push(new THREE.Vector3(x, y + 4, z));
  });
  const net = layer('net', ...netObjs);
  // 卫星：星体加两块帆板，向地面打一幅扇形扫描幕
  const SAT = new THREE.Vector3(-34, 62, -66), satG = new THREE.Group();
  {
    satG.add(new THREE.Mesh(new THREE.BoxGeometry(3.4, 3.4, 4.6), white));
    for (const s of [-1, 1]) { const p = new THREE.Mesh(new THREE.BoxGeometry(9, 0.2, 3.2), blue); p.position.x = s * 6.4; satG.add(p); }
    const dish = new THREE.Mesh(new THREE.ConeGeometry(1.5, 1.4, 16, 1, true), white); dish.position.z = 3; dish.rotation.x = -Math.PI / 2; satG.add(dish);
    satG.position.copy(SAT); satG.lookAt(0, 0, 0);
  }
  const fanGeo = new THREE.BufferGeometry(); fanGeo.setAttribute('position', new THREE.Float32BufferAttribute(new Float32Array(9), 3)); fanGeo.setAttribute('uv', new THREE.Float32BufferAttribute([0.5, 0, 0, 1, 1, 1], 2));
  const fan = new THREE.Mesh(fanGeo, new THREE.ShaderMaterial({
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, uniforms: { uOpacity: { value: 1 }, uTime: U.uTime },
    vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.); }',
    fragmentShader: `uniform float uOpacity, uTime; varying vec2 vUv;
      void main(){ float y = clamp(vUv.y, 0., 1.); float a = clamp((.06 + .2 * pow(y, 2.5) + .07 * step(.86, fract(y * 16. - uTime * .5)) * y) * uOpacity, 0., 1.); gl_FragColor = vec4(vec3(.25, .65, 1.) * a * 1.4, a); ${GL_OUT} }`,
  }));
  fan.frustumCulled = false;
  layer('sat', satG, fan);
  const swDir = U.uSwDir.value.normalize(), swA = new THREE.Vector3(), swB = new THREE.Vector3(), swMid = new THREE.Vector3();

  // ---------- 标签：用 HTML 画在投影位置，只在对应场景出现 ----------
  const peak = (() => { let best = null; for (let i = 0; i < NA; i += 8) for (const f of [0.55, 0.75, 0.9]) { const a = i / NA * Math.PI * 2, x = Math.cos(a) * rAt[i] * f, z = Math.sin(a) * rAt[i] * f, h = hAt(x, z); if (!best || h > best.y) best = new THREE.Vector3(x, h, z); } return best; })();
  const C0 = new THREE.Vector3(cities[0].x, ground(cities[0].x, cities[0].z), cities[0].z), up = y => new THREE.Vector3(0, y, 0);
  const P3 = (x, z, lift) => new THREE.Vector3(x, gy(x, z, lift), z);
  const edge = (deg, lift) => { const a = deg / 180 * Math.PI, r = rAt[Math.round(deg / 360 * NA) % NA]; return P3(Math.cos(a) * r, Math.sin(a) * r, lift); };
  const frontPos = new THREE.Vector3(), vanPos = new THREE.Vector3(), dronePos = new THREE.Vector3(), stagPos = P3(2, 3, 9);
  const tagAt = i => P3(cities[i].x, cities[i].z, 7);
  const LABELS = [
    [0, '山地', peak.clone().add(up(6))], [0, '河谷平原 · 城镇', C0.clone().add(up(8)), 'warm'], [0, '海岸与近海', shipPos[1].clone().add(up(2))], [0, '辖区边界', edge(265, 7)],
    [1, '大气超级站', stPos.super[0].clone().add(up(10)), 'warm'], [1, '雷达', radarPos[2]], [1, '卫星遥感', swMid], [1, '无人机', dronePos], [1, '走航车', vanPos], [1, '监测船', shipPos[0]],
    [2, '冷高压脊', P3(66, -62, 18), 'cold'], [2, '高压后部', P3(10, 78, 14), 'warm'], [2, '海上涡旋', P3(CS[0] - 16, CS[1] - 14, 10), 'violet'],
    [2, '冷锋', frontPos, 'cold'], [2, '静稳区', stagPos, 'warm'], [2, '模式嵌套网格 · 滚动优化初始场', P3(40, 62, 3)],
    [3, '区域输送', inflow[1].getPoint(0.42), 'cold'], [3, '区域输送', inflow[4].getPoint(0.42), 'cold'], [3, '本地排放', C0.clone().add(up(14)), 'warm'],
    [3, '排放高值区', P3(hot[0].x, hot[0].z, 16), 'warm'], [3, '排放网格清单', edge(60, 6)],
    [4, '工业源 · 错峰生产', P3(hot[0].x, hot[0].z, 12), 'tag'], [4, '移动源 · 重型车管控', tagAt(0), 'tag'], [4, '扬尘源 · 工地管控', tagAt(2), 'tag'],
    [4, '燃煤源 · 负荷压减', tagAt(4), 'tag'], [4, '生活源 · 散煤替代', tagAt(3), 'tag'],
  ].map(([k, text, pos, cls]) => {
    const el = document.createElement('span'); el.className = 'at-lab' + (cls ? ' ' + cls : ''); el.textContent = text; labelBox.append(el);
    return { k, el, pos, text };
  });

  // ---------- 场景计划：每个场景点亮哪几层，相机停在哪里（方位角、仰角、距离） ----------
  const PLAN = [
    { cloud: 1, cold: 0.6, warm: 0.5, cam: [-0.06, 0.66, 246] },
    { cloud: 0.55, net: 1, sat: 1, uSwathOn: 1, cam: [-0.2, 0.78, 228] },
    { cloud: 0.5, cold: 1, warm: 1, swirl: 1, bigAr: 1, front: 1, uGrid: 1, levels: 1, cam: [0.1, 0.86, 300] },
    { cloud: 0.7, uHeat: 1, arcs: 1, spikes: 1, cam: [0.22, 0.76, 262] },
    { cloud: 0.35, uHeat: 1, uDistrict: 1, spikes: 1, ghost: 1, cam: [0.04, 0.9, 214] },
  ];
  const cam = { az: 0, el: 0.7, d: 240 };
  let W = 0, H = 0, inView = true, last = 0, raf = 0, lastK = -1, dirty = true, composer = null, bloom = null, slow = 0, frames = 0;
  const v3 = new THREE.Vector3(), look = new THREE.Vector3(), right = new THREE.Vector3(), toward = new THREE.Vector3();
  if (pp) {
    composer = new pp.EffectComposer(renderer, new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, samples: small ? 0 : 4 }));
    composer.addPass(new pp.RenderPass(scene, camera));
    bloom = new pp.UnrealBloomPass(new THREE.Vector2(256, 256), 0.42, 0.5, 0.88);
    composer.addPass(bloom); composer.addPass(new pp.OutputPass());
  }

  const panelEl = host.querySelector('.at-panel');
  function resize() {
    W = stage.clientWidth; H = stage.clientHeight;
    if (!W || !H) return;
    renderer.setPixelRatio(pr); renderer.setSize(W, H, false);
    if (composer) { composer.setPixelRatio(pr); composer.setSize(W, H); }
    camera.aspect = W / H; camera.updateProjectionMatrix();
    dirty = true;
  }
  function placeCamera() {
    const narrow = W < 900, f = narrow ? Math.max(1.05, 1.5 * (0.52 / (W / H))) : Math.max(1, 1.45 / (W / H)), d = cam.d * f;
    right.set(Math.cos(cam.az), 0, -Math.sin(cam.az)); toward.set(Math.sin(cam.az), 0, Math.cos(cam.az));
    look.set(-2, 0, 2);
    if (narrow) look.addScaledVector(toward, d * 0.2);
    else {
      // 让辖区落在文字栏右侧空白的中间：按文字栏实际宽度和画面宽高比算横向偏移（1440 宽时约等于原来的 0.172）
      const pw = panelEl ? panelEl.offsetWidth : W * 0.46, c = (pw + (W - pw) / 2) / W;
      const s = 0.72 * (c - 0.5) * 2 * Math.tan(THREE.MathUtils.degToRad(camera.fov / 2)) * (W / H);
      look.addScaledVector(right, -d * s).addScaledVector(toward, d * 0.012);
    }
    camera.position.set(look.x + d * Math.cos(cam.el) * Math.sin(cam.az), d * Math.sin(cam.el), look.z + d * Math.cos(cam.el) * Math.cos(cam.az));
    camera.lookAt(look);
  }
  function frame(now) {
    raf = 0;
    const st = window.atlas || { k: 0, t: 0, full: false, since: 0 };
    const k = Math.min(4, Math.max(0, st.k | 0));
    const tt = reduce ? 0.6 : st.full ? st.t : clamp((now - st.since) / 5200);
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 0.016;
    if (last && !reduce) { frames++; if (now - last > 34) slow++; if (frames === 120) { if (slow > 60 && pr > 1) { pr = 1; resize(); } else if (slow > 60 && bloom) { bloom.enabled = false; } frames = slow = 0; } }
    last = now;
    const time = reduce ? 8 : now / 1000;
    if (reduce && !dirty && k === lastK) { schedule(); return; }
    const plan = PLAN[k], snap = reduce || lastK === -1, damp = snap ? 1 : 1 - Math.exp(-dt * 2.8);
    U.uTime.value = time;

    // 场景内的变化：预报里冷锋推进、静稳消散、冷空气加强；评估里排放回落
    const e2 = k === 2 ? sstep(tt, 0.12, 0.9) : 0, cut = k === 4 ? sstep(tt, 0.08, 0.85) : 0;
    for (const name in layers) layers[name].tgt = plan[name] || 0;
    if (k === 2) { layers.cold.tgt = 0.4 + 0.6 * e2; layers.warm.tgt = 1 - 0.55 * e2; }
    for (const L of Object.values(layers)) { L.cur += (L.tgt - L.cur) * damp; L.apply(L.cur); }
    U.uStag.value += ((k === 2 ? 1 - e2 : 0) - U.uStag.value) * damp;
    U.uCut.value = cut;
    U.uScan.value = -62 + ((time * 16) % 124);
    const adv = -150 + 96 * e2;
    front.position.set(FD[0] * adv, 15, FD[1] * adv); frontPos.set(FD[0] * (adv + 30), 15, FD[1] * (adv + 30));
    stagPos.y = U.uStag.value > 0.3 ? gy(2, 3, 9) : -9999;
    if (spikeL.cur > 0.01 && Math.abs(cut - lastCut) > 0.002) setSpikes(cut);
    ghostMat.opacity = 0.34 * ghostL.cur * cut;

    const drift = reduce ? 0 : Math.sin(time * 0.08) * 0.06;
    cam.az += (plan.cam[0] + drift - cam.az) * damp; cam.el += (plan.cam[1] - cam.el) * damp; cam.d += (plan.cam[2] - cam.d) * damp;
    placeCamera();

    // 监测：站点脉冲环、雷达扫描、走航车、无人机、卫星扫描幕
    if (net.cur > 0.01) {
      for (const r of rings) { const s = (time * 0.45 + r.userData.ph) % 1; r.scale.setScalar(0.6 + s * r.userData.r); r.material.opacity = (1 - s) * 0.7 * net.cur; }
      sweeps.forEach((s, i) => { s.rotation.y = time * 1.2 + i * 2; });
      const u = 0.5 - 0.5 * Math.cos(time * 0.16), a = cities[0], b = cities[1], x = a.x + (b.x - a.x) * (0.15 + 0.7 * u), z = a.z + (b.z - a.z) * (0.15 + 0.7 * u) + Math.sin(u * 6.28) * 2.5;
      van.position.set(x, ground(x, z) + 0.2, z); van.rotation.y = Math.atan2(-(b.z - a.z), b.x - a.x) + (Math.sin(time * 0.16) < 0 ? Math.PI : 0);
      vanRing.position.set(x, ground(x, z) + 0.5, z); vanPos.set(x, ground(x, z) + 6, z);
      drone.position.set(DR[0], ground(...DR) + 16 + Math.sin(time * 1.3) * 0.5, DR[1]); drone.rotation.y = time * 0.3; dronePos.copy(drone.position).add(v3.set(0, 4, 0));
    }
    if (layers.sat.cur > 0.01) {
      const s = Math.sin(time * 0.33) * 44; U.uSwath.value = s;
      const px = -swDir.y, pz = swDir.x, ax = swDir.x * s + px * 56, az = swDir.y * s + pz * 56, bx = swDir.x * s - px * 56, bz = swDir.y * s - pz * 56;
      swA.set(ax, ground(ax, az) + 0.8, az); swB.set(bx, ground(bx, bz) + 0.8, bz);
      const p = fanGeo.attributes.position; p.setXYZ(0, SAT.x, SAT.y, SAT.z); p.setXYZ(1, swA.x, swA.y, swA.z); p.setXYZ(2, swB.x, swB.y, swB.z); p.needsUpdate = true;
      swMid.copy(swA).lerp(swB, 0.5).lerp(SAT, 0.55);
    }
    if (layers.arcs.cur > 0.01) for (const m of pulses) { const s = (time * 0.4 + m.userData.ph) % 1; m.scale.setScalar(2 + s * 20); m.material.opacity = (1 - s) * 0.9 * layers.arcs.cur; }

    if (composer) composer.render(); else renderer.render(scene, camera);

    for (const l of LABELS) {
      if (l.k === k && (lastK === k || snap)) {
        v3.copy(l.pos).project(camera);
        const x = (v3.x * 0.5 + 0.5) * W, y = (-v3.y * 0.5 + 0.5) * H, panel = W >= 900 && panelEl ? panelEl.offsetWidth * 0.86 : 0;
        const vis = v3.z < 1 && x > panel + 40 && x < W - 50 && y > 44 && y < (W >= 900 ? H - 70 : H * 0.52);
        l.el.style.transform = `translate(${x.toFixed(1)}px,${y.toFixed(1)}px) translate(-50%,-130%)`;
        l.el.classList.toggle('on', vis);
      } else l.el.classList.remove('on');
    }
    lastK = k; dirty = false;
    schedule();
  }
  function schedule() { if (!raf && inView && !document.hidden) raf = requestAnimationFrame(frame); }
  new ResizeObserver(resize).observe(stage);
  new IntersectionObserver(es => { inView = es[0].isIntersecting; if (inView) { last = 0; schedule(); } }).observe(stage);
  document.addEventListener('visibilitychange', () => { last = 0; schedule(); });
  // 调试与截图用：页面在后台时浏览器不触发动画帧，可以手动推进若干帧
  window.__atlas = { renderer, layers, step(n = 1, ms = 16.7) { let t = performance.now(); for (let i = 0; i < n; i++) { raf = 0; frame(t += ms); } cancelAnimationFrame(raf); raf = 0; schedule(); } };
  resize();
  host.classList.add('gl');
  schedule();
}
