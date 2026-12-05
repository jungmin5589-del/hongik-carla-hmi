# 이전 배포 안내 보관본

이 문서는 역사 기록입니다. 현재 실행과 배포는 LAB-FINAL-20261205-KO.md를 사용하세요.

**현재 브랜치는 앞차 1m·실내 주행음 개발 버전입니다. 실제 CARLA 주행 검증 전이며 연구실 공유 버전과 분리돼 있습니다.** [변경과 검증 범위](docs/CLOSE-FOLLOWING-AUDIO-20261202-KO.md). 기존 연구실 적용 코드는 `codex/portable-motion-20261111`을 사용합니다.

[현재 내비·연구실 세팅의 팀원 공유 안내](https://github.com/jungmin5589-del/hongik-carla-hmi/blob/codex/portable-motion-20261111/docs/TEAM-SHARE-20261202-KO.md). 이 개발 버전의 S1은 첫 60초 90km/h 목표 주행 후 초보운전 상황으로 전환합니다. 커브 감속·실제 물리 제어가 우선하며 실차 속도와 같은 의미가 아닙니다.

[12/3 연구실 Pull·실행 안내](docs/LAB-RUN-20261203-KO.md): 최신 실행 코드는 `codex/portable-motion-20261111` 공유 브랜치에 있습니다. 기존 완전 실행 폴더에서 Pull·사전 검사 후 `64_START_EXPERIMENT.bat`로 UX 실험을 준비합니다. 64번은 모션 OFF이며 현장 6축 보정본은 별도 보존·병합해야 합니다. AI 대응별 실제 녹화는 SSD에 보관하고 Git에는 영상 대신 도구와 설명을 둡니다.

[11/26 팀원 UI 적용 · 연구실 6축 수정 보존](docs/PASSENGER-UI-1126-LAB-KO.md): 최신 UI는 UI 전용 업데이트로 적용합니다. PDF의 연구실 주행·Rust 보정본은 별도 확보가 필요하며, 11/22 전체 ZIP으로 덮어쓰지 않습니다.

[팀원 시작 안내 · 최신 실험 세팅과 업데이트](docs/TEAM-START-HERE-KO.md) · [브라우저로 읽는 안내](TEAM_START_HERE.html): 설치, 64번 실험, 아이패드 QR, 음성, 기록, GitHub 협업과 CARLA/NuRec의 현재 검증 범위를 정리했습니다.

[NuRec 연구실 준비 · 66번 설치 / 65번 실행 / 67번 종료](docs/NUREC-LAB-OPTION-KO.md): 정체·불안정한 앞차의 16:3 세 화면을 노트북에서 실제 주행 검증했습니다. 현재 3면·540p 실측은 약 3.4 / 6.3fps이며 연구실 6축 모션 검증은 별도입니다.

[주행 후 설문·차량 신호·비상 정지 확인](docs/POST_DRIVE_SURVEY_KO.md): 주행 완료 후 설문 자동 표시, 임시 저장, 같은 주행 ID의 신호·행동과 통합 보관, Pretendard 글꼴을 적용했습니다.

[AI OFF/ON 실험과 무료 로컬 STT](docs/EXPERIMENT_QUICKSTART_KO.md): `64_START_EXPERIMENT.bat`에서 연습 → 정체 OFF/ON → 졸음운전 OFF/ON을 준비합니다. 기존 내비를 유지하며 문구·텍스트·음성 요청과 명시적 실행 확인을 연결합니다. STT는 PC마다 `63_SETUP_LOCAL_STT.bat`로 설치합니다. [기술 구성과 검증 범위](docs/EXPERIMENT_STT.md).

[연구실 원클릭 실행과 아이패드 QR](docs/LAB-ONE-CLICK-KO.md): SSD 폴더의 `00_START_LAB.bat`에서 준비·검사·3면 앱·내비·QR을 이어갑니다. MotionHouse 현장 연결은 별도 확인 항목입니다.

[참가자 기록·관리자·응답 음성·중국어](docs/RESEARCH-RECORDS-AND-CHINESE-KO.md): 기존 내비에서 참가자 등록, 선택/실행 시간 기록, 비공개 Drive 백업, Sohee 응답과 간체자·표준중국어를 연결합니다.

[연구실 GitHub Pull·Push 연결](docs/LAB-GIT-WORKFLOW-KO.md): ZIP으로 전달한 폴더에 Git 기록을 연결하고, 연구실 WebSocket 수정분을 먼저 보존한 뒤 동기화합니다.

[연구실 3면 화면 준비](docs/LAB-READY-KO.md): 원본 Surround 설정을 적용하고, 기존 연구실 0.9.15를 건드리지 않는 별도 0.9.16 실행 폴더를 준비합니다. 취객 밝기는 기존 값으로 복구했습니다.

[한국어 / English 내비와 음성](docs/ENGLISH-NAVIGATION-KO.md): 기존 디자인에 언어 선택을 추가했습니다. 영어 Sohee 설명·Aiden 외부 대사는 미리 생성한 음성으로 재생합니다.

[준호 중간 발표 UX 적용과 실제 CARLA 동작](docs/MIDTERM-UX-IMPLEMENTATION-KO.md): 기존 테슬라형 내비를 유지하고 A/B 조건, 세로 선택지, 3초 취소와 결과 확인을 적용했습니다. 졸음운전 관제 연락을 클락션으로 교체했습니다.

[도로 위 낙하물](docs/FALLEN-CARGO-KO.md): 50번 선택 화면에 낙하·감속·확인·회피·정지·판단 위임을 추가했습니다.

[중간발표 준비용 개발 현황](docs/MIDTERM-PROGRESS-KO.md): 구현한 기능·방식·검증·한계와 발표 순서를 정리했습니다.

[최신: 설명 후 선택하는 세 상황](docs/CITY-CASES-KO.md) · 50번에서 보행자/카풀 대기/이상음을 고를 수 있습니다. 네 버튼을 세로로 제시하고 도착 예정시간을 숨깁니다.

# Hongik CARLA / NuRec Passenger HMI

[음악 내비 · 새 카풀 선택지 · 하부 커버 소리](docs/PASSENGER-NAVIGATION.md): 기존 음악 플레이어에 홍익 AI를 연결하고 참가자 화면의 실험 표기를 정리했습니다.

[NuRec 원본 교통 안개·하부 이상음](docs/NATURAL-NUREC-KO.md): 안개·이상음은 원본 차량 위치와 촬영 시점을 보존하고 가까운 앞차를 추가하지 않는 별도 경로를 사용합니다.

[NuRec 야간 보행자 양보](docs/NUREC-NIGHT-PEDESTRIAN-KO.md): 실제 야간 배경에 제어 가능한 CARLA 보행자와 횡단 구간을 추가한 별도 하이브리드 조건입니다.

[주행·환경음과 망설이는 보행자](docs/AMBIENCE-PEDESTRIAN-KO.md): 속도에 따라 변하는 소리를 내비에 추가하고, 횡단보도 보행자가 반 걸음 내딛었다 물러서도록 조정했습니다.

[CARLA 화면과 장면 소리만 녹화](docs/CARLA-RECORDING.md): 별도 녹화 UI 없이 전체 장면을 저장하고, 기존 대사·효과음을 실제 사건 시점에 맞춰 합칩니다.

처음 보는 팀원·교수님은 아래 문서부터 읽으면 됩니다.

- [CARLA 자체 렌더링 버전 · 50번 실행](docs/CARLA-NATIVE-KO.md): NuRec 없이 같은 내비·세 시나리오를 실행하는 별도 버전.
- [우리 NuRec·세팅 쉬운 설명서](docs/NUREC-EASY-GUIDE-KO.md): 구성, 실행, 세 시나리오, 설정값과 수정 위치.
- [Ericsson Research 사례 해설](docs/ERICSSON-RESEARCH-KO.md): 공식 자료의 성격, 우리 실험과의 연결, 구현과 제안의 차이.

Public source and configuration history for the local passenger-interaction prototype.

공개 열람용 저장소입니다. 원본 수정에는 저장소의 쓰기 권한이 필요합니다.
권한 없는 방문자는 내용을 읽고 복사·포크하거나 변경 제안을 보낼 수 있지만,
원본 저장소에 직접 변경사항을 반영할 수 없습니다.
모델 원본·음성·실험 영상·인증정보는 포함하지 않습니다.

Five selectable NuRec conditions: four-lane blocked traffic, a weaving vehicle at night,
sudden dense fog, underbody noise, and a hybrid nighttime pedestrian crossing. Fog and noise share the source road. Passengers open the Hongik AI
notification, inspect an explanation, choose an action, then receive the observed
result and an end message. Scenario explanations use scripted simulator state;
they are not YOLO or LLM perception claims.

The five-minute fog trial stays clear for ten driving seconds, then builds dense
fog over five seconds, reaching the existing dense level at 15 seconds.
The current default fog/rattle path preserves original recorded traffic without
an inserted or relocated close lead. It follows the original camera corridor,
with bounded stabilization near the recorded rig pose. The older fog comparison
path (`--appearance-mode legacy`) requests an 8m bumper-to-bumper following gap; the
actual gap follows CARLA vehicle dynamics. A distance-increase choice still
widens the gap explicitly. A fixed-appearance sedan from the already-authorized
traffic assets replaces the distant-source hatchback for a clearer rear outline.
Close-range reconstruction softness remains; no new detail is generated by
upscaling. The truck's source time now follows continuous route projection
instead of jumping between nearest recorded poses.

The straight-ego night trial starts at a requested 5.5m bumper gap, previously
11m. The weaving path stays across the same two-lane boundary. Choosing to
increase distance still slows the actual CARLA vehicle toward a 28m gap.

## Run in the existing authorized environment

```powershell
python open_app.py
python launch_live.py --profile fog --quality high --traffic-load standard
python launch_live.py --profile rattle --quality high
```

The selector is at `http://127.0.0.1:8775/`; navigation at
`http://127.0.0.1:8774/navigation`. The iPhone companion is independently paired.

- `settings/runtime-lock.json`: engine, ports, performance presets and dependencies.
- `settings/scenarios.json`: scenario timing and traffic settings.
- `docs/SETUP.md`: local runtime/data prerequisites and reproduction limits.
- `course_ui/`: the versioned navigation interface and licensed browser dependencies.
- `map_context.py` / `map_context.js`: cached OSM building footprints and roads,
  with actual CARLA vehicle positions on the navigation map. Context is loaded
  once per source; the driving renderer performs no extra inference for it.
- `record_three_scenarios.py`: record each current 720p route and copy verified
  silent MP4s into the local course folder's `시나리오별 주행영상` directory.
- `test_*.py`: focused behavior and integration checks.
- `validate_*.py`: actual local-driving checks; generated results stay outside Git.

Original NVIDIA/CARLA model archives, copied proprietary SDK sources, generated
private compatibility modules, recordings, detailed performance traces, music,
voice waveforms, pairing state, certificates and private keys are excluded. The
source-only allowlist is intentional. A clone needs the separately authorized
runtime and model data; it is not a bundled simulator installer.

The requested 30 FPS cap does not establish actual 30 FPS performance. Fog uses
an approximate depth-based atmospheric composite, not a relit or physically
simulated weather capture. The supplied scene can still contain reconstruction
limitations near its image edges.

Third-party browser code retains its own notices: Three.js r180 (MIT) and
Pretendard (SIL OFL). See `course_ui/vendor/`.
Building/road map data is © OpenStreetMap contributors, available under ODbL:
https://www.openstreetmap.org/copyright. Geographic caches remain local, outside
Git. These footprints are map context, not buildings detected from the camera;
an unmapped/forest segment may have no buildings.


## 보행자와 서로 양보

50번 시작 화면에 네 번째 독립 조건을 추가했습니다. 사람과 차량이 서로 기다리다가 양보 안내·모의 관제·대기 선택에 따라 횡단과 재출발이 이어집니다. [실행·동작·검증 범위](docs/PEDESTRIAN-YIELD-KO.md).

장면 음성은 내비를 뒤로 보내도 유지하며, 취객 발소리는 실제 신발 접촉 녹음을 사용합니다. [소리 활성화·출처·검증 범위](docs/SCENE-AUDIO-KO.md).

[연구실 아이패드 연결·시나리오 정렬·현장 수정 보존](docs/LAB-IPAD-AND-ALIGNMENT-KO.md): 현재 PC의 QR로 모바일을 연결하고, 55번 읽기 전용 연결 보고서로 엔진·내비·게이트웨이 구성을 확인합니다. 주행 검사는 `validate_native_alignment.py`로 수행하며 현장 참가자 주행 중에는 실행하지 않습니다.
# 노트북·연구실 공통 설정 (2026-11-11)

[통합 사용 설명서](docs/COMPLETE-USER-GUIDE-KO.md) · [편집 가능한 Google 설명서](https://docs.google.com/document/d/1W_Dxo7VV-BwCVcCsfQggS7lbRbohHPLF5G30roEA7as/edit)

노트북 실행은 `60_START_LAPTOP.bat`, 연구실 6축 실행은 `62_START_MOTION_PROFILE.bat`입니다.
공통 설정 파일과 SSD·Drive·GitHub 사용법은 [설정 공유 안내](docs/LAPTOP-AND-LAB-SHARING-KO.md)를 확인하세요.
