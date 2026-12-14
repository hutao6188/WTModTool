/* ============================================================================
 * WT 改模工具 · 3D 装甲视图（three.js ESM 模块）
 *
 * 职责：把 /api/mesh/<unit> 的 {vertices, indices, submeshes} 画出来并支持点选。
 * 页面通过 window.WT3D 调用：
 *      WT3D.mount(container)                  建渲染器（只建一次）
 *      WT3D.show(meshJson)                    装这台车的网格
 *      WT3D.selectByName('ex_armor_l_01_dm')  从表格/树反选到 3D
 *      WT3D.onPick = fn(submesh|null, idx)    点选回调
 *      WT3D.onFilter = fn()                   可见性变化回调（页面据此重画列表）
 *      WT3D.setArmorQuality(name, {quality})  改完值后刷新热力色
 *      WT3D.setOpacity(0.2~1.0)               外部装甲透明度（滑杆）
 *      WT3D.setDestroyedVisible(bool)         「显示损毁部件」开关
 *      WT3D.setBodyVisible(bool)              「隐藏车体底图」
 *      WT3D.setFilter({layers,buckets,q,onlyArmor})   筛选栏
 *      WT3D.isVisible(i) / WT3D.visibleCount()        筛后状态
 *      WT3D.zoomToSub(i)                      缩放到该部件（双击）
 *      WT3D.resetView()                       回到默认视角
 *      WT3D.clear()                           卸载
 *
 * 坐标系：模型里 x = 车长方向（车头 +x）、y = 高度（向上）、z = 车宽。
 * three.js 也是 Y 向上，所以不需要换轴。
 *
 * 图层（`layer` 字段，服务端 meshsrv.classify_layer 算好）：
 *      outer  外部/附加装甲 → 半透明（默认 0.60，滑杆 0.2~1.0 可调，可穿透）
 *      hull   车体/炮塔主装甲 → 实体（按装甲质量上色）
 *      inner  内部装甲/内部模块（X 光模型） → 压暗的深色
 *      other  其它（履带、负重轮、炮管…） → 实体，灰
 *      role=body 且没有替身标记的粗块 → 26% 灰蓝"车体底图"，只给个车形参考
 *      engine=true（X 光里的发动机） → 橙色
 * ==========================================================================*/
import * as THREE from 'three';
import { OrbitControls } from './OrbitControls.js';

const COL_BODY = 0x9aa8b8;          // 车体底图（半透明灰蓝）
const COL_PLAIN = 0xd7dee8;         // 不可编辑/未匹配的部件
const COL_HOVER = 0x0ea5e9;         // 悬停：青蓝（比原来的琥珀明度差更大）
const COL_HOVER_EM = 0x075985;
const COL_OUTLINE_HOVER = 0x0369a1;
const COL_OUTLINE_SEL = 0xff3b30;   // 选中轮廓：红
const COL_SEL_EM = 0x7f1d1d;        // 选中光晕：暗红
const COL_ENGINE = 0xf97316;        // 发动机：橙
const COL_ENGINE_EM = 0x7c2d12;
const COL_ERA_EDGE = 0x475569;       // 爆反/附加装甲块描边：深灰蓝（多层爆反分层的轮廓线）
const OPACITY_DEFAULT = 0.60;
const OPACITY_MIN = 0.20;
const OPACITY_MAX = 1.00;
const HILITE_OPACITY = 0.90;        // 半透明件 hover/选中时提到 0.9
const PROP_BLUR_OPACITY = 0.15;     // 螺旋桨桨盘 blur 公告板：半透明（像游戏旋转模糊）
const EDGE_MAX_TRIS = 40000;        // 单个子块超过这么多三角就不算轮廓线（太慢）
const EDGE_CACHE_MAX = 64;
const BLINK_MS = 300;               // 选中闪烁一次

/* 装甲质量 -> 颜色：低=蓝 中=绿 高=红（固定刻度，改完立刻能看出来）
 * 注意：载具 blk 里没写 armorQuality 时按 1.0 算（游戏也是这个缺省值）。 */
const Q_LO = 0.5, Q_MID = 1.0, Q_HI = 2.0;
export function qualityColor(q) {
  if (q === null || q === undefined || q === '' || isNaN(+q)) return COL_PLAIN;
  q = +q;
  const lerp = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  const blue = [37, 99, 235], green = [22, 163, 74], red = [220, 38, 38];
  let c;
  if (q <= Q_MID) {
    const t = Math.max(0, Math.min(1, (q - Q_LO) / (Q_MID - Q_LO)));
    c = lerp(blue, green, t);
  } else {
    const t = Math.max(0, Math.min(1, (q - Q_MID) / (Q_HI - Q_MID)));
    c = lerp(green, red, t);
  }
  return (Math.round(c[0]) << 16) | (Math.round(c[1]) << 8) | Math.round(c[2]);
}

function darken(hex, t) {
  const r = (hex >> 16) & 255, g = (hex >> 8) & 255, b = hex & 255;
  const f = 1 - Math.max(0, Math.min(1, t));
  return (Math.round(r * f) << 16) | (Math.round(g * f) << 8) | Math.round(b * f);
}

