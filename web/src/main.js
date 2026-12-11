// W-A 뼈대 (PRD #29): CSV를 읽어 프리미티브 호퍼를 시간에 맞춰 같은 자세로 재생한다.
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { parseLog } from './csv.js';
import { bodyToThreeQuat, bodyToThreeVec, exhaustOriginThree } from './frames.js';
import { buildHopper, poseVanes, STAGE2_CG_MM, VANE_COLORS } from './hopper.js';
import { lastValidPositions, max, min, summarize } from './compare.js';

const $ = (id) => document.getElementById(id);
// 반올림해서 0이 되는 작은 음수(-1e-12 등)는 "-0.0" 대신 "0.0"으로 쓴다
const deg = (r) => {
  if (r === null) return '-';
  const s = (r * 180 / Math.PI).toFixed(1);
  return s === '-0.0' ? '0.0' : s;
};

// ---------- 장면 ----------
const view = $('view');
const renderer = new THREE.WebGLRenderer({ antialias: true });
renderer.setPixelRatio(window.devicePixelRatio);
view.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.background = new THREE.Color(0xdfe4ea);
const camera = new THREE.PerspectiveCamera(45, 1, 1, 5000);
// 카메라: 기체 기준 앞-오른쪽-위에서 내려다본다
camera.position.copy(bodyToThreeVec(420, -380, 300));
const controls = new OrbitControls(camera, renderer.domElement);
controls.target.set(0, 30, 0);
controls.update();

// 카메라만 옮긴다. 기체 자세와 재생 위치를 유지해 같은 로그 행을 비교한다.
// 위치 재생 중이면 두 시점 모두 지금 기체 원점(hopper.position)을 기준으로 옮긴다.
function setCamera(below) {
  const at = hopper.position.clone();
  camera.position.copy(below ? bodyToThreeVec(35, -25, -210) : bodyToThreeVec(420, -380, 300)).add(at);
  controls.target.copy(below ? bodyToThreeVec(0, 0, -36) : new THREE.Vector3(0, 30, 0)).add(at);
  controls.update();
  $('camera-default').setAttribute('aria-pressed', String(!below));
  $('camera-below').setAttribute('aria-pressed', String(below));
}
$('camera-default').addEventListener('click', () => setCamera(false));
$('camera-below').addEventListener('click', () => setCamera(true));
VANE_COLORS.forEach((color, i) => {
  $(`vane-color-${i + 1}`).style.backgroundColor = `#${color.toString(16).padStart(6, '0')}`;
});

scene.add(new THREE.HemisphereLight(0xffffff, 0x666666, 2.2));
const sun = new THREE.DirectionalLight(0xffffff, 1.5);
sun.position.set(300, 600, 200);
scene.add(sun);
const grid = new THREE.GridHelper(800, 16, 0x888888, 0xbbbbbb);
grid.position.y = -140;
scene.add(grid);
scene.add(new THREE.AxesHelper(60)); // 빨강 = three X, 초록 = three Y(위), 파랑 = three Z

const { group: hopper, vanes } = buildHopper();
scene.add(hopper);
// 비교 로그(#304): 반투명 모델. 비교 CSV를 열었을 때만 보인다.
const { group: ghost, vanes: ghostVanes } = buildHopper({ ghost: true });
ghost.visible = false;
scene.add(ghost);
// 위치가 있는 로그(Stage 2)는 바닥면이 세계 z = 0이다. 자세만 있는 로그는 예전처럼 발 높이(-140 mm)에 둔다.
const GRID_FIXED_Y = -140;

function resize() {
  const w = view.clientWidth, h = view.clientHeight;
  renderer.setSize(w, h);
  camera.aspect = w / Math.max(h, 1);
  camera.updateProjectionMatrix();
}
window.addEventListener('resize', resize);
// 요약 표가 채워지면 창 크기는 그대로여도 #view 높이가 준다. 그때도 캔버스 크기를 맞춘다(그렇지 않으면 캔버스가 요약 표를 덮는다).
new ResizeObserver(resize).observe(view);
resize();

// ---------- 재생 ----------
let rows = [];
let hasPosition = false;
let main = null;  // 기준 로그: { rows, hasPosition, name }
let other = null; // 비교 로그: { rows, hasPosition, name, vanesValid }
let idx = 0;
let playing = false;
let playStartWall = 0;
let playStartT = 0;
// select에서 읽는다. Firefox는 새로고침할 때 select 값을 되살리므로 1로 고정하면 표시와 실제 배속이 다를 수 있다.
let speed = Number($('speed').value);
let vanesValid = true; // servo1..4가 모두 -1~1 안이면 true (02 문서 §4는 µs도 허용한다)
$('speed').addEventListener('change', (e) => {
  // 지금까지 재생한 시간을 이전 배속으로 계산해 기준점으로 삼는다. rows[idx].t_ms로 되돌리면 행 사이 시간이 사라진다.
  const now = performance.now();
  if (playing) { playStartT += (now - playStartWall) * speed; playStartWall = now; }
  speed = Number(e.target.value);
});

