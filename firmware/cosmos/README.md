# firmware/cosmos/ — 우리 팀의 Teensy 펌웨어

`firmware/reference/SingleRotorUAV/`(SolidGeek 원본 vendor-copy, 손대지 않음)에서 필요한 드라이버를
그대로 복사해 쓰는 단위 테스트 스케치들 + (나중에) 전체 통합 펌웨어.

**2026-09-19: Arduino IDE → PlatformIO(VSCode) 전환 완료.** SW팀 개발환경이 오늘부로 PlatformIO
기준으로 바뀌었다. 현재 네 `platformio.ini`는 Teensy 개발 플랫폼을 6.0.0으로 고정한다. 외부 라이브러리를
선언하는 `lib_deps`와는 다른 설정이다. `pio run`으로 CI에 연결하며 `sim/`(Python)과 같은 VSCode에서 작업할 수
있다. 각 폴더가 이제 **독립된 PlatformIO 프로젝트**다
(`platformio.ini` + `src/`) — Arduino IDE의 "스케치 폴더 안 .h/.cpp만 같이 컴파일" 제약이 없어져서
드라이버 파일을 여러 폴더에 복사해둘 필요가 원래는 없지만, 지금은 vendor-copy 추적성 유지 목적으로
그대로 두고 있다(나중에 `lib/`로 통합 검토 가능).

## 현재 있는 것