const LAYER_ORDER = ['outer', 'hull', 'inner', 'struct', 'other'];
const BUCKET_ORDER = ['hull', 'turret', 'mask', 'other'];

const state = {
  renderer: null, scene: null, camera: null, controls: null, raycaster: null,
  mesh: null, geometry: null, materials: [], submeshes: [], canvas: null,
  container: null, selected: -1, hovered: -1,
  baseColors: [], baseOpacity: [], vis: [],
  bbox: null, origin: null, ready: false, onPick: null, onFilter: null,
  opts: {
    opacity: OPACITY_DEFAULT, destroyed: false, onlyArmor: false,
    showBody: true, q: '',
    layers: { outer: true, hull: true, inner: true, other: true },
    buckets: { hull: true, turret: true, mask: true, other: true },
    // 6 部位细筛（车体/炮塔/炮盾/附加/内部/其它）：和「装甲」页签的 chips 共用一份状态
    kinds: { hull: true, turret: true, mask: true, shield: true, inner: true, other: true },
  },
  edgeCache: new Map(), outlineSel: null, outlineHover: null, eraOutlines: null,
  blink: null, ro: null, _mv: 0,
};

/* --------------------------------------------------------------- 生命周期 */
export function mount(container) {
  state.container = container;
  if (state.renderer) {
    // 页面重绘后容器是新的：把 canvas 挪过去，并把尺寸观察者重新挂上
    if (state.canvas.parentNode !== container) container.appendChild(state.canvas);
    if (state.ro) { state.ro.disconnect(); state.ro.observe(container); }
    onResize();
    return state;
  }
  const canvas = document.createElement('canvas');
  canvas.className = 'view3d-canvas';
  // 触控板 / 触屏上不阻止默认手势的话，横向拖动会被浏览器当成页面滚动，OrbitControls 收不到 → 表现为「拖不动、无法旋转」。
  canvas.style.touchAction = 'none';
  container.appendChild(canvas);
  state.canvas = canvas;

  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false });
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
  renderer.setClearColor(0xeef2f7, 1);
  state.renderer = renderer;

  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0xeef2f7);
  state.scene = scene;

  const camera = new THREE.PerspectiveCamera(42, 1, 0.05, 500);
  camera.position.set(9, 6, 9);
  state.camera = camera;

  const controls = new OrbitControls(camera, canvas);
  controls.enableDamping = true;
  controls.dampingFactor = 0.08;
  controls.mouseButtons = {
    LEFT: THREE.MOUSE.ROTATE, MIDDLE: THREE.MOUSE.DOLLY, RIGHT: THREE.MOUSE.PAN,
  };
  controls.minDistance = 0.4;
  controls.maxDistance = 60;
  controls.screenSpacePanning = true;
  state.controls = controls;

  scene.add(new THREE.HemisphereLight(0xffffff, 0x9aa7b6, 1.55));
  const d1 = new THREE.DirectionalLight(0xffffff, 1.15); d1.position.set(7, 11, 6); scene.add(d1);
  const d2 = new THREE.DirectionalLight(0xffffff, 0.55); d2.position.set(-8, 5, -7); scene.add(d2);
  const d3 = new THREE.DirectionalLight(0xffffff, 0.35); d3.position.set(0, -9, 0); scene.add(d3);

  state.raycaster = new THREE.Raycaster();
  state.ready = true;

  bindPointer();
  const ro = new ResizeObserver(() => onResize());
  ro.observe(container);
  state.ro = ro;
  onResize();
  tick();
  return state;
}

function onResize() {
  const c = state.container;
  if (!c || !state.renderer) return;
  const w = Math.max(1, c.clientWidth), h = Math.max(1, c.clientHeight);
  state.renderer.setSize(w, h, false);
  state.camera.aspect = w / h;
  state.camera.updateProjectionMatrix();
}

function tick() {
  if (!state.renderer) return;
  requestAnimationFrame(tick);
  if (!state.container || !state.container.isConnected) return;
  // 选中闪烁一次（0.3 秒内 emissive 衰减）
  const bl = state.blink;
  if (bl) {
    const m = state.materials[bl.i];
    const p = Math.min(1, (performance.now() - bl.t0) / BLINK_MS);
    if (m) {
      m.emissive.setHex(COL_SEL_EM);
      m.emissiveIntensity = 0.6 + 3.2 * (1 - p) * (1 - p);
    }
    if (p >= 1) {
      if (m) m.emissiveIntensity = 0.6;
      state.blink = null;
    }
  }
  state.controls.update();
  state.renderer.render(state.scene, state.camera);
}

