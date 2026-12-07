import carla
import time
import os
import sys
import threading
"""
역할 : CARLA에 데이터 요청, 6dof & DB & Websocket 으로 분배.
"""

# data-server 디렉터리를 sys.path에 올려서 시나리오 프로세스에서 import 해도
# `from sender.udp_sender ...`가 동작하도록 보정
_DATA_SERVER_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _DATA_SERVER_DIR not in sys.path:
    sys.path.insert(0, _DATA_SERVER_DIR)

from sender.udp_sender import process_and_send_6dof, reset_pipeline, send_neutral, DT
from sender.udp_sender import sock
from sender.websocket_sender import start_ws_server, publish_frame, stop_ws_server


def _viewer_frame(data, map_short, actor_id):
    """collector data → HDMap 웹 뷰어(index.html)가 받는 프레임 형식."""
    p = data["position"]
    r = data["rotation"]
    return {
        "map": map_short,
        "id": actor_id,
        "x": round(p["x"], 3),
        "y": round(p["y"], 3),
        "z": round(p["z"], 3),
        "yaw": round(r["yaw"], 2),
        "speed": round(data["speed_kmh"], 2),
        "t": round(data["real_time"], 3),
    }


def _build_data(snapshot, vehicle):
    transform = vehicle.get_transform()
    velocity = vehicle.get_velocity()
    accel = vehicle.get_acceleration()
    angular_vel = vehicle.get_angular_velocity()

    speed = (
        (velocity.x ** 2 + velocity.y ** 2 + velocity.z ** 2) ** 0.5
    ) * 3.6

    return {
        "frame": snapshot.frame,
        "sim_time": snapshot.timestamp.elapsed_seconds,
        "real_time": time.time(),
        "speed_kmh": speed,
        "position": {
            "x": transform.location.x,
            "y": transform.location.y,
            "z": transform.location.z,
        },
        "rotation": {
            "roll": transform.rotation.roll,
            "pitch": transform.rotation.pitch,
            "yaw": transform.rotation.yaw,
        },
        "velocity": {
            "x": velocity.x,
            "y": velocity.y,
            "z": velocity.z,
        },
        "acceleration": {
            "x": accel.x,
            "y": accel.y,
            "z": accel.z,
        },
        "angular_velocity": {
            "x": angular_vel.x,
            "y": angular_vel.y,
            "z": angular_vel.z,
        },
    }


class AccelSpikeGuard:
    """한 샘플만 튀는 가속도(도로 이음매·물리 접촉 글리치)를 6DOF 입력 전에 걸러낸다.

    2026-11-25 s1(정체) 1분 41초: Town04 x≈87~92 도로 이음매에서 sway/heave 가
    한 프레임씩 튀고, 이후 전후 가속도가 프레임마다 ±3 m/s² 로 번갈아 튀었다.
    - 직전 출력과 차이가 jump 이하 → 그대로 통과 (정상 주행엔 지연 0)
    - 크게 튄 샘플 → 직전 값 유지(최대 max_hold 샘플). 다음 샘플이 그 튄 값과
      가까우면 진짜 변화로 보고 받아들인다(계단 변화는 1샘플 지연만).
    - 계속 크게 흔들리면 max_hold 이후 jump 만큼씩만 따라간다(값이 굳지 않게).
    Rust/Python 백엔드 모두 이 collector 의 data 를 쓰므로 양쪽에 같이 적용된다.
    """
    AXES = ("x", "y", "z")

    def __init__(self, jump=1.0, max_hold=2):
        self.jump = float(jump)
        self.max_hold = int(max_hold)
        self.reset()

    def reset(self):
        self.out = None
        self.pending = {a: None for a in self.AXES}
        self.held = {a: 0 for a in self.AXES}
        self.rejected = 0

    def __call__(self, accel):
        if self.out is None:
            self.out = {a: accel[a] for a in self.AXES}
            return dict(self.out)
        result = {}
        for a in self.AXES:
            v, prev, pend = accel[a], self.out[a], self.pending[a]
            if abs(v - prev) <= self.jump:
                out, self.pending[a], self.held[a] = v, None, 0
            elif pend is not None and abs(v - pend) <= self.jump:
                out, self.pending[a], self.held[a] = v, None, 0
            elif self.held[a] < self.max_hold:
                out, self.pending[a] = prev, v
                self.held[a] += 1
                self.rejected += 1
            else:
                # 계속 크게 흔들림: 최근 두 샘플의 중간값 쪽으로만 따라간다.
                # (최신 값 쪽으로 가면 ±3 교대 떨림이 0/1 계단파가 되어 EMA 를 통과함 — 19:44 회차)
                mid = 0.5 * (v + pend) if pend is not None else v
                out = prev + max(-self.jump, min(self.jump, mid - prev))
                self.pending[a], self.held[a] = v, 0
            result[a] = out
        self.out = result
        return dict(result)


