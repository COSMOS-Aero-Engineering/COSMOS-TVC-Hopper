# 제어 파이프라인 심화 설계 — PID·RL 아키텍처, 3D 시뮬레이션, 온보드 이식

COSMOS PRJ-01. **이 문서가 "PID/RL 제어를 정확히 어떻게 만들고 어떻게 실기에 올리는가"의 단일 진실
소스다.** `sim/sim_stage1/`(현재 구현)이 최종 목표가 아니라 **파이프라인이 도는지 확인하는 PoC**라는
점, 그리고 그 다음 단계(3D 물리엔진 전환·아키텍처 선택·온보드 배포)가 여태 문서화가 안 돼 있었다 —
이 문서가 그 공백이다.

**이 문서가 생긴 이유(2026-09-18)**: 부장이 "이 프로젝트는 이미 대학급 수준이니 PID·RL도 수준급으로
만들 생각"이라며 심화 리서치(§7의 출처)를 제공, `sim_stage1`을 최종 답이 아니라 테스트 단계로 재정의.
아래는 그 리서치를 **직접 검증하고**(§7에 검증 상태 표시) COSMOS 기체에 맞게 구조화한 것.

> **튜토리얼이 아니다.** "어떻게 설치하고 어떻게 코딩하는지"는 여기 없다 — 그건 다음 단계(부장 표현:
> "일단 튜토리얼 만드는 건 재껴두고"). 이 문서는 **뭘 선택하고 왜, 뭘 아직 검증 안 했고 누가 언제
> 검증할지**를 정하는 설계도다. 소프트웨어팀 차장이 이 문서를 읽고 §8(팀 행동항목)부터 시작하면 된다.

---

## 0. 이 문서가 대체·흡수하는 것 (중복 제거)

같은 얘기가 여러 파일에 흩어져 있던 걸 여기 하나로 모았다. 아래 파일들은 이제 **이 문서로 링크만**
걸고, 본문은 각자 원래 역할만 남긴다.

| 기존 위치 | 있던 내용 | 처리 |
|---|---|---|
| `AGENTS.md` "PID vs RL 비교 실험 프로토콜" | 비교 철학 4문단 | 원칙 한 문단만 남기고 상세는 이 문서 §3으로 이동 |
| `00-hopper-master-design.md` §9 | obs(12)/act(4) 스펙 — **rev B 잔재라 실제 코드(6/5차원)와 이미 어긋나 있었음** | 이 표 삭제, 이 문서 §4로 대체(정확한 스펙 + Stage별 구분) |
| `sim/README.md` | Stage 1을 "구현 완료"로만 서술, 최종 목표처럼 읽힘 | "PoC, 최종 아님" 한 줄 추가 + 이 문서로 링크 |
| `docs/design/02-web-dashboard-design.md` §2 산출물 C | RL 시뮬 3D와 웹뷰어 3D의 경계가 흐릿했음 | §2.1(아래)에서 명확히 구분 |

---

## 1. 목표 재확인

