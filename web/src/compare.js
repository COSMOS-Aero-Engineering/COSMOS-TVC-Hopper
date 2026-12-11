// 로그 한 개의 요약값(#304). 화면 표와 tools/check_pose.mjs가 같이 쓴다. 값이 없으면 '-'.
const fmt = (v, digits) => (v === null || !Number.isFinite(v) ? '-' : v.toFixed(digits));

// Math.max(...xs)는 값마다 함수 인자를 하나씩 쓴다. 행이 수십만 개면 RangeError로 멈추므로 반복문으로 찾는다.
export function max(values) {
  let best = null;
  for (const v of values) {
    if (v !== null && Number.isFinite(v) && (best === null || v > best)) best = v;
  }
  return best;
}

export function min(values) {
  const m = max(values.map((v) => (v === null ? null : -v)));
  return m === null ? null : -m;
}

// 행마다 그 행 이하에서 마지막으로 유효했던 CG 위치 [px, py, pz](m)를 돌려준다. 앞에 유효한 행이 없으면 null.
// 미복원 행(위치 칸이 빔)을 탐색 순서와 관계없이 같은 곳에 그리려고 불러올 때 한 번 계산한다.
export function lastValidPositions(rows) {
  let last = null;
  return rows.map((r) => {
    if (r.px !== null && r.py !== null && r.pz !== null) last = [r.px, r.py, r.pz];
    return last;
  });
}

// rows: parseLog의 rows. withPosition: px, py, pz 열이 있는 로그인지.
// 돌려주는 값(문자열): end_ms 마지막 행 시각, maxTiltDeg 최대 기울기(°, 기체 Z축이 세계 Z축에서 기운 각),
// maxDescent 최대 하강 속도(m/s, -vz, 상승만 있으면 0), finalHeight 마지막 행의 CG 높이(m), maxOffset 최대 수평 거리(mm).
export function summarize(rows, withPosition) {
  // 기체 Z축과 세계 Z축 사이 각. 쿼터니언에서 바로 구한다: cos = 1 - 2(qx² + qy²)(단위 쿼터니언).
  // 오일러 열이 없는 벤치 로그에도 쓴다. ZYX에서는 cos(phi)·cos(theta)와 같은 값이다.
  const tilt = max(rows.map((r) => {
    const n = r.qw * r.qw + r.qx * r.qx + r.qy * r.qy + r.qz * r.qz;
    const c = 1 - 2 * (r.qx * r.qx + r.qy * r.qy) / n;
    return Math.acos(Math.max(-1, Math.min(1, c))) * 180 / Math.PI;
  }));
  const last = rows.at(-1);
  return {
    end_ms: last ? String(last.t_ms) : '-',
    maxTiltDeg: fmt(tilt, 2),
    maxDescent: withPosition ? fmt(max(rows.map((r) => (r.vz === null ? null : Math.max(0, -r.vz)))), 3) : '-',
    finalHeight: withPosition && last ? fmt(last.pz, 3) : '-',
    maxOffset: withPosition
      ? fmt(max(rows.map((r) => (r.px === null || r.py === null ? null : Math.hypot(r.px, r.py) * 1000))), 0) : '-',
  };
}