class MotionConditioner:
    """시나리오별 6DOF 입력 축소 (Rust/Python 백엔드 공통 — process 전에 data 를 조정).

    2026-11-25 s1(정체) 리그 피드백: 기본 주행 앞뒤가 s2 보다 큼, 1:08 좌우(roll) 출렁임,
    오르막 꼭대기 heave 출렁임. 프로파일 A 상수(Rust 엔진 내장)는 그대로 두고 입력만 줄인다.
      surge : 차체 전후 가속도 × surge
      sway  : 차체 좌우 가속도 × sway
      heave : 수직 가속도 × heave  (heave 기준값 -9.81×0.3 은 그대로 유지됨)
      roll  : 차체 roll 각 × roll, 시정수 roll_tau 초로 평활 (도로 기울기 변화가 툭 바뀌지 않게)
      pitch_down / pitch_up : 도로 경사(차체 pitch 각, deg)를 pitch_tau 초로 평활하고
              pitch_deadband 를 뺀 만큼 × 계수 → rotation["pitch_cue"] (프로파일 A 출력 pitch 에 더해짐).
              내리막 = 음수(코 다운, 제동 틸트와 같은 방향). 0 이면 꺼짐 (2026-11-25 내리막 체감).
    """

    def __init__(self, surge=1.0, sway=1.0, heave=1.0, roll=1.0, roll_tau=0.0,
                 pitch_down=0.0, pitch_up=0.0, pitch_deadband=0.0, pitch_tau=0.0, dt=DT):
        self.k = dict(surge=float(surge), sway=float(sway), heave=float(heave), roll=float(roll))
        self.alpha = 1.0 if roll_tau <= 0 else dt / (roll_tau + dt)
        self._roll = None
        self.pitch_down, self.pitch_up = float(pitch_down), float(pitch_up)
        self.pitch_deadband = float(pitch_deadband)
        self.pitch_alpha = 1.0 if pitch_tau <= 0 else dt / (pitch_tau + dt)
        self._slope = None

    def __call__(self, data):
        import math
        acc, rot = data["acceleration"], data["rotation"]
        yaw = math.radians(rot["yaw"])
        c, s = math.cos(yaw), math.sin(yaw)
        lon = (acc["x"] * c + acc["y"] * s) * self.k["surge"]
        lat = (-acc["x"] * s + acc["y"] * c) * self.k["sway"]
        data["acceleration"] = {"x": lon * c - lat * s, "y": lon * s + lat * c, "z": acc["z"] * self.k["heave"]}
        r = rot["roll"] * self.k["roll"]
        self._roll = r if self._roll is None else self._roll + self.alpha * (r - self._roll)
        data["rotation"] = dict(rot, roll=self._roll)
        if self.pitch_down or self.pitch_up:
            p = rot["pitch"]
            self._slope = p if self._slope is None else self._slope + self.pitch_alpha * (p - self._slope)
            excess = abs(self._slope) - self.pitch_deadband
            gain = self.pitch_down if self._slope < 0 else self.pitch_up
            cue = 0.0 if excess <= 0 else gain * excess * (1.0 if self._slope > 0 else -1.0)
            data["rotation"]["pitch_cue"] = cue
        return data


# ──────────────────────────────────────────────────────────────
# 백그라운드 모드용 상태
# ──────────────────────────────────────────────────────────────
_stop_event = threading.Event()
_thread = None


def _collector_loop(world, vehicle, spike_guard=None, conditioner=None, sample_transform=None):
    print("[Collector] 6DOF 송신 루프 시작 (background)")
    map_short = world.get_map().name.split("/")[-1]
    actor_id = vehicle.id
    next_due = None
    while not _stop_event.is_set():
        try:
            # 동기 시나리오: 메인 루프의 world.tick() / 비동기 시나리오: 서버 tick → 그 tick을 기다림
            snapshot = world.wait_for_tick(seconds=2.0)
        except RuntimeError:
            continue

        if not vehicle.is_alive:
            print("[Collector] ego 차량이 사라짐 → 루프 종료")
            break

        # 비동기(가변 tick) 월드에서도 6DOF 파이프라인이 가정하는 DT(25Hz)로 처리.
        # A 의 yaw cue 는 프레임당 heading 변화량이라 tick 수에 비례해 커지기 때문.
        # 시뮬레이션 시간 기준 예정 시각 누적 → 평균 주기가 정확히 DT.
        sim_t = snapshot.timestamp.elapsed_seconds
        if next_due is not None and sim_t < next_due - 1e-4:
            continue
        next_due = sim_t + DT if next_due is None or sim_t - next_due > DT else next_due + DT

        data = _build_data(snapshot, vehicle)
        if spike_guard is not None:
            data["acceleration"] = spike_guard(data["acceleration"])
        if conditioner is not None:
            data = conditioner(data)
        if sample_transform is not None:
            data = sample_transform(data)
        motion = process_and_send_6dof(data)              # 6DOF UDP (+ 6축 반환)
        frame = _viewer_frame(data, map_short, actor_id)  # CARLA 위치 (HDMap 뷰어용)
        if isinstance(motion, dict):
            frame["motion"] = motion                      # 6DOF 6축·event 중첩 → ws_monitor 표시 (#6)
        publish_frame(frame)                              # 위치+6DOF 한 프레임 (yaw 충돌 없게 중첩)

    print("[Collector] 6DOF 송신 루프 종료")