/* --------------------------------------------------------------- 指针交互 */
function bindPointer() {
  const canvas = state.canvas;
  let downAt = null;
  canvas.addEventListener('pointerdown', e => { downAt = { x: e.clientX, y: e.clientY, b: e.button }; });
  canvas.addEventListener('pointerup', e => {
    if (!downAt || downAt.b !== 0) return;
    if (Math.abs(e.clientX - downAt.x) > 4 || Math.abs(e.clientY - downAt.y) > 4) return; // 拖动不算点
    const hit = pick(e);
    if (hit !== null && hit !== undefined) selectSub(hit);
  });
  // 双击 = 选中 + 缩放到该部件
  canvas.addEventListener('dblclick', e => {
    const hit = pick(e);
    if (hit === null || hit === undefined) return;
    selectSub(hit);
    zoomToSub(hit);
  });
  canvas.addEventListener('pointermove', e => {
    if (e.buttons) return;                       // 正在拖动视角，不做悬停
    if (!state._mv || performance.now() - state._mv > 40) {
      state._mv = performance.now();
      const hit = pick(e);
      hoverSub(hit);
      canvas.style.cursor = (hit === null || hit === undefined) ? 'default' : 'pointer';
    }
  });
  canvas.addEventListener('pointerleave', () => hoverSub(null));
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  // 键盘旋转兜底：触控板手势被系统/浏览器吞掉、或某些远程桌面下鼠标拖拽失效时，方向键 / WASD 也能转。
  // 需要 tabindex 才能拿到焦点（点击 canvas 后生效）。
  canvas.tabIndex = 0;
  canvas.addEventListener('keydown', e => {
    const st = state.controls;
    if (!st || !state.camera) return;
    const k = e.key;
    const step = e.shiftKey ? 0.22 : 0.09;
    const off = state.camera.position.clone().sub(st.target);
    const sph = new THREE.Spherical().setFromVector3(off);
    let used = true;
    if (k === 'ArrowLeft' || k === 'a' || k === 'A')       sph.theta -= step;
    else if (k === 'ArrowRight' || k === 'd' || k === 'D') sph.theta += step;
    else if (k === 'ArrowUp' || k === 'w' || k === 'W')    sph.phi = Math.max(0.08, sph.phi - step);
    else if (k === 'ArrowDown' || k === 's' || k === 'S')  sph.phi = Math.min(Math.PI - 0.08, sph.phi + step);
    else if (k === '+' || k === '=')                       sph.radius = Math.max(st.minDistance, sph.radius * 0.9);
    else if (k === '-' || k === '_')                       sph.radius = Math.min(st.maxDistance, sph.radius * 1.1);
    else used = false;
    if (!used) return;
    e.preventDefault();
    off.setFromSpherical(sph);
    state.camera.position.copy(st.target).add(off);
    st.update();
  });
  canvas.addEventListener('pointerdown', () => { try { canvas.focus({ preventScroll: true }); } catch (_) {} }, true);
}

/* 射线命中 -> 子块下标。three.js 在多材质 Mesh 上给的 `faceIndex` 是**整个索引数组**
 * 里的绝对三角形序号（groups 的 start 已经加进去了），所以直接和子块区间比即可。
 * 抽成纯函数方便无头验证（selftest_js.py 会拿真 three.js 打一条射线验一遍）。 */
export function submeshAtFace(submeshes, faceIndex) {
  const t3 = (faceIndex || 0) * 3;
  for (let i = 0; i < submeshes.length; i++) {
    const s = submeshes[i];
    if (t3 >= s.start && t3 < s.start + s.count) return i;
  }
  return -1;
}

/* 从射线命中里挑第一个**可见**的子块。
 * 注意：three.js r160 的 Mesh._computeIntersections 只按 groups 遍历，**不检查**
 * `material.visible`，所以被筛掉的子块照样会被射线打到 —— 必须在返回前自己过滤，
 * 否则"筛掉的东西还能点中"。 */
export function pickFromHits(submeshes, hits, isVisibleFn) {
  for (const h of hits) {
    const i = submeshAtFace(submeshes, h.faceIndex);
    if (i < 0) continue;
    if (isVisibleFn && !isVisibleFn(i)) continue;
    return i;
  }
  return -1;
}

function pick(ev) {
  if (!state.mesh) return null;
  const r = state.canvas.getBoundingClientRect();
  const ndc = new THREE.Vector2(
    ((ev.clientX - r.left) / r.width) * 2 - 1,
    -((ev.clientY - r.top) / r.height) * 2 + 1);
  state.raycaster.setFromCamera(ndc, state.camera);
  const hits = state.raycaster.intersectObject(state.mesh, false);
  // 车身底图（role=body 且非完好替身的粗块）是半透明参考，不该抢走精确装甲板的点选：
  // 主装甲板（碰撞壳）与底图同表面时，跳过底图让射线落到精确板子上。
  const i = pickFromHits(state.submeshes, hits,
    k => state.vis[k] !== false && !isGhost(state.submeshes[k]) && !state.submeshes[k].propBlur);
  return i >= 0 ? i : null;
}

/* --------------------------------------------------------------- 材质风格 */
function isGhost(s) { return s.role === 'body' && !s.standInFor; }

