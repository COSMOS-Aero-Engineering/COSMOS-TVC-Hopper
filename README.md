# COSMOS — TVC 착륙 호퍼 + 강화학습

청도대원학교 항공우주공학 동아리 COSMOS의 26–27학년도 1학기 프로젝트.
단일 EDF 추력 + 배기 베인 4개로 자세를 제어하는 소형 VTOL 호퍼를 만들고,
전통 제어(PID/LQR)와 강화학습(RL) 제어를 정량 비교한다. SpaceX식 재사용 로켓의
역학을 안전한 축소 규모로 재현하는 게 목표.

## 시작점

- **[처음 참여하는 부원용 학습 안내](docs/learning/README.md)**: **"지금 내가 뭘 해야 하나"는 이 문서의 [지금 할 일 표](docs/learning/README.md#지금-할-일-2026-10-16-기준) 하나만 본다.** 프로젝트 설명, 담당별 첫 실습, 글·그림·영상 자료실도 여기 있다.
- **[`AGENTS.md`](AGENTS.md)** — 정본 컨텍스트 문서: 작업 규칙, 프로젝트 한눈에(숫자·좌표계·전체 흐름·팀), 안전 원칙. 현재 상태([`docs/execution/STATUS.md`](docs/execution/STATUS.md))와 문서 맵([`docs/README.md`](docs/README.md))은 거기서 링크한다. AI 세션이든 사람이든 기술적인 걸 파악하려면 이거 먼저. (`CLAUDE.md`는 이 파일로 가는 한 줄짜리 안내판)
- **[`docs/design/00-hopper-master-design.md`](docs/design/00-hopper-master-design.md)** — 마스터 설계도 (rev C)
- **[`docs/tasks/`](docs/tasks/README.md)**: PRD 이슈(#26~#29)별 착수 초안. 실행되는 뼈대 코드, 기록 양식, 첫 30분 절차가 있다.
- **[`docs/execution/TIMELINE.md`](docs/execution/TIMELINE.md)** — 전체 타임라인 한 장과 지금 병목. 9월에 만든 주차별 계획(`week-01-kickoff.md`, `member-weekly-tasks.md`)은 기록으로만 남아 있다.

지금 당장 개발환경만 세팅하고 싶다면 바로 아래 "부원 퀵스타트"로.

---

## 부원 퀵스타트

처음 이 저장소를 받으면 아래에서 본인 팀 항목만 따라가면 된다. 두 팀 모두 제일 먼저 할 일은 같다.

```bash
git clone https://github.com/COSMOS-Aero-Engineering/COSMOS-TVC-Hopper.git
cd COSMOS-TVC-Hopper
git config user.name  "본인 이름"
git config user.email "본인 이메일"
```

### 소프트웨어팀

먼저 [uv](https://docs.astral.sh/uv/)를 한 번만 깔아둔다. 파이썬 버전과 패키지를 한꺼번에 맞춰주는
도구다 — 부원마다 파이썬 버전이 다른 문제까지 같이 없애준다.

```powershell
# Windows PowerShell
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"
```
```bash
# Mac / Linux
curl -LsSf https://astral.sh/uv/install.sh | sh
```

Windows 명령은 [uv 공식 설치 문서](https://docs.astral.sh/uv/getting-started/installation/)의 명령과 같다.
`-ExecutionPolicy ByPass`를 빼지 않는다. 이 옵션이 없으면 Windows 기본 실행 정책(`Restricted`)에서 uv
설치 스크립트가 오류를 내고 멈춘다(#99). 이 옵션은 이 명령이 새로 띄우는 PowerShell 프로세스에만
적용된다. PC에 저장된 실행 정책은 바꾸지 않는다([Microsoft 문서](https://learn.microsoft.com/powershell/module/microsoft.powershell.core/about/about_execution_policies?view=powershell-5.1#set-a-different-policy-for-one-session)).

Windows는 [Microsoft Visual C++ 재배포 패키지](https://learn.microsoft.com/cpp/windows/latest-supported-vc-redist)(x64)도
한 번 설치한다. torch가 이 패키지의 DLL(`msvcp140.dll` 등)을 쓰는데, torch 설치 파일에는 이 DLL이
들어 있지 않다([PyTorch Windows FAQ](https://docs.pytorch.org/docs/stable/notes/windows.html#import-error)).
이 패키지가 없는 새 PC에서는 `python tasks.py check`가 `smoke` 단계에서 `c10.dll` 오류로 멈췄다(#108).

```powershell
# Windows PowerShell. 관리자 권한 확인 창(UAC)이 뜨면 "예"를 누른다.
winget install --id Microsoft.VCRedist.2015+.x64 --exact --source winget
```

`winget`을 찾을 수 없다는 오류가 나면 [vc_redist.x64.exe](https://aka.ms/vc14/vc_redist.x64.exe)를 받아 실행한다.
설치를 잊어도 `python tasks.py setup`이 이 패키지가 있는지 확인한다. 없으면 위 명령을 출력하고 멈춘다.

그다음은 어느 OS든 같다. (Mac은 **Apple Silicon만** 된다 — 고정된 torch 2.14.0에 Intel Mac용
휠이 없다. Intel Mac이면 Windows/Linux PC를 쓰거나, 부장에게 말해서 torch 버전을 조정한다.)

```bash
python tasks.py setup      # .venv 생성 + 고정 버전 의존성 설치 (torch 포함, 3~5분)
python tasks.py sanity     # 환경이 살아 있는지 확인
```

`환경 정상 동작 확인 완료`가 뜨면 끝. 안 뜨면 아래 [트러블슈팅](#트러블슈팅)부터 본다.

버전은 `uv.lock`에 고정돼 있다 — 손으로 `pip install` 하지 말 것. 부원마다 다른 버전이
깔리면 학습 결과가 서로 재현되지 않아, 문제가 생겼을 때 코드 탓인지 환경 탓인지 구분할 수 없다.
버전을 바꿔야 하면 `sim/pyproject.toml`을 고치고 `python tasks.py lock`을 돌린다(`uv.lock`과
`sim/requirements.txt`가 함께 갱신된다). 쓸 수 있는 명령 전체는 인자 없이 `python tasks.py`로 확인.

`python tasks.py check`는 한 번 통과한 검사를 건너뛴다 — 읽는 파일의 내용이 지난번과 같으면
다시 돌리지 않는다(약 39초 → 1초). 어떤 작업이 왜 건너뛰어지는지는 `python tasks.py graph`,
캐시를 무시하려면 `--force`, 아예 비우려면 `python tasks.py clean`.

`check`에는 `lint` 작업이 들어 있다(#479). 따로 돌리려면 아래 명령을 쓴다. 지금은 버그를 뜻하는
오류 규칙만 검사하고, 코드 모양(포맷)은 검사하지 않는다. 포맷은 #480에서 켠다. `ruff format`이나
`biome format`으로 기존 파일을 고치지 않는다. 열린 PR이 모두 충돌한다.

```bash
uv run ruff check              # 파이썬 오류 규칙 검사 (설정: 루트 pyproject.toml의 [tool.ruff])
cd web
npx biome lint                 # web/ 오류 규칙 검사 (설정: web/biome.jsonc, 먼저 npm ci)
```

환경을 다 갖췄으면 `hopper_aviary.py`를 열어보고, AI에게 이렇게 물어본다 — 그냥 읽고 넘어가지 말고 답을 **자기 말로 3문장**으로 줄여 팀 채팅방에 올릴 것. 서로 다르게 요약된 지점이 팀이 헷갈리는 지점이다.

```
이건 1인용 EDF 호퍼의 자세 제어를 학습시키는
강화학습 환경 코드야. 초보자에게 세 가지를 설명해줘.
1) observation이 무엇이고 왜 6개인지
2) action 5개가 각각 물리적으로 뭘 움직이는지
3) reward 식이 어떤 행동을 장려하고 어떤 걸 벌하는지
전문용어는 처음 나올 때 풀어서 써줘.
```

작업 폴더: `sim/`(RL 환경·학습 스크립트), `firmware/cosmos/`(Teensy 펌웨어 — **VSCode + PlatformIO 익스텐션** 필요, 펌웨어 담당만 설치하면 됨. 2026-09-19부터 Arduino IDE 대신 이걸 씀, `firmware/cosmos/README.md` 참고). 폴더마다 `platformio.ini`가 있는 독립 프로젝트라 `cd firmware/cosmos/imu_test && pio run -t upload`로 바로 업로드.

#### 확장 트랙 (A 또는 B 중 하나만, 실험 A 이후 결정)

**B. 리버스 엔지니어링(공개 자료 분석)**: 착륙 로켓·TVC 기체의 제어 방식을 공개 논문과 공개
프로젝트로만 분석해 우리 PID/LQR baseline 설계에 적용한다. 착수 전. 범위는 `AGENTS.md` §확정된 방향의 확장 트랙 항목.

**A. 커넥톰 제약 정책망 (`sim/connectome/`)**: 초파리 커넥톰(실제 뇌 배선도)을 PPO 정책망의
**연결 구조**로 쓰는 비교군. 메인 트랙을 대체하지 않고 비교군을 하나 더 얹는 것이다. 설계 의도는
[`docs/design/connectome-control.md`](docs/design/connectome-control.md),
실행법은 [`sim/connectome/README.md`](sim/connectome/README.md).

```bash
python tasks.py connectome   # 그래프 생성 (합성 CX 링 어트랙터 + 셔플 대조군)
python tasks.py conncheck    # 제대로 도는지 확인
```

기존 `Kf=3.0e-8`은 추력이 실제의 약 1/37이라 어떤 제어기도 Stage 1을 풀 수 없는 값이었다.
PR #10에서 10 N 정적추력을 기준으로 역산한 **잠정값 `1.1e-6`**으로 보정해 비교 파이프라인은
다시 동작한다. 다만 실측값은 아니므로 결과를 최종 성능으로 해석하면 안 된다. 실험 A의 EDF
추력곡선이 나오면 다시 교체한다. 진단: `python sim/connectome/authority.py`.

### 엔지니어링팀

캘리퍼스로 잰 부품 실측값은 `cad/measurements.md`에 기록하고, CAD 파라미터(`cad/hopper_params.scad`)에 반영한 뒤 커밋한다. 무게중심 추정은 `python cad/cg/cg_estimate.py`. CAD 검증 echo 확인은 `python tasks.py cad`(OpenSCAD 필요, CI도 PR마다 돌린다). 배선은 [`docs/design/01-avionics-integration-final.md`](docs/design/01-avionics-integration-final.md) §2·§4가 기준이다(`docs/execution/bench-wiring.svg`는 구버전).

작업 폴더: `cad/`(파라메트릭 CAD), `kicad/`(회로도), `data/`(실험 로그).

핵심 배선 3갈래:

| 연결 | 비고 |
|---|---|
| Teensy ↔ BNO085 | **SPI 확정** — CS=10, MOSI=11, MISO=12, SCK=13, RST=20, INT=21, WAK/PS0=22, PS1=3.3V. 전부 3.3V 로직. 지금 벤치 시험은 4선 I2C(3V·G·18·19, `imu_test_i2c`) |
| Teensy ↔ 수신기 | **레벨 시프터 필수** — 수신기 5V, Teensy 3.3V 전용 |
| Teensy → ESC | DShot 신호선 + 공통 접지. ESC의 BEC 5V는 Teensy에 물리지 않음 |

---

## 협업 규칙

정본은 [`AGENTS.md`](AGENTS.md)의 **"핵심 규칙"**과 **"작업 순서 — 이슈에서 PR까지"**다. 작업은 이슈에서
시작하고, 이슈 번호를 브랜치 이름과 PR 본문(`Closes #번호`)에 넣는다. 처음 한 번 `python ship.py tools`로
도구를 확인한다(Windows·Mac의 gh와 Node.js가 있는 PC의 opencode는 자동 설치, 그 밖에는 설치 방법을 출력). 이슈를 맡으면 `python ship.py wt <이슈 번호>`로 작업 폴더와
브랜치를 만든다. 이슈 본문의 `### 상위 PRD` 칸에 `#<PRD 번호>`가 있으면 `wt`가 그 PRD의 하위 이슈(sub-issue)로도
잇는다. 잇지 못하면 원인을 출력하고 폴더는 그대로 만든다. 칸을 나중에 채웠으면 `python ship.py link <이슈 번호>`를
실행한다. 아래는 부원이 실제 작업할 때 따르는 절차다.

1. **한 작업 폴더에서는 한 번에 한 세션만 Git을 조작한다.** Claude·Codex·사람 터미널이 같은 폴더에서
   동시에 브랜치를 바꾸거나 커밋하면 서로의 작업 트리를 덮어쓸 수 있다. 다른 세션이 작업 중이면 먼저
   끝내거나 별도 worktree를 사용한다.
2. **항상 최신 `main`에서 새 브랜치를 만든다.** `main`에 직접 커밋·push하지 않는다. GitHub 룰셋도
   `main` 직접 변경을 막고 있으며, 모든 변경은 PR을 거쳐야 한다.
3. **PR에는 수동 리뷰어를 지정한다.** 리뷰 권한자는 부장 김민찬(`MINBBBB1201`)과 차장
   김준원(`junwonkim07`) 두 명뿐이다. CODEOWNERS는 자동 리뷰 알림이 너무 많이 생겨 삭제됐다(PR #12).
   작성자가 두 사람 외의 부원이면 둘 중 한 명을 직접 리뷰어로 지정한다.
4. **로컬 검사와 CI가 모두 통과해야 승인 대상이다.** PR 전에 `python tasks.py check`를 실행하고,
   웹 변경은 `web/`에서 `npm ci`, `npm run check`(Biome 린트 포함), `npm run build`도 실행한다. GitHub의 sim 검사,
   `web — 축 검사 + Vite 빌드`, `firmware — 전체` 검사가 초록불인지 확인한다. `firmware — 전체`는
   PlatformIO 펌웨어 빌드 5개(`imu_test`, `imu_test_i2c`, `throttle_serial`, `servo_bench`, `rc_bench`)가 모두 성공해야 초록불이 된다.
   펌웨어 빌드 목록의 정본은 `.github/workflows/ci.yml`의 `matrix.project`다.
5. **리뷰와 머지 권한은 김민찬·김준원 두 사람에게만 있다.** 두 사람은 CI가 초록불인 것을 확인하고
   변경사항을 직접 검토한 뒤 본인이 올린 PR도 스스로 머지할 수 있다. 그 외 부원은 두 사람 중 한 명의
   승인(Approve)을 받아야 하며 직접 머지하지 않는다. 승인 뒤 새 커밋을 push했다면 다시 확인받는다.
6. **머지는 squash 방식만 쓴다.** 권한자가 `gh pr merge --squash --delete-branch`로 머지한다.
   미병합 브랜치는 GitHub 룰셋이 삭제를 제한하므로 임의로 지우지 않는다.
7. **충돌(conflict)이 뜨면 혼자 풀지 말고 부장에게 알린다.** 다른 사람의 PR 브랜치에는 권한자가
   요청했을 때만 커밋한다. 이때도 새 커밋만 더하고, push 전에 원격 브랜치의 최신 커밋을 확인한다.

추가 원칙:

- **남의 폴더는 건드리지 않는다.** 소프트웨어팀은 `sim/`·`firmware/cosmos/`·`web/`, 엔지니어링팀은
  `cad/`·`kicad/`·`data/`를 맡는다.
- PLACEHOLDER 값(예: `sim/params.yaml`의 추력 상수)을 실측값으로 바꿀 땐 커밋 메시지에 출처를 남긴다.
- AI 에이전트는 브랜치 생성·검사·PR 생성까지 진행할 수 있지만 머지 권한자는 아니다. **머지는 김민찬
  또는 김준원이 변경사항과 CI를 직접 확인한 뒤 실행한다.**

### 커밋 태그

커밋 메시지 앞에 대괄호 태그 하나를 붙인다.

| 태그 | 범위 | 예시 |
|---|---|---|
| `[cad]` | 기구 설계 | 상판 EDF 홀 실측값 반영 |
| `[kicad]` | 회로도 | BNO085 SPI 넷 대조와 ERC 결과 |
| `[web]` | 웹 뷰어 | CSV 재생 배속 추가 |
| `[fw]` | 펌웨어 | BNO085 쿼터니언 출력 추가 |
| `[sim]` | 시뮬 · RL | params.yaml 추력 상수 교체 |
| `[data]` | 실험 로그 | 9/19 실험 A 추력곡선 |
| `[docs]` | 문서 | README 트러블슈팅 추가 |

```bash
python ship.py wt 21                     # 이슈 #21용 폴더와 브랜치(sim/21)를 최신 main에서 만든다
cd ../COSMOS-TVC-Hopper-wt/issue-21      # 위 명령이 출력한 폴더로 이동
# ... 작업 ...
python tasks.py check                    # CI sim job의 check 단계와 같은 검사 (CI 전체는 아님)
git add -A
git commit -m "[sim] params.yaml 추력 상수 실측값 반영"
git push -u origin HEAD
gh pr create --base main --reviewer junwonkim07
# gh가 없으면: push 후 터미널에 뜨는 링크를 열어 웹에서 PR 생성 → 우측 Reviewers에 junwonkim07
# 일반 부원은 CI 통과 + 김민찬 또는 김준원의 Approve를 기다린다.
```

`check`는 CI 전체가 아니다. CI는 `check` 말고도 학습 자료 목록·내부 링크 검사와 펌웨어 PlatformIO 빌드를 따로 돌린다.
이 둘은 `check`에 없다. 명령은 [`.github/workflows/ci.yml`](.github/workflows/ci.yml)의 각 단계에 있다.
`check`가 돌리는 단계는 `python tasks.py graph`의 check 줄을 본다.

브랜치 이름은 `ship.py wt`가 만드는 `<커밋 태그>/<이슈 번호>` 형태다. 예: `fw/24`, `docs/30`.
태그는 이슈 제목의 `[태그]`에서 정한다. PRD 이슈(라벨 `prd`) 번호로는 만들지 않는다. PRD 아래에 사람별 작업 이슈를 만들고 그 번호를 쓴다. 머지와 원격 브랜치 삭제는 김민찬 또는 김준원이 처리한다.

---

## 트러블슈팅

이 섹션은 계속 채워나간다 — 새로 겪은 오류와 해결법은 발견한 사람이 바로 여기 추가하고 `[docs]` 태그로 커밋할 것.

| 증상 | 원인 | 해결 |
|---|---|---|
| `python`, `pip` 명령이 안 먹음 | 설치 시 PATH 미등록 | 파이썬 재설치 시 "Add python.exe to PATH" 체크. 이미 설치했다면 제어판에서 python 재설치(Modify) |
| `.venv\Scripts\activate` 실행 시 오류(실행 정책) | Windows 기본 PowerShell 스크립트 실행 제한 | PowerShell을 관리자로 열고 `Set-ExecutionPolicy RemoteSigned` 후 재시도, 또는 명령 프롬프트(cmd)에서 `.venv\Scripts\activate.bat` 사용. 애초에 활성화 없이 `python tasks.py <작업>`만 써도 된다 |
| `sanity_check.py` 실행 시 `ModuleNotFoundError` | 활성화가 안 된 상태로 직접 실행 | `python tasks.py sanity` 로 실행하면 uv가 알아서 맞춰준다. 직접 실행하려면 프롬프트 앞에 `(.venv)`가 보이는지 확인 |
| `git push` 시 로그인 창이 반복됨 | Git Credential Manager 인증 만료 | 뜨는 브라우저 창에서 GitHub 로그인 재시도. 안 뜨면 Settings → Developer settings → Personal access tokens에서 토큰 생성 후 비밀번호 칸에 붙여넣기 |
| Teensy가 USB에 아예 안 잡힘(장치 관리자에 안 뜸, 빨간 LED만 깜빡임) | 충전 전용 USB 케이블 | 데이터 전송이 되는 케이블로 바꾼다. 다른 보드를 같은 케이블에 꽂아 PC가 인식하는지 먼저 본다(2026-10-15 실제 원인) |
| PowerShell에서 `cd 폴더 && pio run`이 오류 | Windows PowerShell 5.1은 `&&`를 지원하지 않음 | `;`로 잇는다: `cd 폴더; pio run` |
| macOS에서 `pio run -t upload`가 `Unable find Teensy Loader.  (p)  Is the Teensy Loader application running?`로 실패(빌드는 `SUCCESS`) | 기본 업로드 방식 `teensy-gui`가 Teensy Loader 앱과 연결하지 못함 | `pio run -e teensy40_cli -t upload`로 업로드한다(`teensy-cli` 방식, #91). macOS 실물 업로드는 아직 확인하지 않았다. Apple Silicon Mac에서는 Rosetta 2가 필요할 것으로 보인다(`teensy_loader_cli` 실행 파일이 x86_64 전용, 확인 필요) |
| Teensy 업로드 시 보드가 안 잡힘 | USB 드라이버 미인식 또는 프로그램 버튼 타이밍 | PlatformIO가 필요한 툴체인은 자동 설치하지만 Windows에서 드라이버가 안 잡히면 [PJRC Teensy Loader](https://www.pjrc.com/teensy/loader_win10.html) 드라이버만 별도 설치, 업로드 시작 직후 보드의 프로그램 버튼 눌러주기(버튼 손상 시 접점 순간 단락으로 대체 가능) |
| BNO085 값이 안 뜸 | SPI 배선 또는 PS0/PS1 모드 설정 문제 | CS=10, MOSI=11, MISO=12, SCK=13, RST=20, INT=21, WAK/PS0=22 확인. PS1은 3.3V에 묶고 전원도 3.3V만 사용. 모듈 실크가 다르면 `firmware/cosmos/imu_test/src/imu_test.ino` 상단 배선표와 실물 후면 표기를 대조 |
| `pip install` 중 `OSError: [Errno 2] No such file or directory: ...torch\include\...` | Windows 경로 길이 260자 제한 (torch는 경로가 아주 깊다) | 저장소를 더 짧은 경로로 옮기거나(예: `C:\dev\COSMOS-TVC-Hopper`), [긴 경로 지원 활성화](https://pip.pypa.io/warnings/enable-long-paths) |
| 설치 후 OneDrive가 몇 GB를 동기화하기 시작함 | `.venv`(torch 포함 ~1GB)가 OneDrive 폴더 안에 생겨서 | OneDrive 설정 → 백업/폴더 선택에서 `.venv` 제외. 지워도 `python tasks.py setup`으로 언제든 다시 만든다 |
| uv 설치 명령이 `Error: PowerShell requires an execution policy in [Unrestricted, RemoteSigned, Bypass] to run uv`를 출력하고 멈춤 | `-ExecutionPolicy ByPass` 없이 `irm https://astral.sh/uv/install.ps1 \| iex`만 실행함. Windows 기본 실행 정책(`Restricted`)에서는 uv 설치 스크립트가 스스로 멈춘다 | 위 [소프트웨어팀](#소프트웨어팀)의 Windows 명령을 그대로 다시 실행한다. 오류 메시지가 권하는 `Set-ExecutionPolicy`는 하지 않아도 된다 |
| `-ExecutionPolicy ByPass`를 넣은 위 Windows 설치 명령도 같은 `Error: PowerShell requires an execution policy ...`를 출력하고 멈춤. `Get-ExecutionPolicy -List`에서 `MachinePolicy`나 `UserPolicy`가 `Undefined`가 아님 | 학교나 회사가 그룹 정책으로 실행 정책을 정한 PC다. `-ExecutionPolicy ByPass`는 그룹 정책보다 우선하지 않는다([Microsoft 문서](https://learn.microsoft.com/powershell/module/microsoft.powershell.core/about/about_execution_policies?view=powershell-5.1#set-a-different-policy-for-one-session)). uv 설치 스크립트는 실행 정책이 `Unrestricted`, `RemoteSigned`, `Bypass`가 아니면 멈춘다. 그래서 그룹 정책이 `AllSigned`나 `Restricted`면 이 오류가 날 것으로 보인다. 실행해서 확인하지 않았다 | uv 공식 문서가 적은 Windows 대안인 WinGet으로 설치한다: `winget install --id=astral-sh.uv -e`([uv 설치 문서](https://docs.astral.sh/uv/getting-started/installation/#winget)). 설치가 끝나면 터미널을 새로 연다. WinGet은 PowerShell 스크립트를 실행하지 않고 uv 실행 파일이 든 zip을 받아서 푼다([winget-pkgs 매니페스트](https://github.com/microsoft/winget-pkgs/tree/master/manifests/a/astral-sh/uv)의 `InstallerType: zip`). 그래서 실행 정책에 막히지 않을 것으로 보인다. **그룹 정책이 걸린 PC에서 이 방법이 되는지는 아직 확인하지 못했다(#168).** 매니페스트는 VC++ 재배포 패키지를 의존 패키지로 적었다. PC에 이 패키지가 없으면 WinGet이 함께 설치하고, 이때 관리자 권한을 물을 수 있다. torch도 이 패키지가 있어야 불러올 수 있다(#108). 그룹 정책은 WinGet도 끌 수 있다([`Enable App Installer` 정책](https://learn.microsoft.com/windows/client-management/mdm/policy-csp-desktopappinstaller#enableappinstaller)). 이때 `winget`은 그룹 정책이 작업을 막았다고 알린다. 관리자 권한을 줄 수 없거나, `winget`이 막혔거나, 그 PC에서 프로그램 설치가 허용되지 않으면 정책을 우회하지 않는다. 동아리 노트북 같은 다른 PC를 쓰고 부장·차장에게 알린다 |
| `python tasks.py`가 `Microsoft Visual C++ 재배포 패키지(x64)가 이 PC에 없다`를 출력하고 멈춤. 또는 torch를 불러올 때 `OSError: [WinError 126]`, `c10.dll`, `Microsoft Visual C++ Redistributable is not installed`가 나옴 | Windows에 VC++ 재배포 패키지(x64)가 없다. torch가 쓰는 `msvcp140.dll` 등은 torch 설치 파일에 들어 있지 않다(#108) | 위 [소프트웨어팀](#소프트웨어팀)의 `winget install --id Microsoft.VCRedist.2015+.x64 --exact --source winget`을 실행한다. winget이 없으면 [vc_redist.x64.exe](https://aka.ms/vc14/vc_redist.x64.exe)를 받아 실행한다. 설치가 끝나면 멈춘 명령을 다시 실행한다 |
| `uv: command not found` / `uv 이(가) 없다` | uv 미설치 또는 설치 후 터미널 미재시작 | 위 [소프트웨어팀](#소프트웨어팀) 설치 명령 실행 후 터미널을 새로 연다 |
| `환경을 uv.lock 에 맞추지 못했다` 또는 CI의 `uv sync --locked` 실패 | `pyproject.toml`만 고치고 `uv.lock`을 갱신하지 않음 | `python tasks.py lock` 후 `uv.lock`·`sim/requirements.txt`를 함께 커밋 |

## 구조

| 폴더 | 내용 |
|---|---|
| `docs/design/` | 설계도 · BOM · 리서치 · 참고 논문 |
| `docs/execution/` | 주차별 계획 · 조달 · 배선도 |
| `docs/outreach/` | 동아리 설명회 발표자료 · 홍보 자료 · 주간 보고 |
| `tests/` | 저장소 도구(`tasks.py`, `ship.py`, 검사기)의 단위 검사 |
| `firmware/` | 펌웨어 — `reference/SingleRotorUAV/`는 [SolidGeek/SingleRotorUAV](https://github.com/SolidGeek/SingleRotorUAV) (MIT) vendor-copy, `cosmos/`는 우리 코드 |
| `cad/` | 파라메트릭 CAD 정본(`hopper_params.scad`), 무게중심 추정(`cg/`) |
| `kicad/` | Teensy·IMU·서보·RC·ESC 전원/신호 계통 스키매틱과 생성·검증 도구 |
| `sim/sim_stage1/` | 시뮬레이션 · RL — Stage 1 환경, PPO 학습, CSV 내보내기. 베인 제어력 버그(#21) 수정 전 |
| `web/` | CSV 재생 3D 뷰어 (Vite + Three.js) |
| `docs/tasks/` | PRD별 착수 초안 |
| `sim/connectome/` | 커넥톰 제약 정책망 (확장 트랙 A, B와 택1): 초파리 배선을 정책망 구조로 |
| `data/` | 실험 로그 (CSV) |
| `tasks.py` | 작업 실행기 — 작업 순서와 입력 해시 캐시. 인자 없이 실행하면 목록 |
| `pyproject.toml` · `uv.lock` | 파이썬 워크스페이스 경계와 의존성 고정본 (`sim/pyproject.toml`이 sim 의존성 정본) |
| `.github/workflows/` | CI — PR마다 sim 검사 + PlatformIO 펌웨어 5종 빌드 |

## 라이선스 / 출처

`firmware/reference/SingleRotorUAV/`는 Emil Jacobsen (Aalborg University)의 MIT 라이선스 프로젝트를
그대로 포함한 것 — 해당 폴더의 `LICENSE`·`ORIGIN.md` 참고. 그 외 이 저장소의 내용은 COSMOS 동아리 작업물.

### OpenCode 리뷰 데이터 분리

`ship.py review`의 OpenCode 대체 리뷰는 모델 조회와 실행 모두 이 작업 폴더의
`.cosmos-opencode/data`를 `XDG_DATA_HOME`으로 쓴다(#56). 개인 OpenCode DB를 옮기거나 지우지 않는다.
자식 프로세스에서만 적용하며 개인 `OPENCODE_DB` 재정의도 넘기지 않는다. 이 폴더는 Git에서 제외된다.
데이터 폴더가 분리되므로 개인 OpenCode에 저장한 인증을 복사하지 않으며, 대체 리뷰는 무료 모델을 쓴다.
개인 설정·플러그인·캐시·상태 폴더는 이번 변경의 격리 대상이 아니다.
opencode 2.x가 설치돼 있으면 `models`와 `run`에 `--standalone`을 붙인다(#341). 2.x는 백그라운드 서비스를
`XDG_STATE_HOME`에서 찾는다. 이 인자가 없으면 리뷰가 개인 서비스와 개인 DB를 쓴다.
리뷰 DB는 `tasks.py clean`이 지우는 작업 캐시와 분리해 보존한다.
