# 홍익이 · 실험실 최종 UX 실험

**2026-12-06 · `20261206-lab-final-v18` · CARLA 0.9.16 · 모션 OFF**

- 최종 실행 브랜치: [`codex/lab-final-20261205`](https://github.com/jungmin5589-del/hongik-carla-hmi/tree/codex/lab-final-20261205)
- [실험실 전달·설치·진행 안내](docs/LAB-FINAL-20261205-KO.md)
- [브라우저용 안내](LAB_FINAL_GUIDE.html)

기존 완전 실행본을 업데이트한 뒤, 폴더 맨 위의 **00_START_EXPERIMENT.bat** 또는 **live/64_START_EXPERIMENT.bat**를 실행합니다.
실험 화면은 `http://127.0.0.1:8774/experiment`이며, 연습 → 정체 OFF/ON → 졸음운전 OFF/ON을 운영합니다.

참가자 ID를 입력하고 회차를 선택하면 내비게이션과 주행을 준비합니다. 주행 후 설문은 같은 회차의 UX·선택·실행·차량 신호와 묶입니다. 참가자 없는 테스트는 실험 DB에서 제외합니다.

진행자가 참가자 언어(한국어·English·简体中文)와 안내 음성을 들을 기기(PC 또는 아이패드)를 지정합니다. 새 설문 척도는 1~7이고 주관식은 입력 또는 최대 55초 구술 후 수정할 수 있습니다. [설문과 기록](docs/POST_DRIVE_SURVEY_KO.md)

PC별 DB는 내부 디스크에 보관하고, 설정된 비공개 Drive에는 PC별 하위 폴더로 백업합니다. 참가자 기록을 공개 GitHub 코드와 함께 올리지 않습니다.

최종 ZIP은 기존 엔진·Python이 있는 실행본을 위한 업데이트입니다. 새 Clone만으로 엔진·음성·모델이 설치되지는 않습니다. 연구실에서 고친 코드가 알려진 배포본과 다르면 설치를 멈추고 충돌을 표시합니다. 로컬 설정·6축/WebSocket 코드·DLL·기존 기록·인증서는 덮어쓰지 않습니다.

주행 수정은 노트북의 실제 CARLA에서 확인했지만, 전체 조건·입력·언어 조합과 연구실 6축을 모두 검증한 것은 아닙니다. 64번은 물리 모션을 켜지 않습니다. 기존 6축 프로파일은 현장 담당자와 별도로 검증합니다.

이전 안내는 [보관본](docs/README-ARCHIVE-BEFORE-FINAL-20261205.md)에 있습니다.

정체 행렬의 접촉·3차로 합류 지연 수정과 확인 범위: [수정 기록](docs/CONGESTION-COLUMN-BRAKING-20261205-KO.md), [검증 범위](docs/LAB-FINAL-VALIDATION-20261205-KO.md).