function styleOf(s) {
  const layer = s.layer || 'other';
  const q = s.armor ? (s.armor.quality === null || s.armor.quality === undefined ? 1 : s.armor.quality) : null;
  let color = qualityColor(q);
  let opacity = 1, emissive = 0x000000, emissiveIntensity = 1;
  if (s.propBlur) {
    // 桨盘模糊片（prop02_*/prop03_*）：游戏里是旋转模糊贴图，这里画成半透明灰，不再是实心正方形
    color = COL_BODY; opacity = PROP_BLUR_OPACITY;
  } else if (s.engine) {
    color = COL_ENGINE; emissive = COL_ENGINE_EM; emissiveIntensity = 0.45;
  } else if (isGhost(s)) {
    color = COL_BODY; opacity = 0.26;
  } else if (s.hex !== undefined && s.hex !== null) {
    // 骨架结构件示意盒：按类别上色（内构视图）
    color = s.hex; opacity = 0.92;
  } else if (s.era) {
    // 爆反/附加装甲块：默认实体渲染（多层爆反要一眼分得清层），半透明改由面板滑杆控制
    opacity = 1;
  } else if (layer === 'outer') {
    opacity = state.opts.opacity;
  } else if (layer === 'inner') {
    color = darken(color, 0.42);
  }
  const transparent = opacity < 0.995 || (!s.engine && isGhost(s));
  return { color, opacity, transparent, emissive, emissiveIntensity, layer };
}

function makeMaterial(s) {
  const st = styleOf(s);
  const m = new THREE.MeshStandardMaterial({
    color: st.color,
    metalness: 0.05,
    roughness: 0.72,
    flatShading: false,
    side: THREE.DoubleSide,
    transparent: st.transparent,
    opacity: st.opacity,
    depthWrite: !st.transparent,
    emissive: st.emissive,
    emissiveIntensity: st.emissiveIntensity,
    polygonOffset: true, polygonOffsetFactor: 1, polygonOffsetUnits: 1,
  });
  return m;
}

/* --------------------------------------------------------------- 网格装配 */
export function show(data) {
  clear();
  if (!state.renderer) throw new Error('3D 视图还没 mount');
  const verts = Float32Array.from(data.vertices);
  // 索引宽度要按**顶点数**选：顶点超过 65535 就必须 32 位（按索引个数选会溢出成花屏）
  const nv = verts.length / 3;
  const idx = nv > 65535
    ? Uint32Array.from(data.indices) : Uint16Array.from(data.indices);

  const geo = new THREE.BufferGeometry();
  geo.setAttribute('position', new THREE.BufferAttribute(verts, 3));
  geo.setIndex(new THREE.BufferAttribute(idx, 1));
  geo.computeVertexNormals();
  geo.computeBoundingSphere();

  state.submeshes = data.submeshes || [];
  state.structureOn = (window.__WT3D_STRUCT_ON !== false);
  state.baseColors = [];
  state.baseOpacity = [];
  state.vis = state.submeshes.map(s => !(s && s.structure) || state.structureOn);
  const mats = [];
  state.submeshes.forEach((s, i) => {
    const m = makeMaterial(s);
    const st = styleOf(s);
    state.baseColors[i] = st.color;
    state.baseOpacity[i] = st.opacity;
    mats.push(m);
    geo.addGroup(s.start, s.count, i);
  });
  state.materials = mats;

  const mesh = new THREE.Mesh(geo, mats);
  mesh.name = 'vehicle';
  state.mesh = mesh;
  state.geometry = geo;
  state.kind = String(data.kind || '').toLowerCase();
  state.scene.add(mesh);

  // 包围盒 + 物理原点（坦克=方向机中心/飞机=气动中心/舰船=吃水线，服务端算好传过来）
  const bb = new THREE.Box3().setFromBufferAttribute(geo.getAttribute('position'));
  state.bbox = bb;
  state.origin = (data.origin && data.origin.length >= 3)
    ? new THREE.Vector3(data.origin[0], data.origin[1], data.origin[2]) : null;
  applyVisibility();
  buildEraOutlines();
  resetView();
  return { triangles: idx.length / 3, groups: mats.length };
}

function viewCenter() {
  // 飞机：气动中心（WingPlane/Arm）常在机头附近（苏-27 x≈9.7，机头 13.8），
  // 拿它当观察中心会让整机显得歪/偏；飞机统一用包围盒中心，机翼保持水平。
  if ((state.kind === 'air' || state.kind === 'helicopter') && state.bbox) {
    return state.bbox.getCenter(new THREE.Vector3());
  }
  return state.origin ? state.origin.clone() : state.bbox.getCenter(new THREE.Vector3());
}

function focusView(dir) {
  if (!state.bbox) return;
  const c = viewCenter();
  const size = state.bbox.getSize(new THREE.Vector3());
  const radius = Math.max(size.x, size.y, size.z) * 0.62 + 1e-3;
  const dist = radius / Math.tan((state.camera.fov * Math.PI / 180) / 2) * 1.15;
  const d = dir.clone().normalize();
  state.camera.position.copy(c).addScaledVector(d, dist);
  // 动态适配大模型（舰船 100~250m）：相机最大距离和远景裁剪面跟着模型尺寸走，
  // 否则舰船会被 maxDistance=60 卡住、放不进 3D 框。
  state.controls.maxDistance = Math.max(60, dist * 4);
  state.camera.near = Math.max(0.02, dist * 0.005);
  state.camera.far = Math.max(500, dist * 20);
  state.camera.updateProjectionMatrix();
  state.controls.target.copy(c);
  state.controls.update();
}

export function resetView() {
  // 飞机：正前偏左、略俯视 → 机头朝观察者、机翼水平（默认视角摆正）
  if (state.kind === 'air' || state.kind === 'helicopter') {
    focusView(new THREE.Vector3(1.0, 0.22, 0.38));
    return;
  }
  focusView(new THREE.Vector3(0.92, 0.62, 0.78));   // 左前上方 3/4（坦克/舰船）
}