def detach_collector(neutral=True):
    """백그라운드 루프만 멈춤(WS 서버·UDP 소켓 유지). 시나리오 전환/종료 때 사용.

    neutral=True 면 마지막 6축 값 → 0 으로 램프다운한 뒤 중립 패킷을 보낸다.
    """
    global _thread
    _stop_event.set()
    if _thread is not None:
        _thread.join(timeout=3.0)
        _thread = None
    if neutral:
        send_neutral()


def stop_collector():
    detach_collector(neutral=True)
    stop_ws_server()
    try:
        sock.close()
    except Exception:
        pass


# ──────────────────────────────────────────────────────────────
# 메인 엔트리포인트
#   - run_collector()                              → 단독 실행 (data-server/main.py)
#   - run_collector(world, vehicle, background=True) → 시나리오 내부에서 백그라운드 스레드로
# ──────────────────────────────────────────────────────────────

def run_collector(world=None, vehicle=None, background=False, spike_guard=False, scales=None, sample_transform=None):
    """spike_guard=True 면 AccelSpikeGuard 로 한 샘플짜리 가속도 튐을 걸러낸다(백그라운드 모드).
    scales={surge,sway,heave,roll,roll_tau} 면 MotionConditioner 로 6DOF 입력을 줄인다."""
    if background:
        if world is None or vehicle is None:
            raise ValueError("background=True 모드에서는 world와 vehicle을 넘겨야 합니다.")
        global _thread
        if _thread is not None and _thread.is_alive():
            print("[Collector] 이미 실행 중")
            return
        _stop_event.clear()
        reset_pipeline()   # 새 ego → 필터·리미터 상태 0 에서 시작
        start_ws_server()  # HDMap 웹 뷰어용 인프로세스 WebSocket 서버 (ws://127.0.0.1:8765)
        guard = AccelSpikeGuard() if spike_guard else None
        print(f"[Collector] 가속도 튐 필터: {'켜짐' if guard else '꺼짐'}")
        cond = MotionConditioner(**scales) if scales else None
        print(f"[Collector] 6DOF 입력 축소: {scales if cond else '없음'}")
        _thread = threading.Thread(
            target=_collector_loop, args=(world, vehicle, guard, cond, sample_transform), daemon=True
        )
        _thread.start()
        return

    # ── 단독 실행 모드 ────────────────────────────────────────
    # 1. CARLA 연결 설정
    client = carla.Client("localhost", 2000)
    client.set_timeout(10.0)
    world = client.get_world()

    # 2. request 주기 설정
    settings = world.get_settings()

    settings.synchronous_mode = True
    settings.fixed_delta_seconds = 0.02

    world.apply_settings(settings)

    # 3. 대상 차량(ego) 설정
    vehicle = None

    for actor in world.get_actors().filter('vehicle.*'):
        if actor.attributes.get('role_name') == 'hero':
            vehicle = actor
            break

    if vehicle is None:
        print("ego_vehicle을 찾을 수 없습니다.")
        exit()

    print("데이터 추출 및 분배를 시작합니다.")

    map_short = world.get_map().name.split("/")[-1]
    actor_id = vehicle.id
    start_ws_server()  # HDMap 웹 뷰어용 인프로세스 WebSocket 서버

    # 4. 메인 루프 (1프레임마다 반복)
    try:
        while True:
            world.tick()
            snapshot = world.get_snapshot()

            data = _build_data(snapshot, vehicle)

            # 1. 6DOF 전송
            process_and_send_6dof(data)

            # 2. DB 저장 예정
            # save_to_db(data)

            # 3. WebSocket 송신 (HDMap 웹 뷰어)
            publish_frame(_viewer_frame(data, map_short, actor_id))

            if data["frame"] % 50 == 0:
                print(f"[{data['frame']}] {data['speed_kmh']:.1f} km/h")

    except KeyboardInterrupt:
        print("종료")
    finally:
        stop_ws_server()
        sock.close()
