# 홍익이 · 연구실 S1/S2 실험 앱

**2026-12-07 · 20261207-lab-v18-anxiety8 · CARLA 0.9.16**

- 현재 작업 브랜치: [codex/lab-s1-s2-launch-audio-display](https://github.com/jungmin5589-del/hongik-carla-hmi/tree/codex/lab-s1-s2-launch-audio-display)
- [오늘 전체 변경·실행·잔잔한 S2 복원 안내](docs/DAILY-CHANGES-20261207-KO.md)
- [HTML 안내](LAB_DAILY_GUIDE.html)
- [기존 링크의 최신 업데이트 ZIP](https://drive.google.com/file/d/14R6YqEq_Qh0ciqdNNXFOXYORaB8XOde4/view)

오늘은 v18 통합, 초기 교통·추월 소리, 한국어/영어/중국어 화면, 언어 즉시 전환, 설문 제출 접근성, QR 연결, 화면 품질·표시 처리와 S1/S2 모션을 반영했다. S1은 0~60초 종방향 입력 1.3배, 60~80초 기존값으로 복귀한다. S2는 전후·좌우 입력 1.10배와 짧은 평활, 상하·Roll 노면 반응 75%를 쓴다. 잔잔한 anxiety7은 복원 가능하다.

기존 연구실 바탕화면의 실험 실행 버튼은 설치된 HJI/MH 경로를 사용한다. 일반 ZIP의 00_START_EXPERIMENT.bat / live/64_START_EXPERIMENT.bat 기본은 물리 모션 OFF이며, 다른 PC에 MH·모니터 설정을 자동 복제하지 않는다. 모션 변경 후 빈 플랫폼 확인과 실제 장비 실행은 사용자가 한다.

ZIP은 기존 CARLA/Python 실행본을 위한 업데이트다. 모션 연결·collector의 승인된 변경만 포함하며, 알려지지 않은 현장 수정본은 충돌로 중단한다. 엔진/DLL, 로컬 설정, 참가자 기록, 인증 정보는 보존한다. GitHub에 참가자 DB·실험 원본 로그·비밀값·모델을 올리지 않는다.

최신 모션 관련 60개 테스트와 50010 합성 입력 검증은 통과했다. 이는 전체 시나리오의 무접촉 보장이나 실제 탑승 검증을 뜻하지 않는다. [S1 모션](docs/S1_MOTION_ENVELOPE.md), [S2 최신값](docs/S2_ROAD_FEEL.md), [잔잔한 버전](docs/S2_FLAT_HEAVE.md).

[이전 v18 전달 안내](docs/LAB-FINAL-20261205-KO.md)는 당시 기록이다. 오늘 설치 순서는 최신 변경 안내를 따른다.