// 위치 표시: 열이 없으면 "열 없음"(결측), 열은 있는데 이 행이 비면 "미복원"이다.
function posText(r, withPosition) {
  if (!withPosition) return '열 없음(자세만)';
  if (r.px === null || r.py === null || r.pz === null) return '미복원';
  return [r.px, r.py, r.pz].map((v) => (v * 1000).toFixed(0)).join(', ');
}

// 위치가 있는 행이면 CG 위치에 맞춰 모델 원점(배기면)을 옮긴다. 위치가 비면 원점에 둔다.
// 장면 모드: 두 로그 중 하나라도 위치가 있으면 바닥면을 세계 z = 0에 둔다(worldMode).
// 그때 위치가 없는 로그는 CG를 착지 높이(rest)의 패드 중앙에 둔 것으로 그린다. 두 모델이 같은 바닥을 쓴다.
// 위치 열은 있는데 이 행만 비면(미복원) 그 행 이하에서 마지막으로 유효했던 위치에 둔다(lastValidPositions).
// 앞에 유효한 행이 없으면 착지 높이에 둔다. 탐색 순서나 앞서 연 파일에 따라 위치가 달라지지 않는다.
const REST_HEIGHT_M = (STAGE2_CG_MM[2] + 148) / 1000; // 패드 바닥 z = -148 mm (sim/stage2/model.py PAD_BOTTOM)
let worldMode = false;
function place(model, r, cg) {
  if (!worldMode) { model.position.set(0, 0, 0); return; }
  const [x, y, z] = cg ?? [0, 0, REST_HEIGHT_M];
  model.position.copy(exhaustOriginThree(r.qw, r.qx, r.qy, r.qz, x, y, z, STAGE2_CG_MM));
}

function updateWorldMode() {
  worldMode = Boolean((main && main.hasPosition) || (other && other.hasPosition));
  grid.position.y = worldMode ? 0 : GRID_FIXED_Y;
}

// 비교 로그에서 t_ms 이하의 마지막 행을 보인다. 공통 시간 밖이면 처음이나 마지막 행에 멈춘다.
function showOther(t) {
  if (!other || !other.rows.length) return;
  const rs = other.rows;
  let j = 0;
  while (j < rs.length - 1 && rs[j + 1].t_ms <= t) j += 1;
  const r = rs[j];
  ghost.quaternion.copy(bodyToThreeQuat(r.qw, r.qx, r.qy, r.qz));
  place(ghost, r, other.positions[j]);
  poseVanes(ghostVanes, other.vanesValid ? [r.servo1, r.servo2, r.servo3, r.servo4] : [null, null, null, null]);
  $('other-t').textContent = r.t_ms + (t > rs[rs.length - 1].t_ms ? ' (끝)' : '');
  $('other-pos').textContent = posText(r, other.hasPosition);
}

function show(i) {
  idx = Math.max(0, Math.min(i, rows.length - 1));
  const r = rows[idx];
  if (!r) return;
  hopper.quaternion.copy(bodyToThreeQuat(r.qw, r.qx, r.qy, r.qz));
  place(hopper, r, main.positions[idx]);
  poseVanes(vanes, vanesValid ? [r.servo1, r.servo2, r.servo3, r.servo4] : [null, null, null, null]);
  $('pos').textContent = posText(r, hasPosition);
  showOther(r.t_ms);
  $('t').textContent = r.t_ms;
  $('source').textContent = r.source ?? '미기록';
  $('mode').textContent = r.mode ?? '-';
  $('phi').textContent = deg(r.phi);
  $('theta').textContent = deg(r.theta);
  $('psi').textContent = deg(r.psi);
  $('throttle').textContent = r.throttle === null ? '-' : r.throttle.toFixed(2);
  [r.servo1, r.servo2, r.servo3, r.servo4].forEach((s, j) => {
    $(`servo${j + 1}`).textContent = s === null ? '-' : s.toFixed(3) + (vanesValid ? '' : ' (단위 미확인)');
  });
  $('seek').value = idx;
}

function load(text, name) {
  const res = parseLog(text);
  if (res.missing.length) {
    $('status').textContent = `${name}: 필요한 컬럼 없음 (${res.missing.join(', ')})`;
    return;
  }
  rows = res.rows;
  hasPosition = res.hasPosition;
  main = { rows, hasPosition, name, positions: hasPosition ? lastValidPositions(rows) : rows.map(() => null) };
  updateWorldMode();
  playing = false;
  $('play').textContent = '재생';
  $('play').disabled = $('seek').disabled = rows.length === 0;
  $('seek').max = Math.max(rows.length - 1, 0);
  vanesValid = !rows.some((r) => [r.servo1, r.servo2, r.servo3, r.servo4].some((s) => s !== null && Math.abs(s) > 1));
  $('status').textContent = `${name}: ${rows.length}행` + (res.skipped ? `, 건너뛴 행 ${res.skipped}` : '')
    + (vanesValid ? '' : ', servo 값이 -1~1 밖이라(µs로 보임) 베인을 중립에 둔다')
    + (hasPosition ? '' : ', 위치 열 없음: 자세만 재생');
  renderSummary();
  show(0);
  aimCamera();
  ghost.visible = Boolean(other && other.rows.length);
}

