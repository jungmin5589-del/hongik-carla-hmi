# 팀원 공유 · 현재 내비게이션과 연구실 세팅

2026-12-02 기준. 아래 공유 브랜치에 현재 내비게이션·CARLA 시나리오 코드·공통 세팅이 함께 있습니다.

## 공유할 링크

- [현재 내비·연구실 공유 코드](https://github.com/jungmin5589-del/hongik-carla-hmi/tree/codex/portable-motion-20261111)
- [실행 환경·음성·녹화 ZIP을 받는 Drive 폴더](https://drive.google.com/drive/folders/1W-h_GiLCqybHn4jzeNg_gRI3eTw0wFz2)
- [앞차 1m·주행음·S1 도입 조정 개발 브랜치](https://github.com/jungmin5589-del/hongik-carla-hmi/tree/codex/close-following-audio-20261202)

공유 브랜치의 앱 리비전은 `20261202-dense-flow-indicator-v1`입니다. 앞차 1m·실내 녹음 우선 재생·S1 빠른 도입 주행은 개발 브랜치에서 검토 중이며 **공유 브랜치에는 아직 병합하지 않았습니다.** 개발 브랜치의 단위 검사는 실제 CARLA 주행·아이패드·연구실 6축 검증을 대신하지 않습니다.

저장소는 공개라 코드 열람·다운로드가 가능합니다. 수정 내용을 Push하려면 초대받은 본인 GitHub 계정의 쓰기 권한이 필요합니다. 다른 사람 계정이나 토큰을 공유하지 않습니다.

## 코드·세팅 위치

| 파일 또는 폴더 | 담당 내용 |
| --- | --- |
| `course_ui/` | 내비 HTML·글꼴·Three.js 차량/도로 화면·기본 구성 |
| `navigation.js`, `navigation.css`, `navigation_adapter.py` | CARLA 상태와 내비 표시 연결 |
| `midterm_panel.js`, `midterm_panel.css` | 상황 설명·대응 선택·직접 요청 패널 |
| `native_carla.py`, `traffic_intro.py`, `passing_traffic.py`, `vehicle_following.py` | 시나리오 차량·도입 흐름·추종·연속 교통 |
| `midterm_study.py`, `experiment_protocol.py` | 대응 실행·결과 관찰·실험 흐름 |
| `scene_audio.js`, `driving_sound.js`, `recorded_cabin.js` | 깜빡이·주행음·실내 녹음 재생 |
| `settings/lab-shared.json` | 공통 화면·카메라 설정 |
| `settings/portable-motion.json` | 기존 모션·WebSocket·UDP 설정 |
| `lab.local.json` | 해당 PC의 화면·경로 보정; Git에 포함하지 않음 |

공통 설정은 5760×1080의 3면 화면, 각 면 렌더 1280×720, FOV 72°, 중심 yaw 6°, 30fps 목표 상한입니다. PC의 `lab.local.json`이 공통값을 덮어쓸 수 있습니다. 30fps 설정은 실측 성능 보장이 아닙니다. 모션은 별도 실행 프로파일에서만 켭니다.

## 이미 설치된 연구실 PC에서 받기

앱을 정상 종료하고 **실제로 실행하는 live 폴더**에서 아래를 확인합니다.

```powershell
git status --short
git branch --show-current
git remote -v
```

변경 목록이 비어 있고 현장 보정 코드가 보존된 기존 공유 작업 폴더라면:

```powershell
git fetch origin
git switch codex/portable-motion-20261111
git pull --ff-only origin codex/portable-motion-20261111
..\python\python.exe lab_preflight.py
.\64_START_EXPERIMENT.bat
```

64번은 실험 진행자 화면을 열며 모션 OFF입니다. 회차 선택 후 기존 내비가 열리고, 준비 완료 뒤 출발합니다. 노트북 일반 시나리오는 `60_START_LAPTOP.bat`, 연구실 일반 3면 영상은 `61_START_LAB_PROFILE.bat`입니다. 기존 모션 실행은 `62_START_MOTION_PROFILE.bat`이며 현장 연결·중립·정지 절차를 확인한 뒤 사용합니다.

현장 수정분·다른 브랜치·충돌이 보이면 강제 Reset/Push로 맞추지 않습니다. 해당 작업을 보존하고 병합합니다. 별도 폴더에 Clone한 소스는 기존 live를 자동으로 갱신하지 않습니다. Git 없는 실행본 연결은 [Git 안내](LAB-GIT-WORKFLOW-KO.md), 현장 주행·DLL 보존은 [연구실 수정 보존 안내](PASSENGER-UI-1126-LAB-KO.md)를 참고합니다.

## 처음 소스만 받아 확인하기

```powershell
git clone --branch codex/portable-motion-20261111 https://github.com/jungmin5589-del/hongik-carla-hmi.git hongik-carla-hmi
```

GitHub에는 소스·공통 세팅·문서가 있습니다. CARLA 엔진·휴대용 Python·TTS 음성·음악·NuRec 모델·인증서·참가자 DB는 없습니다. 새 PC는 Drive/기존 전체 실행 환경과 `docs/SETUP.md`를 함께 확인해야 합니다. CARLA만 쓰면 NuRec 설치는 필요하지 않습니다.

## 아이패드와 녹화 공유

PC와 아이패드를 같은 Wi-Fi에 연결하고 PC의 `http://127.0.0.1:8776/connect` 화면에 표시되는 새 QR을 Safari로 엽니다. 기존 내비 전체 `/m/navigation`을 사용합니다. 예전 IP·연결 코드는 재사용하지 않습니다. 마이크·시스템 알림의 HTTPS/인증서 준비는 PC별로 따로 확인합니다.

Drive의 `Hongik-AI-Responses-20261202.zip`은 **녹화 재생용**입니다. 내려받아 모두 압축을 풀고 `index.html`을 열면 영상과 소리를 재생합니다. S1 대응 영상 5개를 교체했고 S2 영상 5개는 기존 기록을 유지했습니다. 개발 중인 1m 설정을 녹화한 자료가 아니며 시뮬레이터 설치 ZIP도 아닙니다.

## 팀원에게 보낼 짧은 설명

> 현재 내비게이션과 공통 세팅은 GitHub의 `codex/portable-motion-20261111` 브랜치에 있습니다. 기존 연구실 live에서 현장 수정분을 보존하고 Pull한 뒤 64번으로 UX 실험을 시작해 주세요. 엔진·음성은 기존 실행 환경을 사용합니다. 영상 확인은 Drive의 `Hongik-AI-Responses-20261202.zip`을 풀고 index.html을 여세요. 앞차 1m·주행음·빠른 도입 주행 수정은 별도 개발 브랜치에서 검증 중입니다.