- **Stage 1(`sim/sim_stage1/hopper_aviary.py`, 완료)은 파이프라인 검증용 PoC다.** numpy로 직접 적분한
  단순화 모델 — 실제 물리 신뢰도가 낮고(공력 lumped 근사, 서보 동특성 기본 끔(#161), 충돌·접촉 없음), 목적은
  "SB3·gymnasium 연동이 우리 기체 상태/액션 구조로 정상 동작하는가"였을 뿐이다. **이 자체를 최종 학습
  결과로 쓰지 않는다** — 이미 `sim/README.md`·`hopper_aviary.py` 주석에도 명시돼 있던 원칙을 여기서
  다시 못박는다.
- **진짜 목표**: 실물 CAD/치수를 반영한 **3D 강체 물리엔진** 기반 시뮬레이션에서 학습하고, 학습된
  정책을 실제 온보드 비행 컴퓨터(Teensy 4.0)에 이식해서 baseline(PID/LQR)과 정량 비교한다 — 이게
  `AGENTS.md`가 원래부터 약속한 것과 같은 목표이되, **더 깊은 리서치·검증을 거쳐 실행**한다.
- 3D는 두 군데서 쓰인다 — **혼동하지 말 것**:

### 1.1 두 개의 "3D" — RL 훈련용 물리엔진 vs 웹 뷰어

| | RL 훈련용 3D 물리엔진 (이 문서) | 웹 3D 뷰어 (`02-web-dashboard-design.md`) |
|---|---|---|
| 역할 | **물리를 계산**한다(충돌·강체동역학·공력) — RL이 학습하는 대상 | 이미 계산된 로그(CSV)를 **그대로 재생**한다 — 물리 연산 없음 |
| 언제 쓰나 | 학습 중(팀 PC에서, 보통 GUI 없이 헤드리스로 수백만 스텝) | 시험 후/발표 시 결과를 보여줄 때 |
| 기술 | Python + PyBullet(또는 그 위 프레임워크, §2) | JavaScript + Three.js |
| 입력 | RL 액션 → 물리엔진이 다음 상태 계산 | CSV의 이미 기록된 자세값 → 그대로 회전만 |
| 공유 자산 | **같은 3D 모델(URDF/mesh)을 재사용 가능** — `cad/print_parts/*.stl`을 URDF가 감싸는 것과 Three.js가 불러오는 것, 소스 메쉬가 같다 | 위와 동일 |

**한 줄 규칙**: 물리 계산이 필요하면 이 문서(§2)의 시뮬레이터, 그냥 보여주기만 하면 `02번 문서`의
웹 뷰어. 3D 모델 파일은 CAD 트랙이 한 번만 만들면 양쪽에서 재사용한다.

---

## 2. 시뮬레이션 스테이지 로드맵 (재정의)

### Stage 1 — numpy 커스텀 env (완료, PoC로 유지)

- `sim/sim_stage1/hopper_aviary.py`. **버리지 않는다** — 물리엔진보다 100~1000배 빠르고 의존성이
  없어서, 알고리즘/보상함수 아이디어를 빠르게 스모크테스트하는 용도로 Stage 2 이후에도 계속 쓸모 있다
  (예: "이 보상항이 방향이 맞나"를 3D 엔진 돌리기 전에 여기서 먼저 확인).

### Stage 2 — 3D 물리엔진 전환 (신규 목표, 착수 전)

**후보 비교** — `AGENTS.md`가 2026-09-14에 gym-pybullet-drones를 이미 한 번 검토·기각했다(이유: 모터
4개 대칭배치 믹싱 공식이 `_physics()`/`_dynamics()`에 하드코딩돼 있어 모터1+베인4 구조를 넣으려면
포크 수준 수정 필요, 소스코드 직접 확인 후 판단). **이번에도 같은 기준(소스 직접 확인)으로 재검토했다.**

| 후보 | 물리엔진 | 검증 상태(2026-09-18) | 판단 |
|---|---|---|---|
| **PyFlyt** (`jjshoots/PyFlyt`) | PyBullet | **문서 확인함(WebFetch로 공식 문서 읽음), 소스코드 레벨 검증은 아직** — `Motors`·`Gimbals`(짐벌/TVC)·`LiftingSurfaces`(공력면, 베인에 대응 가능)를 **모듈로 조합**해 "임의 구성의 UAV"를 만드는 구조라고 문서에 명시돼 있음(biplane·quadcopter·rocket 등). 내장 `Rocket` 드론 타입도 있음. | **가장 유망한 1순위 후보** — gym-pybullet-drones가 기각된 이유(하드코딩된 대칭 믹싱)가 여기엔 없어 보임(모듈형이라). **단, "보여 보인다"와 "실제로 된다"는 다르다 — §8 행동항목대로 팀이 `PyFlyt/core/drones/` 소스를 직접 읽고 EDF 1개+베인4 구성이 정말 포크 없이 되는지 확인 후 확정할 것.** |
| **gym-pybullet-drones** | PyBullet | 기각 유지(2026-09-14 검토, `AGENTS.md` 참고) | 재검토 안 함 — PyFlyt가 이미 이 문제를 모듈화로 풀어놓은 것으로 보여서 우선순위 낮음 |
| **커스텀 PyBullet + URDF 직접 구현** | PyBullet(raw) | 검증 불필요(우리가 직접 짜는 것) | PyFlyt가 막히면(§8) 이게 폴백 — PyBullet은 저수준 API가 자유로워서 "모터1+베인4"를 처음부터 우리 식대로 짤 수 있음. 단, 접촉·공력·모터 동역학을 전부 손으로 구현해야 해서 개발 비용 가장 큼 |

**CAD→물리엔진 자산 경로(이미 있는 파이프라인 재사용)**:
```
cad/hopper_params.scad(OpenSCAD, 정본)
   → STL export(cad/print_parts/, 이미 있는 워크플로 — cad/print_parts/README.md)
   → URDF 작성(STL을 <mesh>로 감싸고 <inertial>에 sim/sim_stage1/params.yaml의 mass/Jxx/Jyy/Jzz를 그대로 기입)
   → PyBullet이 URDF를 로드
```
**새 CAD 도구가 필요한 게 아니다** — 이미 확정된 `hopper_params.scad`와 실측 질량속성을 XML 한 겹으로
감싸는 작업이다. STL export가 아직 안 된 상태(`cad/README.md` 참고)이므로 **Stage 2 착수의 실질적
선행조건은 STL export 완료**.

### Stage 3 — Sim-to-Real

- Stage 2에서 학습한 정책을 §6(온보드 배포)으로 실기에 올리고, `00-hopper-master-design.md` §11
  시험카드(TC-3~TC-5)로 baseline과 비교. 이 단계 자체는 기존 계획과 동일 — 새로울 것 없음.

---

## 3. 제어 아키텍처 — 직접비교(Swap) vs Residual RL

두 가지 서로 다른 질문에 서로 다른 구조가 맞는다. **섞어서 생각하면 안 된다.**

| | 직접비교(Swap) — 현재 비교 방식(`AGENTS.md` §프로젝트 한눈에) | Residual RL — 리서치가 제안한 구조 |
|---|---|---|
| 질문 | "PID가 나은가 RL이 나은가?" (발표에서 이미 약속한 핵심 질문) | "실기에서 안전하게, 성능을 더 짜낼 수 있는가?" |
| 구조 | 제어 블록을 **통째로 교체** — 한 런은 순수 PID, 다른 런은 순수 RL 정책 | `output = PID_output + RL_Δ` — RL은 PID가 이미 만든 출력 위에 **보정치만** 더함 |
| 장점 | 결과가 "PID vs RL" 프레이밍과 정확히 일치, 발표 스토리 그대로 씀, 구현 단순 | RL이 발산해도 PID가 베이스를 잡고 있어 더 안전, sim-to-real 격차에 강함(RL이 배워야 할 몫이 작음) |
| 단점 | RL이 처음부터 전부 배워야 해서 sim-to-real 격차에 더 취약 | "AI가 사람보다 나은가"라는 원래 질문과 프레이밍이 어긋남(RL 단독 성능을 안 보여줌) |
| **권장** | **Phase A(우선)** — 학기 핵심 산출물은 이거다. `semester-roadmap.md` Week 7–8이 이 구조 기준 | **Phase B(여유 시 확장)** — Phase A 완료 후, "그럼 더 안전한 실전 버전은?"이라는 후속 질문으로 붙이면 발표에서 오히려 깊이를 더해줌 |

**결론**: 지금 로드맵(`semester-roadmap.md`)은 안 바꾼다 — Phase A(직접비교)가 기본 경로. Residual RL은
Week 9(여유 주차)의 확장 옵션으로 `semester-roadmap.md` §3 Week 9 표에 추가해뒀다.

---

## 4. State / Action Space — 스테이지별로 다르다

`00-hopper-master-design.md` §9의 낡은 12차원/4차원 표(rev B 잔재, 실제 코드와 이미 안 맞았음)는
**폐기하고 이 표가 정본이다.**

### Stage 1 (구속, 자세만) — 이미 구현된 그대로

```
관측 obs (8): [phi, theta, sin_psi, cos_psi, wx, wy, wz, throttle]   — 롤·피치 + sin·cos(요) + 바디 각속도 + 변화율 제한 뒤 스로틀(#186, #347)
행동 act (5): [a1, a2, a3, a4, throttle]          — 베인4 + 스로틀
```
요각은 #347부터 sin·cos 두 값으로 넣는다. ±π에서 값이 끊기지 않고 `observation_space` 안에 있다. 그 전에는 감지 않은 psi 하나를 넣어 7차원이었다.
위치를 안 재는 이유: 만능조인트로 구속돼 있어 위치가 상수다(재도 정보량이 0). 이 스펙은 그대로 유지.

### Stage 2/3 (자유비행, 위치·속도 포함) — 리서치 제안 채택

```
상태 S = [px,py,pz, vx,vy,vz, qw,qx,qy,qz, wx,wy,wz, θ_vane1..4]   (16차원)
행동 A = [Δα1,Δα2,Δα3,Δα4, T_throttle]                              (5차원, Residual RL이면 Δ, 직접비교면 절대값)
```

- 쿼터니언(qw,qx,qy,qz)을 쓰는 이유: 오일러각은 짐벌락(θ=±90°) 특이점이 있음 — Stage 1은 소각도
  근처만 다뤄서 문제없었지만, Stage 2/3는 큰 자세 변화를 다룰 수 있어 쿼터니언이 안전하다.
- **위치·속도(px,py,pz,vx,vy,vz)는 STAGE 3+ 센서(VL53L1X ToF + PMW3901 광류, BOM B7/B8)가 붙어야
  실기에서 측정 가능** — `00-hopper-master-design.md` BOM 계획과 이미 맞물려 있다. Stage 2 시뮬레이션
  자체는 (센서 없이) 물리엔진이 위치를 그냥 알려주므로 먼저 진행 가능, **실기 이식은 그 센서가 붙은
  뒤에나 의미 있다** — 순서를 착각하지 말 것.
- 베인 현재각(θ_vane1..4)을 상태에 포함하는 이유: 서보에 지연(§5)이 있어서, "명령한 각도"와 "실제
  각도"가 다를 수 있다 — 정책이 그 차이를 알아야 더 정확히 제어할 수 있다.

---

## 5. Domain Randomization — 현재 구현과의 갭

`sim/sim_stage1/params.yaml`의 `domain_rand` 블록(현재값)과 리서치 제안값을 대조한 표. **이미
`00-hopper-master-design.md` §9 rev B 표에 "서보지연 20~60ms"가 언급돼 있었는데, 실제로 코드에 구현된
적이 없다** — 발견한 갭이라 여기 기록해둔다.

| 파라미터 | 현재(`params.yaml`) | 리서치 제안 | 반영 상태 | 비고 |
|---|---|---|---|---|
| 질량·관성(Jxx/Jyy/Jzz) | ±30% | — | 구현됨 | 유지 |
| 베인 모멘트암 | ±15% | — | 구현됨 | 유지 |
| 추력계수 Kf | ±20% | — | 구현됨 | 유지 |
| **CG 오프셋** | **±3mm** | **±5~15mm** | 구현은 됐으나 **범위가 리서치 제안보다 좁음** | 조립 공차를 실측(§8-4, `01-avionics-integration-final.md` §8.2)한 뒤 그 실측 오차 범위로 다시 정할 것 — 지금 3mm는 근거 없는 임시값 |
| **서보 반응 지연** | **구현, 기본 끔**(`servo.enabled`, #161) | **20~60ms** | 1차 지연 0.05 s(추정) + 속도 상한 600°/s + 데드밴드 0.45°(MG90S 판매 사양). 랜덤화하지 않는다 | 실측(TC-2) 뒤 켤지 정한다. 켜도 실제 베인각은 관측에 없다(MG90S는 위치 피드백이 없다). 결과는 `modelling-notes-ch3.md` §3 "베인 서보 동특성" |
| **바람 외란/돌풍** | 미구현 | 무작위 외란 토크 | STAGE 1(구속)엔 불필요, STAGE 2/3(자유비행)에 필요 | 구속 시험은 실내·저속이라 우선순위 낮음 — Stage 2 물리엔진 전환 시 검토 |
| **추력 감쇄(배터리 전압강하)** | 미구현 | 배터리 전압에 따른 추력 저하 | 권장 추가 | `01-avionics-integration-final.md` §3.2 전류예산과 연동 가능(전압 새그 실측치 있으면 그대로 반영) |

---

## 6. 온보드 배포 경로 (Sim-to-Real 이식)

`00-hopper-master-design.md` §8.1-7("`control_hover()`의 `output = K * error;` 한 줄을 정책망 추론
호출로 교체")이 **어떻게** 되는지를 여기서 구체화한다.

### 6.1 경로 두 가지

| 경로 | 방법 | 장점 | 단점 |
|---|---|---|---|
| **A. ONNX → TFLite Micro** | PyTorch/SB3로 학습한 PPO Actor를 ONNX export → TFLite Micro 런타임으로 Teensy에서 추론 | 표준 툴체인, 모델 구조 바뀌어도 재작업 적음 | TFLite Micro 라이브러리 의존성 추가, 빌드 복잡도 ↑ |
| **B. 수동 C++ 행렬곱** | 학습된 가중치(작은 MLP, 예: 은닉층 2개×64노드)를 배열로 export → Teensy에서 직접 forward pass(행렬곱 몇 줄) | **의존성 없음**, 코드가 30~50줄 수준, 디버깅 쉬움 | 모델 구조 바뀔 때마다 손으로 다시 export |

**조사 결과(2026-09-18, WebSearch로 확인)**: TFLite Micro는 Teensy 4.0에서 커뮤니티 예제로 이미
동작 확인됨(MNIST 추론 등), 작은 MLP 기준 서브-밀리초(1ms 미만) 추론이 보고됨. 우리 정책망은 그보다도
훨씬 작을 가능성이 높아(관측 6~16차원, 행동 5차원) **경로 B(수동 구현)도 충분히 현실적** — 오히려
학생 팀에게는 "왜 이게 동작하는지 눈으로 보이는" 경로 B가 디버깅·이해 측면에서 유리할 수 있다.
**권장: 경로 B를 먼저 시도, 안 풀리면 경로 A로.**

### 6.2 제어 루프 주기

작은 MLP는 10~50µs 수준 추론이 가능하다는 근거가 있어(§7 원 리서치 + 위 조사), Teensy 4.0(600MHz)
기준 **100Hz 이상 제어 루프**가 무리 없이 나온다 — 스톡 SolidGeek 코드의 제어 루프 주기와 비교해
병목이 안 됨을 확인할 것(`firmware/reference/SingleRotorUAV/src/control.cpp` 루프 주기 실측, Stage 3
착수 시).

---

## 7. 참고 오픈소스 — 검증 상태 명시

부장이 제공한 리서치 목록을 **직접 확인(WebFetch/WebSearch)한 결과**. "검증상태" 컬럼이 이 문서의
신뢰도를 결정하는 부분이니 꼭 읽을 것 — 링크만 보고 적어놓은 게 아니라 실제로 열어봤다.

| 프로젝트 | 용도 | 검증 상태 | 가져올 것 | 주의점 |
|---|---|---|---|---|
| [`jjshoots/PyFlyt`](https://github.com/jjshoots/PyFlyt) | Stage 2 물리엔진 1순위 후보 | 공식 문서 확인함(§2 표) | `Motors`/`Gimbals`/`LiftingSurfaces` 모듈 조합, 내장 `Rocket` 드론, Gymnasium 표준 API | **소스코드(`PyFlyt/core/drones/`) 직접 확인 전까지 미확정** — §8 행동항목 |
| `utiasDSL/gym-pybullet-drones` | (기각됨) | 2026-09-14 소스 직접 확인 완료(`AGENTS.md`) | — | 재검토 안 함, PyFlyt로 대체 검토 중 |
| [`alxndrTL/Landing-Starships`](https://github.com/alxndrTL/Landing-Starships) | 랜딩 RL 참고 | 검색 확인함 — **Unity ML-Agents(C#) 기반, 우리 Python/PyBullet 스택과 안 맞음** | 보상함수 설계 아이디어만(코드 재사용 불가) | 3D 물리엔진 후보에서 제외 — 개념 참고용으로만 |
| [`ibiscp/Rocket-Lander`](https://github.com/ibiscp/Rocket-Lander) | 랜딩 RL 참고 | 확인함 — **2D Box2D 게임(OpenAI Gym LunarLander 계열), 3D 아님** | 상태공간·보상함수 설계 패턴(속도·거리·각도·연료·접지 항) | 원 리서치가 "VTVL Hopper 3D"로 분류했는데 **정정 — 이건 3D가 아니다**, 물리엔진 후보 아님 |
| [`TVC-Hopper/tvc-hopper`](https://github.com/TVC-Hopper/tvc-hopper) | 비행소프트웨어 아키텍처 | 확인함 — SPP 프로토콜 기반 텔레메트리(호스트/서버/뷰어 3계층), MATLAB 시각화 | FSM(상태머신) 설계 패턴, 텔레메트리 계층 구조 아이디어 | 서버가 Raspberry Pi 전제 — 우리는 ESP32라 그대로 이식은 안 되고 **구조만** 참고 |
| `tomkuttler/TVC-Rocket-Flight-Code` | Teensy 서보 제어 초기 참고 | 원 리서치 그대로(직접 재확인 안 함) | 서보 각도 리미터·데드밴드 처리 패턴 | 2축 짐벌 대상 코드 — 우리는 베인4라 믹서 구조는 다름, 리미터 패턴만 |
| **[`UrosKukovic/TVC_Self_Landing_Rocket`](https://github.com/UrosKukovic/TVC_Self_Landing_Rocket)** *(이번에 새로 발견)* | **STAGE 3(위치제어) 설계 최우선 참고** | 상세 확인함(WebFetch 2회) | 90mm EDF 단일모터 + **실제 비행 성공**(호버→강하→소프트랜딩, 착지속도 50~100mm/s). **센서스택이 우리 BOM과 사실상 동일**: BNO085 IMU + ToF(우리는 VL53L1X, 이쪽은 TeraRanger) + **PMW3901 광류(BOM B8과 정확히 일치)**. 캐스케이드 PID(내부 자세루프 + 외부 고도·수평속도루프) + 2D 칼만필터. STM32F411(100Hz) + ESP32-S3 센서허브 | 착지속도 벤치마크 수치, 캐스케이드 제어 구조, 칼만필터 융합 방식 | **액추에이션이 다르다** — 이쪽은 노즐이 통째로 기우는 2축 짐벌(서보4개, push-pull 링키지)이지, 우리처럼 고정 EDF+배기 베인4 방식이 아니다. 믹서·CAD는 못 가져옴, **제어/센서 아키텍처만** 가져올 것. **라이선스 CC BY-NC**(비영리) — 교육용 참고는 문제없으나 코드를 그대로 베끼면 출처 표기 필요 |

---

## 8. 팀 행동항목 (아직 안 정한 것 — 이 문서가 대신 결정하지 않음)

| # | 항목 | 누가 | 언제 |
|---|---|---|---|
| 1 | **PyFlyt 소스코드(`PyFlyt/core/drones/`, `PyFlyt/core/abstractions/`) 직접 읽고 EDF1+베인4 구성이 포크 없이 되는지 확인** (2026-10-15 확인: 기본 `LiftingSurface`는 제트 속도를 쓰지 않아 그대로는 불가. 직접 만든 제트 베인 부품을 조합하는 방향, [`rl-open-source-survey.md`](rl-open-source-survey.md) §3) — 안 되면 §2의 "커스텀 PyBullet+URDF" 폴백으로 | 소프트웨어팀(RL 담당) | Stage 2 착수 전(`semester-roadmap.md` 상 여유 있을 때, 늦어도 baseline 확정 전) |
| 2 | CAD→URDF 변환 실제 작성 — `cad/print_parts/` STL export 완료가 선행조건 | 소프트웨어팀 + 기구팀 연결 | STL export 완료 후 |
| 3 | Residual RL(§3 Phase B) 착수 여부 | 부장 + 소프트웨어팀 | Phase A(직접비교) 완료 후, 여유 시간 보고 |
| 4 | 온보드 배포 경로 A(TFLite Micro) vs B(수동 C++) 확정 | 소프트웨어팀(펌웨어 연동 담당) | 학습된 정책이 처음 나온 뒤 |
| 5 | CG 오프셋 도메인랜덤화 범위(§5) — 실측 조립오차로 갱신 | 기구팀 실측 → 소프트웨어팀 반영 | 조립 후(`01-avionics-integration-final.md` §8.2 CG 측정과 동시) |
| 6 | 서보 반응지연 실측 — 20~60ms가 우리 MG90S 직결구동에도 맞는 범위인지 확인 | 기구·전자팀(TC-2) | TC-2(베인 힌지모멘트 실측) 시 같이 측정 |

---

## 9. 관련 문서

| 문서 | 관계 |
|---|---|
| [`00-hopper-master-design.md`](00-hopper-master-design.md) §8·§11 | RL 이식 지점(§8.1-7), 시험카드(TC-3~5) — 이 문서 §6·§3이 그 지점의 구체 구현 |
| [`02-web-dashboard-design.md`](02-web-dashboard-design.md) §1.1 | 이 문서 §1.1과 대응 — "두 개의 3D" 경계 정의는 양쪽 문서에 같은 표로 들어있음(의도적 — 어느 쪽을 먼저 읽어도 헷갈리지 않게) |
| [`../../sim/README.md`](../../sim/README.md) | Stage 1(PoC) 구현 상세 — 이 문서 §2가 그다음 단계 |
| [`../../sim/sim_stage1/params.yaml`](../../sim/sim_stage1/params.yaml) | §5 갭 분석의 대상 파일 |
| [`../execution/semester-roadmap.md`](../execution/semester-roadmap.md) | 이 문서의 §2·§3 방향이 실제 주차에 어떻게 배치되는지(RL 트랙 확장에 따른 일정 영향은 그 문서 §0.2 참고) |

---
*신규 문서 — 다음 갱신은 §8-1(PyFlyt 소스 검증) 결과가 나온 시점, 또는 Stage 2 물리엔진이 실제로
확정된 시점.*
