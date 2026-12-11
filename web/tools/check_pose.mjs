// 뷰어의 자세와 베인 표시를 숫자로 검사한다. 브라우저 없이 Node로 돈다.
// 실행: npm run check   (web/ 폴더에서). 하나라도 실패하면 exit 1.
//
// 1. 축 판정 (PRD #29 판정 기준 3): axis-test.csv의 theta+20, phi+20, psi+20 행에서 FWD, LEFT 끝이 기대대로 움직인다.
// 2. 자세 전 구간: 예제 CSV 모든 행에서 뷰어가 쓰는 쿼터니언 회전이 같은 행의 phi, theta, psi로 따로 계산한
//    ZYX 회전 R = Rz(psi)·Ry(theta)·Rx(phi)와 같다. 화면 숫자(CSV 값 × 180/π)만 대조하면 3D 자세는 검사하지 못한다.
// 4. Stage 2 위치(#304): 모델 원점(배기면)에서 R·cg를 더하면 CSV의 CG 위치로 돌아온다. 착륙 마지막 행에서 패드 바닥이 바닥면(z = 0)에 있다.
// 5. 위치 열이 없는 로그는 hasPosition = false(결측)로 읽는다.
// 3. 베인: servo = ±1에서 판이 스파(반경 방향 축) 둘레로 10° 돌고, 아래 끝이 시뮬레이션 측력의 반대쪽으로 간다.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as THREE from 'three';
import { parseLog } from '../src/csv.js';
import { lastValidPositions, summarize } from '../src/compare.js';
import { bodyToThreeQuat, bodyToThreeVec, exhaustOriginThree } from '../src/frames.js';
import { buildHopper, poseVanes, STAGE2_CG_MM, VANE_ALPHA_MAX_DEG } from '../src/hopper.js';