function loadOther(text, name) {
  const res = parseLog(text);
  if (res.missing.length) {
    $('status').textContent = `비교 ${name}: 필요한 컬럼 없음 (${res.missing.join(', ')})`;
    return;
  }
  const vanesOk = !res.rows.some((r) => [r.servo1, r.servo2, r.servo3, r.servo4].some((s) => s !== null && Math.abs(s) > 1));
  other = { rows: res.rows, hasPosition: res.hasPosition, name, vanesValid: vanesOk,
    positions: res.hasPosition ? lastValidPositions(res.rows) : res.rows.map(() => null) };
  // 기준 로그가 없으면 비교 모델을 자세를 맞출 시각이 없으므로 숨긴다.
  ghost.visible = res.rows.length > 0 && rows.length > 0;
  $('other-name').textContent = name;
  updateWorldMode();
  renderSummary();
  if (rows.length) { show(idx); aimCamera(); }
}

// 두 로그의 요약과 공통 시간(#304 판정 기준: 공통 시간에서 궤적과 성능 비교).
function renderSummary() {
  const logs = [['기준', main], ['비교', other]].filter(([, log]) => log);
  const body = $('summary-body');
  body.replaceChildren();
  for (const [label, log] of logs) {
    const m = summarize(log.rows, log.hasPosition);
    const tr = document.createElement('tr');
    const cells = [label, log.name, m.end_ms, m.maxTiltDeg, m.maxDescent, m.finalHeight, m.maxOffset];
    for (const c of cells) {
      const td = document.createElement('td');
      td.textContent = c;
      tr.appendChild(td);
    }
    body.appendChild(tr);
  }
  if (main && other && main.rows.length && other.rows.length) {
    const lo = Math.max(main.rows[0].t_ms, other.rows[0].t_ms);
    const hi = Math.min(main.rows.at(-1).t_ms, other.rows.at(-1).t_ms);
    $('common').textContent = hi >= lo ? `공통 시간 ${lo}-${hi} ms` : '공통 시간 없음';
  } else {
    $('common').textContent = '';
  }
}

// 위치가 있으면 궤적 전체가 보이게 카메라를 물린다. 없으면 기본 시점.
function aimCamera() {
  if (!worldMode || !rows.length) { setCamera(false); return; }
  const all = [...(main && main.hasPosition ? main.rows : []), ...(other && other.hasPosition ? other.rows : [])];
  const ys = all.map((r) => (r.pz === null ? null : r.pz * 1000));
  const hi = max(ys), lo = min(ys);
  const mid = hi === null ? 300 : (hi + lo) / 2;
  controls.target.copy(bodyToThreeVec(0, 0, mid));
  camera.position.copy(bodyToThreeVec(1100, -1000, mid + 500));
  controls.update();
}

$('file').addEventListener('change', async (e) => {
  const f = e.target.files[0];
  if (f) load(await f.text(), f.name);
});
$('sample').addEventListener('change', async (e) => {
  if (!e.target.value) return;
  const res = await fetch(import.meta.env.BASE_URL + e.target.value);
  load(await res.text(), e.target.value);
});
$('other-file').addEventListener('change', async (e) => {
  const f = e.target.files[0];
  if (f) loadOther(await f.text(), f.name);
});
$('other-sample').addEventListener('change', async (e) => {
  if (!e.target.value) return;
  const res = await fetch(import.meta.env.BASE_URL + e.target.value);
  loadOther(await res.text(), e.target.value);
});
$('seek').addEventListener('input', (e) => { playing = false; $('play').textContent = '재생'; show(Number(e.target.value)); });
$('play').addEventListener('click', () => {
  if (!rows.length) return;
  if (idx >= rows.length - 1) show(0);
  playing = !playing;
  $('play').textContent = playing ? '정지' : '재생';
  playStartWall = performance.now();
  playStartT = rows[idx].t_ms;
});

renderer.setAnimationLoop(() => {
  if (playing && rows.length) {
    // 벽시계 경과시간 × 배속으로 t_ms를 따라간다 (#29 작업 5: 1×, 0.25×)
    const target = playStartT + (performance.now() - playStartWall) * speed;
    let i = idx;
    while (i < rows.length - 1 && rows[i + 1].t_ms <= target) i += 1;
    if (i !== idx) show(i); // 0.25×에서는 여러 프레임 동안 같은 행이다
    if (i >= rows.length - 1) { playing = false; $('play').textContent = '재생'; }
  }
  controls.update();
  renderer.render(scene, camera);
});