/* 六视图：绕物理原点（或包围盒中心）的正交视角。
   WT 世界坐标：x=前后（机长）、z=左右（翼展）、y=上下。 */
export function setView(name) {
  const D = {
    front:  [ 1, 0, 0],   // 正前（机头朝你）
    back:   [-1, 0, 0],   // 正后
    top:    [ 0, 1, 0],   // 顶视
    bottom: [ 0,-1, 0],   // 底视
    left:   [ 0, 0, 1],   // 左侧
    right:  [ 0, 0,-1],   // 右侧
  };
  const d = D[name];
  if (!d) return;
  focusView(new THREE.Vector3(d[0], d[1], d[2]));
}

export function setStructureMode(mode) {
  state.structureMode = (mode === 'solid' || mode === 'off') ? mode : 'wire';
  applyStructureMode();
  applyVisibility();
  return state.structureMode;
}

function applyStructureMode() {
  const mode = state.structureMode || 'wire';
  state.submeshes.forEach((sub, i) => {
    if (!sub || !sub.structure) return;
    const m = state.materials[i];
    if (!m) return;
    const interesting = (i === state.selected || i === state.hovered);
    const solid = (mode === 'solid') || interesting;
    m.wireframe = !solid;
    m.opacity = solid ? 1.0 : 0.85;
    m.transparent = !solid;
    m.depthWrite = solid;
  });
}

export function setAirStructureMode(on) {
  // 兼容旧接口：true→线框模式，false→隐藏
  state.airStructOn = !!on;
  setStructureMode(on ? 'wire' : 'off');
  state.submeshes.forEach((sub, i) => {
    if (!sub) return;
    const m = state.materials[i];
    if (!m) return;
    if (sub.structure) {
      m.opacity = 1.0; m.transparent = false; m.depthWrite = true;
    } else if (sub.role === 'part') {
      // 外壳：3D 背景是浅色（0xeef2f7），浅灰模型在 0.30 透明度下几乎与背景同色 → 用户"看不到外壳"。
      // 内构模式下改成偏深的蓝灰 + 0.62 半透明：轮廓清楚，又能透出内部结构；关闭时恢复原色/不透明。
      if (state.airStructOn) {
        // 有类别（平滑翼面/机身/装甲）→ 用它自己的类别色；其余外壳用偏深蓝灰保证在浅背景上可见
        m.color.setHex(sub.hex !== undefined && sub.hex !== null ? sub.hex : 0x7f93ad);
        m.opacity = 0.85;
        m.transparent = true; m.depthWrite = false;
      } else {
        const base = state.baseColors[i];
        if (base !== undefined) m.color.setHex(base);
        m.opacity = 1.0; m.transparent = false; m.depthWrite = true;
      }
    }
  });
  state.vis.forEach((v, i) => { const sub = state.submeshes[i]; if (sub && sub.structure) state.vis[i] = !!on; });
  if (state.materials) state.materials.forEach((m, i) => { if (m && state.vis[i] === false) m.visible = false; else if (m) m.visible = true; });
  applyVisibility();
  return true;
}

export function setStructureVisible(on) {
  state.structureOn = !!on;
  state.submeshes.forEach((s, i) => {
    if (s && s.structure) state.vis[i] = !!on;
  });
  applyVisibility();
}

export function clear() {
  if (state.mesh) {
    state.scene.remove(state.mesh);
    state.geometry.dispose();
    state.materials.forEach(m => m.dispose());
    state.mesh = null; state.geometry = null; state.materials = [];
    state.submeshes = []; state.vis = []; state.selected = -1; state.hovered = -1;
  }
  dropOutline('sel');
  dropOutline('hover');
  if (state.eraOutlines) {
    state.scene.remove(state.eraOutlines);
    state.eraOutlines.traverse(o => { if (o.material) o.material.dispose(); });
    state.eraOutlines = null;
  }
  state.edgeCache.forEach(g => { try { g.dispose(); } catch (e) { /* ignore */ } });
  state.edgeCache.clear();
  state.blink = null;
  state.bbox = null;
}

export function dispose() {
  clear();
  if (state.renderer) { state.renderer.dispose(); state.renderer = null; state.ready = false; }
}

/* --------------------------------------------------------------- 高亮 */
function paint(i) {
  const m = state.materials[i];
  if (!m) return;
  const _sub = state.submeshes[i];
  if (_sub && _sub.structure) {
    const interesting = (i === state.selected || i === state.hovered);
    const solid = (state.structureMode === 'solid') || interesting;
    m.wireframe = !solid;
    m.opacity = solid ? 1.0 : 0.85;
    m.transparent = !solid;
    m.depthWrite = solid;
  }
  const sel = i === state.selected;
  const hov = i === state.hovered && !sel;
  const transparent = state.baseOpacity[i] < 0.995 || isGhost(state.submeshes[i] || {});
  if (sel) {
    m.color.setHex(state.baseColors[i]);
    m.emissive.setHex(COL_SEL_EM);
    m.emissiveIntensity = 0.6;
    if (transparent) { m.opacity = HILITE_OPACITY; m.depthWrite = false; }
  } else if (hov) {
    m.color.setHex(COL_HOVER);
    m.emissive.setHex(COL_HOVER_EM);
    m.emissiveIntensity = 0.85;
    if (transparent) { m.opacity = Math.max(HILITE_OPACITY, state.baseOpacity[i]); m.depthWrite = false; }
  } else {
    m.color.setHex(state.baseColors[i]);
    m.emissive.setHex(isEngine(i) ? COL_ENGINE_EM : 0x000000);
    m.emissiveIntensity = isEngine(i) ? 0.45 : 1;
    m.opacity = state.baseOpacity[i];
    m.depthWrite = !transparent;
  }
}