const samples = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', 'public', 'samples');
const toBody = (v) => new THREE.Vector3(v.x, -v.z, v.y);
let failed = 0;
function check(ok, msg) {
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${msg}`);
  if (!ok) failed += 1;
}
function load(name) {
  const res = parseLog(fs.readFileSync(path.join(samples, name), 'utf8'));
  if (res.missing.length || res.skipped) throw new Error(`${name}: missing ${res.missing}, skipped ${res.skipped}`);
  return res.rows;
}
// 기체 좌표 벡터 b를 CSV 한 행의 쿼터니언으로 돌린 결과(기체 좌표)
const viewerRotate = (r, b) => toBody(bodyToThreeVec(...b).applyQuaternion(bodyToThreeQuat(r.qw, r.qx, r.qy, r.qz)));
// 같은 행의 오일러각으로 따로 계산한 결과
function eulerRotate(r, b) {
  const m = new THREE.Matrix4().makeRotationZ(r.psi)
    .multiply(new THREE.Matrix4().makeRotationY(r.theta))
    .multiply(new THREE.Matrix4().makeRotationX(r.phi));
  return new THREE.Vector3(...b).applyMatrix4(m);
}

// 1. 축 판정
const axis = load('axis-test.csv');
const at = (mode) => axis.find((r) => r.mode === mode);
const s20 = Math.sin(THREE.MathUtils.degToRad(20));
const fwdTheta = viewerRotate(at('theta+20'), [1, 0, 0]);
check(Math.abs(fwdTheta.z + s20) < 1e-5, `theta+20: FWD 끝 z = ${fwdTheta.z.toFixed(4)} (기대 -${s20.toFixed(4)}, 아래로)`);
const leftPhi = viewerRotate(at('phi+20'), [0, 1, 0]);
check(Math.abs(leftPhi.z - s20) < 1e-5, `phi+20: LEFT 끝 z = ${leftPhi.z.toFixed(4)} (기대 +${s20.toFixed(4)}, 위로)`);
const fwdPsi = viewerRotate(at('psi+20'), [1, 0, 0]);
check(Math.abs(fwdPsi.y - s20) < 1e-5 && Math.abs(fwdPsi.z) < 1e-5,
  `psi+20: FWD 끝 y = ${fwdPsi.y.toFixed(4)} (기대 +${s20.toFixed(4)}, 위에서 볼 때 반시계)`);

// 2. 자세 전 구간
for (const name of ['axis-test.csv', 'sim-pd-nodr-s0.csv', 'stage2-pd-s1000.csv', 'stage2-ppo-residual-s1000.csv']) {
  const rows = load(name);
  let worst = 0;
  for (const r of rows) {
    for (const b of [[1, 0, 0], [0, 1, 0], [0, 0, 1]]) {
      worst = Math.max(worst, viewerRotate(r, b).distanceTo(eulerRotate(r, b)));
    }
  }
  // CSV가 유효숫자 6자리라 1e-5 안에서 같으면 같은 회전이다
  check(worst < 1e-5, `${name}: ${rows.length}행 쿼터니언 회전 = ZYX 오일러 회전 (최대 차이 ${worst.toExponential(1)})`);
}

// 3. 베인
const { group, vanes } = buildHopper();
const NAMES = ['FWD', 'LEFT', 'AFT', 'RIGHT'];
const RADIAL = [[1, 0, 0], [0, 1, 0], [-1, 0, 0], [0, -1, 0]].map((v) => new THREE.Vector3(...v));
// hopper_aviary.py: tau_x = (F1+F3)·l, tau_y = -(F2+F4)·l → servo > 0이면 베인 1·3은 +Y, 2·4는 +X로 민다
const FORCE = [[0, 1, 0], [1, 0, 0], [0, 1, 0], [1, 0, 0]].map((v) => new THREE.Vector3(...v));
function edges(i) {
  group.updateMatrixWorld(true);
  const plate = vanes[i].children[0];
  plate.geometry.computeBoundingBox();
  const bb = plate.geometry.boundingBox;
  const p = (x, y) => toBody(new THREE.Vector3(x, y, 0).applyMatrix4(plate.matrixWorld));
  return { top: p(0, bb.max.y), bottom: p(0, bb.min.y), inner: p(bb.min.x, 0), outer: p(bb.max.x, 0) };
}
const alpha = THREE.MathUtils.degToRad(VANE_ALPHA_MAX_DEG);
poseVanes(vanes, [0, 0, 0, 0]);
const rest = vanes.map((_, i) => edges(i));
for (const s of [1, -1]) {
  for (let i = 0; i < 4; i += 1) {
    const servos = [0, 0, 0, 0];
    servos[i] = s;
    poseVanes(vanes, servos);
    const e = edges(i);
    const r0 = rest[i];
    // 스파 위의 점(안쪽·바깥 끝 중앙)은 움직이지 않는다 = 반경 방향 축 둘레 회전
    const sparFixed = e.inner.distanceTo(r0.inner) < 1e-9 && e.outer.distanceTo(r0.outer) < 1e-9;
    // 아래 끝(뒷전)은 측력 반대쪽으로 h·sin(alpha), 위로 h·(1 - cos(alpha)) 간다 (h = 시위/2)
    const h = (r0.top.z - r0.bottom.z) / 2;
    const move = e.bottom.clone().sub(r0.bottom);
    const want = FORCE[i].clone().multiplyScalar(-s * h * Math.sin(alpha))
      .add(new THREE.Vector3(0, 0, h * (1 - Math.cos(alpha))));
    const okMove = move.distanceTo(want) < 1e-3 * Math.max(1, want.length()) && Math.abs(move.dot(RADIAL[i])) < 1e-9;
    check(sparFixed && okMove,
      `베인 ${i + 1} ${NAMES[i]} servo=${s > 0 ? '+1' : '-1'}: 아래 끝 이동 (${move.toArray().map((n) => n.toFixed(2)).join(', ')}) mm`
      + `, 기대 (${want.toArray().map((n) => n.toFixed(2)).join(', ')}), 스파 고정 ${sparFixed}`);
  }
}

// 4. Stage 2 위치
// 패드 중심: sim/stage2/model.py pad_centers + cg (r = 180 mm, 45° 계열, z = -140 mm), 반지름 8 mm
const PADS = [45, 135, 225, 315].map((a) => {
  const t = THREE.MathUtils.degToRad(a);
  return [180 * Math.cos(t), 180 * Math.sin(t), -148];
});
function padWorst(rows) {
  let worst = 0;
  for (const r of rows) {
    const q = bodyToThreeQuat(r.qw, r.qx, r.qy, r.qz);
    const origin = exhaustOriginThree(r.qw, r.qx, r.qy, r.qz, r.px, r.py, r.pz, STAGE2_CG_MM);
    for (const p of PADS) {
      const viewer = toBody(origin.clone().add(bodyToThreeVec(...p).applyQuaternion(q)));
      const rel = [p[0] - STAGE2_CG_MM[0], p[1] - STAGE2_CG_MM[1], p[2] - STAGE2_CG_MM[2]];
      const want = eulerRotate(r, rel).add(new THREE.Vector3(r.px * 1000, r.py * 1000, r.pz * 1000));
      worst = Math.max(worst, viewer.distanceTo(want));
    }
  }
  return worst;
}
// 크게 기운 자세(20°)에서도 같은지: axis-test.csv의 자세에 임의 위치를 붙여 본다.
const tilted = load('axis-test.csv').map((r) => ({ ...r, px: 0.1, py: -0.2, pz: 0.5 }));
check(padWorst(tilted) < 1e-3, `axis-test.csv 자세 + 임의 위치: ${tilted.length}행 패드 위치(뷰어) = p + Rzyx·(pad - cg) (최대 차이 ${padWorst(tilted).toExponential(1)} mm)`);
for (const name of ['stage2-pd-s1000.csv', 'stage2-ppo-residual-s1000.csv']) {
  const res = parseLog(fs.readFileSync(path.join(samples, name), 'utf8'));
  check(res.hasPosition, `${name}: 위치 열(px, py, pz)을 읽는다`);
  // 뷰어 경로(쿼터니언 + exhaustOriginThree)로 놓은 패드 위치를, 같은 행의 오일러각으로 따로 만든
  // ZYX 회전으로 계산한 패드 위치와 대조한다: pad_world = p + Rzyx·(pad - cg). 원점 식을 되돌리는 검사가 아니다.
  check(padWorst(res.rows) < 1e-3, `${name}: ${res.rows.length}행 패드 위치(뷰어) = p + Rzyx·(pad - cg) (최대 차이 ${padWorst(res.rows).toExponential(1)} mm)`);
  const r = res.rows.at(-1);
  const origin = exhaustOriginThree(r.qw, r.qx, r.qy, r.qz, r.px, r.py, r.pz, STAGE2_CG_MM);
  const lowest = Math.min(...PADS.map((p) => origin.clone().add(bodyToThreeVec(...p).applyQuaternion(bodyToThreeQuat(r.qw, r.qx, r.qy, r.qz))).y));
  check(Math.abs(lowest) < 3, `${name}: 마지막 행 가장 낮은 패드 바닥 높이 ${lowest.toFixed(2)} mm (기대 0 ± 3)`);
  // 화면에 그리는 모델 자체의 가장 낮은 점. 위 검사는 패드 좌표만 보므로 모델에 발 범퍼가 없어도 통과했다.
  const model = buildHopper().group;
  model.position.copy(origin);
  model.quaternion.copy(bodyToThreeQuat(r.qw, r.qx, r.qy, r.qz));
  const drawnLowest = new THREE.Box3().setFromObject(model, true).min.y;
  check(Math.abs(drawnLowest) < 3, `${name}: 마지막 행 그린 모델의 가장 낮은 점 ${drawnLowest.toFixed(2)} mm (기대 0 ± 3)`);
  const m = summarize(res.rows, true);
  // 비행 중 최대 하강 속도다. 착지 순간 속도(강한 접촉 문턱 0.45 m/s)와 다르다.
  check(Number(m.maxDescent) > 0 && Number(m.end_ms) === r.t_ms,
    `${name}: 요약 최대 하강 속도 ${m.maxDescent} m/s, 최대 기울기 ${m.maxTiltDeg}°, 끝 ${m.end_ms} ms`);
}

// 최대 기울기(쿼터니언으로 계산)가 오일러 cos(phi)·cos(theta)로 따로 계산한 값과 같은지
{
  const rows = load('axis-test.csv');
  const euler = Math.max(...rows.map((r) => Math.acos(Math.min(1, Math.cos(r.phi) * Math.cos(r.theta))) * 180 / Math.PI));
  const got = Number(summarize(rows, false).maxTiltDeg);
  check(Math.abs(got - euler) < 0.01, `axis-test.csv: 최대 기울기(쿼터니언) ${got}° = 오일러 계산 ${euler.toFixed(2)}°`);
}

// 5. 위치 열이 없는 로그
for (const name of ['axis-test.csv', 'sim-pd-nodr-s0.csv']) {
  const res = parseLog(fs.readFileSync(path.join(samples, name), 'utf8'));
  check(!res.hasPosition && summarize(res.rows, false).finalHeight === '-', `${name}: 위치 열 없음(자세만), 요약 높이 '-'`);
}
const blank = parseLog(['t_ms,qw,qx,qy,qz,px,py,pz', '0,1,0,0,0,,,'].join('\n'));
check(blank.hasPosition && blank.rows[0].px === null, '위치 열은 있고 칸이 빈 행은 위치 null(미복원)로 읽는다');

// 미복원 행은 그 행 이하의 마지막 유효 위치를 쓴다. 앞에 유효한 행이 없으면 null(착지 높이에 그림).
{
  const gaps = parseLog(['t_ms,qw,qx,qy,qz,px,py,pz', '0,1,0,0,0,,,', '20,1,0,0,0,0.1,0,0.5',
    '40,1,0,0,0,,,', '60,1,0,0,0,0.2,0,0.6', '80,1,0,0,0,,,'].join('\n')).rows;
  const got = JSON.stringify(lastValidPositions(gaps));
  const want = JSON.stringify([null, [0.1, 0, 0.5], [0.1, 0, 0.5], [0.2, 0, 0.6], [0.2, 0, 0.6]]);
  check(got === want, `미복원 행 위치는 탐색 순서와 관계없이 그 행 이하의 마지막 유효 위치 ${got}`);
}

// 상승만 있는 로그의 최대 하강 속도는 음수가 아니라 0이다.
{
  const up = parseLog(['t_ms,qw,qx,qy,qz,px,py,pz,vz', '0,1,0,0,0,0,0,0.2,0.5', '20,1,0,0,0,0,0,0.21,0.5'].join('\n')).rows;
  const m = summarize(up, true).maxDescent;
  check(m === '0.000', `상승만 있는 로그: 최대 하강 속도 ${m} m/s (기대 0.000)`);
}

// 행이 아주 많은 로그(200,000행)에서도 요약이 멈추지 않는다. 행은 합성 값이다.
{
  const many = Array.from({ length: 200000 }, (_, i) => ({ t_ms: i, qw: 1, qx: 0, qy: 0, qz: 0, px: 0, py: 0, pz: i / 1e5, vz: -0.1 }));
  let ok = true;
  try { summarize(many, true); } catch (e) { ok = false; }
  check(ok, '합성 200,000행 로그의 요약 계산이 RangeError 없이 끝난다');
}

if (failed) {
  console.log(`\n${failed}개 실패`);
  process.exit(1);
}
console.log('\n모두 통과');
