"""S2 motion-only flat-road input, before the unchanged motion engine/guards.

CARLA acceleration is gravity-free; profile A nevertheless subtracts 9.81
when creating Heave. Supplying that reference cancels the offset and yields
zero Heave, including during changes in the engine's turn attenuation.
This is conditioned motion input, never raw telemetry or vehicle physics.
"""
import math


class S2FlatRoad:
    GRAVITY_REFERENCE = 9.81
    ACCEL_TAU = 0.35
    NOMINAL_DT = 0.04

    def __init__(self):
        self._lon = self._lat = 0.0
        self._time = None
        self.status = dict(enabled=True, acceleration_tau_s=self.ACCEL_TAU,
                           road_tilt=False, heave_target=0.0)

    def __call__(self, data):
        stamp = data.get('sim_time')
        dt = self.NOMINAL_DT
        if stamp is not None and math.isfinite(stamp):
            if self._time is not None and stamp > self._time:
                # A long input gap must not release the stored filter as a jump.
                dt = min(stamp - self._time, 0.10)
            self._time = stamp
        alpha = -math.expm1(-dt / self.ACCEL_TAU)
        acc, rot = data['acceleration'], data['rotation']
        yaw = math.radians(rot['yaw'])
        c, s = math.cos(yaw), math.sin(yaw)
        lon = acc['x'] * c + acc['y'] * s
        lat = -acc['x'] * s + acc['y'] * c
        self._lon += alpha * (lon - self._lon)
        self._lat += alpha * (lat - self._lat)
        return dict(data,
                    acceleration=dict(x=self._lon*c-self._lat*s,
                                      y=self._lon*s+self._lat*c,
                                      z=self.GRAVITY_REFERENCE),
                    rotation=dict(rot, roll=0.0, pitch=0.0, pitch_cue=0.0))