폴더 8개가 각각 독립된 PlatformIO 프로젝트다. CI(`.github/workflows/ci.yml`의 firmware job)는 `policy_bench`를 뺀
일곱 프로젝트를 `pio run`으로 빌드한다. `policy_bench`는 Git에서 제외한 생성 헤더가 있어야 빌드된다(CI 적용은 #408). `servo_bench`는 Teensy 코어에 들어 있는 Servo 라이브러리를 쓰므로 복사한 드라이버가 없다. 복사한 드라이버 파일은 `firmware/reference/SingleRotorUAV/src/`의 같은 이름
파일과 내용이 같다(2026-10-18 `diff`로 확인). 예외: `imu_test/src/BNO080.cpp`는 `beginSPI()`의 중괄호 누락을 고치고 제품 ID 응답의 채널(제어 채널)과 길이(드라이버가 읽는 14바이트 이상)도 확인해서 원본과 다르다(#297). 고친 동작은 `python tasks.py bno080`이 PC에서 검사한다(`imu_test/host_test/`). I2C만 쓰는 `imu_test_i2c`의 사본은 `beginSPI()`를 부르지 않아서 원본 그대로 둔다.

| 폴더 | 내용 | 복사한 드라이버 | 대응 실험 |
|---|---|---|---|
| `imu_test/` | BNO085 자세값(Roll/Pitch/Yaw)을 도 단위로 시리얼에 출력한다. 최종 설계의 SPI 배선(CS=10, MOSI=11, MISO=12, SCK=13, INT=21, RST=20, PS0=22, PS1=3.3V)을 쓴다. 배선표는 `src/imu_test.ino` 첫 부분에 있다 | `BNO080.h/.cpp` | 실험 B(IMU 브링업) |
| `imu_test_i2c/` | BNO085가 살아 있는지 4선 I2C(3V·G·SDA=18·SCL=19)로만 확인하는 브링업 스케치다. I2C 버스를 스캔해서 0x4A나 0x4B에 붙고, 못 찾으면 2초마다 다시 스캔한다. 붙은 뒤에는 `imu_test`와 같은 형식으로 자세값을 출력한다 | `BNO080.h/.cpp` | 실험 B(IMU 브링업)의 I2C 사전 확인(SPI 배선 전), #28 IMU 축·부호 측정 |
| `throttle_serial/` | 시리얼 명령으로 ESC 하나에 DShot600 스로틀을 낸다(ESC 신호선 = 핀 8). `arm` 명령 뒤에만 출력한다. 기본 상한은 DShot 600(27.6 %)이고, `limit <퍼센트>` 명령으로 ARMED 상태에서만 한 번에 10 %p씩 최대 100 %까지 올릴 수 있다(#237, 실물 확인 전). 올린 상한은 stop, 워치독, 재 `arm`, USB 시리얼 연결 끊김(DTR 내림) 때 기본값으로 돌아간다. 상한 값(10 %p, 100 %)은 부장 승인 전 제안값이다. 상승 램프는 20 %/s다. ARMED이고 목표 스로틀이 0보다 클 때 3초 넘게 유효한 명령이 없으면 워치독이 즉시 정지하고 DISARM한다. 빈 줄 Enter나 `stop`은 출력을 즉시 0으로 하고 DISARM한다. 다시 출력하려면 `arm`부터 다시 보낸다 | `dshot.h/.cpp` | 실험 C(DShot 모터 제어), 실험 A(추력곡선)·TC-0의 스로틀 소스 |
| `servo_bench/` | 시리얼로 서보 번호(1-4)와 펄스폭(µs)을 받아 그 서보를 움직인다(서보 1-4 = 핀 2-5, #448). 명령을 받은 서보는 끄기 전까지 펄스를 계속 내므로 여러 개가 함께 힘을 쓸 수 있다. 2개 이상은 UBEC 전원으로 돌린다. 켠 직후에는 펄스를 내지 않고 첫 명령부터 출력한다. 펄스폭은 1000-2000 µs로 제한하고(범위 밖은 한계값으로 바꾸며 `# CLAMP` 출력), 번호·숫자 오류는 거부한다. 빈 줄 Enter나 `off`는 모든 펄스를 끈다. 혼 없는 서보, EDF·ESC 미연결로 시험한다 | 없음(Teensy 코어의 Servo) | 서보 보정(#243), 베인 응답 실측(#202) |
| `policy_bench/` | PPO Actor 추론 256회의 평균·최대 시간과 메모리 크기를 USB 시리얼에 출력한다. 가중치 헤더 `include/actor_data.h`는 `sim/deployment/check_parity.py`가 PC 비교를 통과한 뒤 만든다. 구동 핀 코드가 없다. 자세한 내용은 [README](policy_bench/README.md) | 없음 | #291, 보드 실행 시간 #292 |
| `rc_bench/` | RC 수신기 PWM 5채널(CH1 스로틀=18, CH2 롤=19, CH3 피치=23, CH4 요=1, CH5 킬=9) 펄스폭을 인터럽트로 읽어 `D,<millis>,<ch1>..<ch5>,<OK\|KILL>,<throttle_out_us>` 한 줄로 출력한다. CH5가 1500 µs 미만이거나, CH5 유효 펄스가 3초 넘게 없거나, 부팅 직후 아직 못 받았으면 `KILL`이고 스로틀 출력은 0이다. **모터·ESC·서보를 구동하지 않는다**(스로틀 출력은 시리얼에 찍는 숫자뿐이다). 수신기 5 V 신호는 레벨시프터를 거쳐 연결한다. 판정 로직은 `src/rc_logic.h`. 1500 µs 기준은 실제 조종기로 정할 값이다 | 없음 | 브링업 P3(01 문서 §10), #248 |
| `phase1/` | PHASE 1 롤 PD. BNO085(I2C, SDA=18·SCL=19) 회전 벡터의 롤을 읽어 서보 1개(핀 2)에 `1500 + 4×롤 + 2×롤속도` µs를 낸다(1500±100 µs로 제한). IMU 보고가 500 ms 없으면 서보 출력을 끄고 IMU를 다시 초기화한다. 출력 `D,<millis>,<roll_deg>,<servo_us>`. 게인과 부호는 #238·#243 전 가정값이다. 모터·ESC 미연결 | `BNO080.h/.cpp`(`imu_test_i2c` 사본에 I2C 수신 실패 처리 한 곳만 더함, #257) | PHASE 1(#257) |

## 확인 상태 (날짜는 행마다 적는다)

빌드, 실물 업로드, 실물에서 확인한 출력을 스케치마다 따로 적는다. 한 스케치의 실물 확인을 다른 스케치나
다른 배선의 확인으로 넓혀 읽지 않는다. `imu_test_i2c`의 I2C 확인은 `imu_test`의 SPI 배선을 확인한 것이
아니다. `throttle_serial`은 ESC 없이 Teensy에서만 확인했다. 실제 ESC의 DShot 동작은 아직 확인하지 않았다.

| 폴더 | 빌드 | 실물 업로드 기록 | 실물에서 확인한 것 | 아직 확인하지 않은 것 |
|---|---|---|---|---|
| `imu_test/` | 성공 | 없음 | 없음 | SPI 배선의 실물 동작 전체. PR #18은 만능기판 납땜 때 확인한다고 적었다. 핀 표와 01 문서 §2.2의 사람 대조는 #89 |
| `imu_test_i2c/` | 성공 | 2026-10-15, PR #18(작성자 `MINBBBB1201`) | 주소 0x4B에서 BNO085 인식, Roll·Pitch·Yaw 출력(PR #18). 짧은 손 시험에서 Yaw는 돌린 각도보다 작게 변했다(#28 §2) | IMU 축·부호 판정, Game Rotation Vector 비교(#28 §4) |
| `throttle_serial/` | 성공 | 2026-10-15, PR #19(작성자 `MINBBBB1201`). 2026-10-17, `kwon6789`(#24 dry-run 댓글) | ESC·모터 없이 시리얼 명령만 확인: arm 전 거부, 상한 초과 거부, 램프, 3초 워치독 정지, 빈 줄 정지(PR #19, #24 3-7번) | 실제 ESC·모터 반응, 핀 8의 DShot 파형, USB 분리 때 정지(#24 1·2·8번). #24 dry-run의 원시 로그는 아직 main의 `data/`에 없다 |
| `servo_bench/` | 성공(2026-10-31, 서버, PlatformIO Core 6.2.0) | 2026-12-09, `MINBBBB1201`(#448 이전 펌웨어) | 이전 펌웨어(서보 1-2)로 핀 2 하나에 SG90 4개를 차례로 꽂아 1200-1800 µs 왕복과 1500 µs 정지를 눈으로 확인했다(USB 전원, 혼 없음). 명령 해석은 호스트에서 가짜 Servo로도 확인했다 | #448 펌웨어의 실물 동작, 핀 3·4·5의 출력, 서보 4개 동시 구동과 Teensy 재부팅 여부, 실제 펄스폭(#279, #450) |
| `rc_bench/` | 성공 | 없음 | 없음. 판정 로직(`rc_logic.h`)만 PC에서 g++로 경계값을 확인했다(이슈 #248) | 수신기와 조종기로 읽은 5채널 펄스폭, 실제 킬 스위치 동작, CH5 기준값, 수신기 전원 끊김 때의 동작, 레벨시프터 배선(후속 #275) |
| `phase1/` | 성공(2026-12-11, macOS, platform teensy 6.0.0) | 없음 | 없음 | 업로드, 기울였을 때 서보가 롤을 줄이는 방향인지(부호), 게인, IMU 끊김 때 서보 끄기와 재초기화(#257) |
| `policy_bench/` | 성공(2026-11-18, 서버, platform teensy 6.0.0. CI 밖) | 없음 | 없음. PC에서 같은 추론 코드의 출력을 SB3와 비교했다(seed 0-199, 최대 오차 6.56e-7) | 보드 실행 시간과 실제 메모리 사용(#292) |

- 빌드 "성공"은 2026-10-18 서버(Linux x86_64, PlatformIO Core 6.2.0, platform teensy 6.0.0)에서 앞 세 프로젝트
  모두 `pio run`이 `SUCCESS`로 끝난 결과다. CI도 PR마다 같은 빌드를 돌린다. 빌드 성공은 실물 동작을 뜻하지
  않는다.
- `rc_bench`의 빌드 "성공"은 2026-10-31 같은 서버에서 `pio run`이 `SUCCESS`로 끝난 결과다.
- 업로드 방법별 실물 확인 상태는 아래 "빌드·업로드"에 있다.
- 기록: 2026-09-19 PlatformIO로 처음 빌드했을 때 `imu_test`가 컴파일되지 않았다. 인자 없는 `BNO080 imu;`를
  썼는데 `BNO080.h`에는 핀 4개를 받는 생성자만 있었다(#11에서 고침). 지금 `imu_test`는 SPI 핀 4개를 생성자에
  넘긴다(#13). `imu_test_i2c`는 `BNO080 imu(255, 255, 255, 255)`를 쓴다. 생성자는 핀 번호를 저장만 하고,
  CS·WAK·RST 핀을 쓰는 코드는 `beginSPI()`와 SPI 분기에만 있다(`BNO080.cpp`). 그래서 I2C 경로에서 `255`는
  자리만 채운다.

## 빌드·업로드 (PlatformIO)

```bash
cd firmware/cosmos/imu_test_i2c    # 또는 imu_test, throttle_serial, servo_bench
pio run                            # 컴파일만
pio run -t upload                  # Teensy에 업로드
pio run -e teensy40_cli -t upload  # macOS에서 Teensy에 업로드 (#91)
pio device monitor -b 115200       # 시리얼 모니터
```

macOS에서 `pio run -t upload`가 `Unable find Teensy Loader.`로 실패한 사례가 있다(#91). 기본 업로드 방식
`teensy-gui`는 Teensy Loader 앱과 연결해야 하기 때문이다. 그래서 각 `platformio.ini`에 업로드 방식만
`teensy-cli`로 바꾼 env `teensy40_cli`를 두었다. env를 지정하지 않은 명령은 `default_envs = teensy40`이라
예전처럼 `teensy40` env만 처리한다. Windows용 명령 `pio run -t upload`와 CI의 `pio run`도 env를 지정하지 않으므로
계속 `teensy40`을 쓴다.
`teensy_loader_cli`의 macOS 실행 파일은 x86_64 전용이라 Apple Silicon Mac에서는 Rosetta 2가 필요할 것으로
보인다(확인 필요).

업로드 방법별 실물 확인 상태(2026-10-18 기준):

- macOS, `pio run -e teensy40_cli -t upload`: 실물 업로드 기록이 없다. #126에서 확인한다. 이슈와 PR에 남은
  macOS 실물 업로드 기록은 2026-10-17 `kwon6789`가 `teensy_loader_cli`를 직접 실행한 것뿐이다(#91 본문,
  #24 dry-run 댓글).
- Windows, `pio run -t upload`(기본 env `teensy40`, `teensy-gui`): PR #125가 `default_envs`와 `teensy40_cli`를
  더한 뒤의 실물 업로드 기록이 없다. #127에서 확인한다.

VSCode PlatformIO 익스텐션 쓰면 왼쪽 개미 아이콘(PlatformIO 사이드바)에서 같은 동작을 버튼으로 — 이번에
SW팀이 오늘 설치한 그 익스텐션.

## 다음 단계

1. **`imu_test_i2c`로 IMU 축·부호 판정**(#28 §4). 5개 자세를 Rotation Vector와 Game Rotation Vector로 각각
   재고 "일치 / 축 매핑 필요 / 확인 필요" 중 하나로 판정한다.
2. **`imu_test` SPI 실물 확인.** SPI 배선을 납땜한 뒤 업로드해서 자세값이 나오는지 본다. 핀 대조는 #89.
3. `throttle_serial` — **반드시 EDF 팬 분리한 채로 먼저 확인**, 그다음 추력 스탠드에 고정해서 실험 A. 실제
   ESC 시험 항목은 #24에 있다. ESC·EDF에 배터리 전원을 넣기 전에 지도교사 서명과 부장 입회를 확인한다
   (#24, `AGENTS.md` §안전 원칙).
4. 통합 펌웨어(전체 제어 루프) 만들 때 `imu_test`(SPI)와 `throttle_serial`의 초기화·배선 코드를 재사용 — 가장
   먼저 고칠 곳은 `src/control.cpp`의 프로펄전 믹서(원본은 모터 2개 전제, 우리는 EDF 1개라 오히려 단순해짐).
   제어 루프에는 스로틀 변화율 제한을 넣는다. 값과 규칙(킬스위치는 제한 없이 바로 0)은
   `docs/design/00-hopper-master-design.md` §8.1의 8번에 있다(#120).
5. 자이로 정차 보정 필요해지면(`docs/design/00-hopper-master-design.md` §6.7) `dshot.cpp`의 RPM
   텔레메트리 읽는 부분부터 확인.

커밋 태그: `[fw]`.