function isEngine(i) { const s = state.submeshes[i]; return !!(s && s.engine); }

function hoverSub(i) {
  if (i === state.hovered) return;
  const old = state.hovered;
  state.hovered = (i === undefined || i === null) ? -1 : i;
  if (old >= 0) paint(old);
  if (state.hovered >= 0) paint(state.hovered);
  syncOutline('hover', state.hovered, COL_OUTLINE_HOVER, 0.95);
}

export function selectSub(i) {
  const old = state.selected;
  state.selected = (i === undefined || i === null) ? -1 : i;
  if (old >= 0) paint(old);
  if (state.selected >= 0) {
    paint(state.selected);
    state.blink = { i: state.selected, t0: performance.now() };   // 闪烁一次
  }
  syncOutline('sel', state.selected, COL_OUTLINE_SEL, 1.0);
  if (state.onPick) state.onPick(state.selected >= 0 ? state.submeshes[state.selected] : null, state.selected);
}

export function selectByName(partOrName) {
  if (!partOrName) { selectSub(null); return -1; }
  const key = String(partOrName).toLowerCase();
  const vis = i => state.vis[i] !== false;
  let i = state.submeshes.findIndex((s, k) => vis(k) && s.role === 'part' && String(s.part || '').toLowerCase() === key);
  if (i < 0) i = state.submeshes.findIndex((s, k) => vis(k) && String(s.part || '').toLowerCase() === key);
  if (i < 0) i = state.submeshes.findIndex((s, k) => vis(k) && String(s.name).toLowerCase() === key);
  if (i < 0) i = state.submeshes.findIndex(s => String(s.name).toLowerCase() === key);
  if (i >= 0) { selectSub(i); zoomToSub(i); }
  else selectSub(null);
  return i;
}

/* 缩放到某个子块（双击 / 面板按钮） */
export function zoomToSub(i) {
  const s = state.submeshes[i];
  if (!s || !s.bbox || !state.controls) return false;
  const c = new THREE.Vector3(
    (s.bbox[0][0] + s.bbox[1][0]) / 2,
    (s.bbox[0][1] + s.bbox[1][1]) / 2,
    (s.bbox[0][2] + s.bbox[1][2]) / 2);
  const size = new THREE.Vector3(
    Math.max(1e-3, s.bbox[1][0] - s.bbox[0][0]),
    Math.max(1e-3, s.bbox[1][1] - s.bbox[0][1]),
    Math.max(1e-3, s.bbox[1][2] - s.bbox[0][2]));
  const radius = Math.max(size.x, size.y, size.z) * 0.62 + 1e-3;
  const dist = Math.max(0.5, radius / Math.tan((state.camera.fov * Math.PI / 180) / 2) * 1.9);
  const dir = state.camera.position.clone().sub(state.controls.target).normalize();
  state.camera.position.copy(c).addScaledVector(dir, dist);
  state.camera.near = Math.max(0.02, dist * 0.02);
  state.camera.far = Math.max(60, dist * 14);
  state.camera.updateProjectionMatrix();
  state.controls.target.copy(c);
  state.controls.update();
  return true;
}

/* --------------------------------------------------------------- 轮廓线 */
/* 用 EdgesGeometry 给单个子块抽轮廓：位置属性与主网格共享，只复制这一段的索引。
 * 临时几何不渲染、也不 dispose（共享 position 的 buffer 不能被顺手删掉）。
 * 抽成 buildRangeEdges() 是为了能无头验证（selftest_js.py 用真 three.js 跑一遍）。 */
export function buildRangeEdges(geo, start, count, threshold = 22) {
  if (!geo || !count) return null;
  const src = geo.getIndex();
  const posAttr = geo.getAttribute('position');
  if (!src || !posAttr) return null;
  const sub = new Uint32Array(count);
  for (let k = 0; k < count; k++) sub[k] = src.getX(start + k);
  const tmp = new THREE.BufferGeometry();
  tmp.setAttribute('position', posAttr);
  tmp.setIndex(new THREE.BufferAttribute(sub, 1));
  try { return new THREE.EdgesGeometry(tmp, threshold); } catch (e) { return null; }
}

