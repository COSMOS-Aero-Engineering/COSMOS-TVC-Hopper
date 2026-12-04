// 로그 한 개의 요약값(#304). 화면 표와 tools/check_pose.mjs가 같이 쓴다. 값이 없으면 '-'.
const fmt = (v, digits) => (v === null || !Number.isFinite(v) ? '-' : v.toFixed(digits));

function max(values) {
  const xs = values.filter((v) => v !== null && Number.isFinite(v));
  return xs.length ? Math.max(...xs) : null;
}

// rows: parseLog의 rows. withPosition: px, py, pz 열이 있는 로그인지.
// 돌려주는 값(문자열): end_ms 마지막 행 시각, maxTiltDeg 최대 기울기(°, 기체 Z축이 세계 Z축에서 기운 각),
// maxDescent 최대 하강 속도(m/s, -vz), finalHeight 마지막 행의 CG 높이(m), maxOffset 최대 수평 거리(mm).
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
    maxDescent: withPosition ? fmt(max(rows.map((r) => (r.vz === null ? null : -r.vz))), 3) : '-',
    finalHeight: withPosition && last ? fmt(last.pz, 3) : '-',
    maxOffset: withPosition
      ? fmt(max(rows.map((r) => (r.px === null || r.py === null ? null : Math.hypot(r.px, r.py) * 1000))), 0) : '-',
  };
}
