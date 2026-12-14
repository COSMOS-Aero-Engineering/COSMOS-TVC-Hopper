# 보고서 자료 묶음 (#490)

부원이 보고서를 쓸 때 쓰는 자료를 한곳에 모았다. 진행 과정, 시뮬레이션 결과, 벤치 시험 결과는 실제 기록이다. 아직 하지 않은 실물 실험은 **가상 예시 데이터**로 채웠다.

## 먼저 읽을 것: 실제와 가상의 구분

| 표시 | 뜻 | 보고서에 쓸 때 |
|---|---|---|
| **실제** | 실제로 한 작업, 실제로 계산하거나 잰 값 | 그대로 쓴다 |
| **가상** | 시뮬레이션 궤적에 잡음과 지연을 더해 만든 예시 | "예시" 또는 "예상값"이라고 밝히고 쓴다. 실측으로 쓰지 않는다 |

가상 데이터는 파일 이름에 `example`이 들어가고, 그림 오른쪽 위에 "가상 데이터(실측 아님)"가 적혀 있다. 실측값 폴더 `data/`(저장소 맨 위)에는 넣지 않는다.

## 문서

| 문서 | 내용 | 구분 |
|---|---|---|
| [01-timeline.md](01-timeline.md) | 2026-09부터 12-11까지 진행 과정과 시행착오 | 실제 |
| [02-simulation-results.md](02-simulation-results.md) | Stage 1 PD·PID·PPO 비교, Stage 2 착륙 결과 | 실제(시뮬레이션) |
| [03-bench-results.md](03-bench-results.md) | 12-10·12-11 빵판 벤치 시험(서보 4개, BNO085) | 실제(실측) |
| [04-example-experiments.md](04-example-experiments.md) | 실험 A 추력곡선, TC-3 PID와 RL 비교의 결과 도출 과정 | **가상** |

## 데이터와 그림

| 파일 | 구분 | 만드는 방법 |
|---|---|---|
| `data/sim_compare_metrics_2026-12-14.txt` | 실제(시뮬레이션) | `sim/sim_stage1/compare_metrics.py` 출력 그대로 |
| `data/example_thrust_curve.csv`, `figs/example_thrust_curve.svg` | 가상 | `make_example_data.py` |
| `data/example_tc3_{pd,pid,ppo}.csv`, `data/example_tc3_summary.csv`, `figs/example_tc3_response.svg` | 가상 | `make_example_data.py` |
| `figs/hopper_scaled_render.png` | 실제(CAD 렌더) | 축소판 CAD(#447) |

가상 데이터 다시 만들기(저장소 루트에서):

```
uv run --frozen --project . python docs/report-kit/make_example_data.py
```

난수 seed가 고정돼 있어서 같은 값이 다시 나온다.

## 실측으로 바꾸는 방법

1. 실험을 하면 측정값을 저장소 맨 위 `data/`에 CSV로 넣는다(이 폴더가 아니다).
2. `04-example-experiments.md`의 표에서 "가상" 열을 실측 열로 바꾼다. 계산 방법(맞춤식, 지표 정의)은 그대로 쓴다.
3. 그림은 실측 CSV로 다시 그린다. `make_example_data.py`의 `svg_plot()`을 그대로 쓸 수 있다.
4. 가상 파일은 지우지 말고 "실측 전 예측"으로 남긴다. 예측과 실측의 차이가 보고서의 좋은 분석 재료다.