function edgesFor(i) {
  if (state.edgeCache.has(i)) return state.edgeCache.get(i);
  const s = state.submeshes[i], geo = state.geometry;
  if (!s || !geo || !s.count) return null;
  if (s.count / 3 > EDGE_MAX_TRIS) return null;
  const eg = buildRangeEdges(geo, s.start, s.count);
  if (!eg) return null;
  state.edgeCache.set(i, eg);
  if (state.edgeCache.size > EDGE_CACHE_MAX) {
    const keys = [...state.edgeCache.keys()].slice(0, EDGE_CACHE_MAX / 2);
    for (const k of keys) {
      const g = state.edgeCache.get(k);
      state.edgeCache.delete(k);
      if (g && g !== eg) { try { g.dispose(); } catch (e) { /* ignore */ } }
    }
  }
  return eg;
}

/* 爆反/附加装甲块（era 标记）的常驻描边：多层爆反要一眼分清层。
   用 EdgesGeometry 逐块抽轮廓渲染成细线；可见性变化时重建。 */
function buildEraOutlines() {
  if (state.eraOutlines) {
    state.scene.remove(state.eraOutlines);
    // 只释放 LineBasicMaterial；几何是 edgeCache 共享的 EdgesGeometry，不能顺手 dispose
    state.eraOutlines.traverse(o => { if (o.material) o.material.dispose(); });
    state.eraOutlines = null;
  }
  const grp = new THREE.Group();
  grp.name = 'era-outlines';
  let count = 0;
  state.submeshes.forEach((s, i) => {
    if (!s.era || state.vis[i] === false) return;
    const eg = edgesFor(i);
    if (!eg) return;
    const line = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({
      color: COL_ERA_EDGE, transparent: false, depthWrite: false,
    }));
    line.renderOrder = 15;
    line.frustumCulled = false;
    grp.add(line);
    count++;
  });
  state.scene.add(grp);
  state.eraOutlines = grp;
  return count;
}

function dropOutline(kind) {
  const key = kind === 'sel' ? 'outlineSel' : 'outlineHover';
  const cur = state[key];
  if (!cur) return;
  state.scene.remove(cur);
  cur.material.dispose();
  state[key] = null;
}

function syncOutline(kind, i, color, opacity) {
  const key = kind === 'sel' ? 'outlineSel' : 'outlineHover';
  const show = i >= 0 && state.vis[i] !== false;
  const eg = show ? edgesFor(i) : null;
  if (!eg) {
    if (state[key]) state[key].visible = false;
    return;
  }
  let cur = state[key];
  if (!cur) {
    cur = new THREE.LineSegments(eg, new THREE.LineBasicMaterial({
      color, transparent: true, opacity, depthWrite: false,
    }));
    cur.renderOrder = 20;
    cur.frustumCulled = false;
    state.scene.add(cur);
    state[key] = cur;
  } else {
    cur.geometry = eg;
    cur.material.color.setHex(color);
    cur.material.opacity = opacity;
    cur.visible = true;
    cur.renderOrder = 20;
  }
}

/* --------------------------------------------------------------- 筛选 */
function matchQuery(s, q) {
  if (!q) return true;
  const needle = q.toLowerCase();
  return [s.name, s.cn, s.part, s.group, s.layerLabel, s.bucketLabel, s.base]
    .some(v => v && String(v).toLowerCase().includes(needle));
}

export function isVisible(i) { return state.vis[i] !== false; }

/* 6 部位细分类（车体/炮塔/炮盾/附加/内部/其它）——与 index.html 的 kindOfSub 同一套规则：
 * 外部层 → 附加；内部层 → 内部；其它层 → 其它；车体层再按 bucket 分车体/炮塔/炮盾。
 * 放到这里是为了 visibleByRules 能在 node 里无头跑（selftest_js.py 会验）。 */
export function partKind(s) {
  if (!s) return 'other';
  const L = s.layer || 'other';
  if (L === 'outer') return 'shield';
  if (L === 'inner') return 'inner';
  if (L === 'struct') return 'struct';
  if (L === 'hull') {
    const b = s.bucket || 'other';
    return (b === 'hull' || b === 'turret' || b === 'mask') ? b : 'other';
  }
  return 'other';
}

/* 纯规则：给定子块与筛选选项，返回该不该画。抽成独立函数是为了能在 node 里
 * 无头验证（selftest_js.py 会 import 它跑一遍筛选逻辑）。 */
export function visibleByRules(s, o) {
  if (!s) return false;
  o = o || state.opts;
  if (s.state === 'destroyed' && !o.destroyed) return false;          // 残骸默认不画
  if (s.standInFor && o.destroyed) return false;                      // 显示残骸时，完好替身让位
  if (o.layers && o.layers[s.layer || 'other'] === false) return false;
  if (o.buckets && o.buckets[s.bucket || 'other'] === false) return false;
  if (o.kinds && o.kinds[partKind(s)] === false) return false;        // 6 部位细筛（装甲页 chips）
  if (o.onlyArmor && !s.armor) return false;                          // 只显示有装甲的
  if (isGhost(s) && !o.showBody) return false;                        // 隐藏车体底图
  if (!matchQuery(s, o.q || '')) return false;
  return true;
}

function computeVisible(i) {
  return visibleByRules(state.submeshes[i], state.opts);
}

