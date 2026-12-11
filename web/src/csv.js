// CSV 읽기 (데이터 계약: docs/design/02-web-dashboard-design.md §4).
// 컬럼은 순서가 아니라 헤더 이름으로 찾는다. 숫자가 아닌 칸·빈 칸(batt_v, rpm은 시뮬레이션에서 빈 칸)은 null.
import Papa from 'papaparse';

export const REQUIRED = ['t_ms', 'qw', 'qx', 'qy', 'qz'];
const NUMERIC = ['t_ms', 'phi', 'theta', 'psi', 'qw', 'qx', 'qy', 'qz', 'wx', 'wy', 'wz',
  'servo1', 'servo2', 'servo3', 'servo4', 'throttle', 'batt_v', 'rpm', 'reward',
  'px', 'py', 'pz', 'vx', 'vy', 'vz'];
// Stage 2 CSV의 세계 CG 위치(m, Z 위)와 속도(m/s). sim/stage2/__main__.py COLUMNS (#302).
export const POSITION = ['px', 'py', 'pz'];

function num(v) {
  if (v === undefined || v === null || String(v).trim() === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
}

// text: CSV 문자열. 돌려주는 값: { rows, missing, skipped, hasPosition }
// hasPosition: px, py, pz 열이 헤더에 모두 있다. 열은 있는데 어떤 행의 칸이 비면 그 행의 위치는 null이다(미복원).
// 열이 없으면(Stage 1, 벤치 로그) 위치 자체가 없는 로그다(결측). 두 경우를 화면에서 다르게 보인다.
export function parseLog(text) {
  const out = Papa.parse(text, { header: true, skipEmptyLines: true, transformHeader: (h) => h.trim() });
  const fields = out.meta.fields ?? [];
  const missing = REQUIRED.filter((c) => !fields.includes(c));
  const rows = [];
  let skipped = 0;
  for (const raw of out.data) {
    const row = { source: raw.source ?? null, mode: raw.mode ?? null };
    for (const c of NUMERIC) row[c] = num(raw[c]);
    if (REQUIRED.some((c) => row[c] === null)) { skipped += 1; continue; }
    rows.push(row);
  }
  rows.sort((a, b) => a.t_ms - b.t_ms);
  const hasPosition = POSITION.every((c) => fields.includes(c));
  return { rows, missing, skipped, hasPosition };
}