export function applyVisibility() {
  let n = 0;
  for (let i = 0; i < state.submeshes.length; i++) {
    const v = computeVisible(i);
    state.vis[i] = v;
    const m = state.materials[i];
    if (m) m.visible = v;
    if (v) n++;
  }
  // 轮廓跟着可见性走
  if (state.outlineSel) state.outlineSel.visible = state.selected >= 0 && state.vis[state.selected] !== false;
  if (state.outlineHover) state.outlineHover.visible = state.hovered >= 0 && state.vis[state.hovered] !== false;
  buildEraOutlines();
  if (state.onFilter) state.onFilter({ visible: n, total: state.submeshes.length });
  return n;
}

export function setFilter(patch) {
  const o = state.opts;
  if (patch) {
    if (patch.layers) Object.keys(patch.layers).forEach(k => { o.layers[k] = !!patch.layers[k]; });
    if (patch.buckets) Object.keys(patch.buckets).forEach(k => { o.buckets[k] = !!patch.buckets[k]; });
    if (patch.kinds) Object.keys(patch.kinds).forEach(k => { o.kinds[k] = !!patch.kinds[k]; });
    if (patch.q !== undefined) o.q = String(patch.q || '').trim();
    if (patch.onlyArmor !== undefined) o.onlyArmor = !!patch.onlyArmor;
  }
  return applyVisibility();
}

export function setDestroyedVisible(v) {
  state.opts.destroyed = !!v;
  return applyVisibility();
}

export function visibleCount() {
  return state.vis.reduce((a, v) => a + (v ? 1 : 0), 0);
}

export function visibleIndices() {
  const out = [];
  for (let i = 0; i < state.vis.length; i++) if (state.vis[i]) out.push(i);
  return out;
}

/* 透明度滑杆（只作用于外部装甲；hover/选中时自动提到 0.9） */
export function setOpacity(v) {
  const val = Math.max(OPACITY_MIN, Math.min(OPACITY_MAX, Number(v) || OPACITY_DEFAULT));
  state.opts.opacity = val;
  state.submeshes.forEach((s, i) => {
    if ((s.layer || 'other') !== 'outer' || isGhost(s) || s.engine) return;
    state.baseOpacity[i] = val;
    const m = state.materials[i];
    if (!m) return;
    if (i === state.selected) m.opacity = HILITE_OPACITY;
    else if (i === state.hovered) m.opacity = Math.max(HILITE_OPACITY, val);
    else { m.opacity = val; m.depthWrite = val >= 0.95; }
    m.transparent = true;
  });
  return val;
}

/* 改完装甲质量后刷新颜色（只改非悬停/非选中的上色基准） */
export function setArmorQuality(partName, quality) {
  const key = String(partName || '').toLowerCase();
  const q = (quality === null || quality === undefined || quality === '') ? 1 : quality;
  let n = 0;
  state.submeshes.forEach((s, i) => {
    if (s.role !== 'part' && !s.part) return;
    if (String(s.part || '').toLowerCase() !== key) return;
    if (s.armor) s.armor.quality = quality;
    const st = styleOf(s);
    state.baseColors[i] = st.color;
    state.baseOpacity[i] = st.opacity;
    if (i !== state.selected && i !== state.hovered) state.materials[i].color.setHex(st.color);
    n++;
  });
  return n;
}

/* 只显示/隐藏车体底图粗块（真正的装甲部件不受影响） */
export function setBodyVisible(v) {
  state.opts.showBody = !!v;
  return applyVisibility();
}

export function stats() {
  const byLayer = {}, byBucket = {};
  LAYER_ORDER.forEach(k => { byLayer[k] = 0; });
  BUCKET_ORDER.forEach(k => { byBucket[k] = 0; });
  state.submeshes.forEach(s => {
    byLayer[s.layer || 'other'] = (byLayer[s.layer || 'other'] || 0) + 1;
    byBucket[s.bucket || 'other'] = (byBucket[s.bucket || 'other'] || 0) + 1;
  });
  return {
    total: state.submeshes.length,
    visible: visibleCount(),
    hidden: state.submeshes.length - visibleCount(),
    byLayer, byBucket,
    destroyed: state.submeshes.filter(s => s.state === 'destroyed').length,
    engine: state.submeshes.filter(s => s.engine).length,
    opacity: state.opts.opacity,
  };
}

export function info() {
  return {
    triangles: state.geometry ? state.geometry.index.count / 3 : 0,
    groups: state.materials.length,
    selected: state.selected,
    visible: visibleCount(),
  };
}

window.WT3D = {
  mount, show, clear, resetView, setView, selectSub, selectByName, zoomToSub,
  setArmorQuality, setOpacity, setDestroyedVisible, setBodyVisible, setFilter,
  applyVisibility, isVisible, visibleByRules, partKind, visibleCount, visibleIndices, stats,
  qualityColor, info, submeshAtFace, pickFromHits, buildRangeEdges,
  OPACITY_DEFAULT, OPACITY_MIN, OPACITY_MAX, HILITE_OPACITY,
  LAYER_ORDER, BUCKET_ORDER,
  get onPick() { return state.onPick; },
  set onPick(fn) { state.onPick = fn; },
  get onFilter() { return state.onFilter; },
  set onFilter(fn) { state.onFilter = fn; },
  get selected() { return state.selected >= 0 ? state.submeshes[state.selected] : null; },
  get selectedIndex() { return state.selected; },
  get options() { return state.opts; },
};
window.WT3D_READY = true;
