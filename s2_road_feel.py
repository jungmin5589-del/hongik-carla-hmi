"""S2 modest road feel; keeps the separate, unchanged S2FlatRoad calm preset."""
import math
from s2_flat_road import S2FlatRoad


class S2RoadFeel(S2FlatRoad):
    ACCEL_TAU = 0.15
    HORIZONTAL_GAIN = 1.10
    ROAD_GAIN = 0.75
    ROAD_TAU = 0.08

    def __init__(self):
        super().__init__()
        self._vertical = self._bank = 0.0
        self.status = dict(enabled=True, mode='road-feel', acceleration_tau_s=self.ACCEL_TAU,
                           horizontal_gain=self.HORIZONTAL_GAIN, road_gain=self.ROAD_GAIN,
                           road_tau_s=self.ROAD_TAU, road_tilt=True)

    def __call__(self, data):
        # Same time-step handling as the calm version; super updates _time.
        stamp=data.get('sim_time');dt=self.NOMINAL_DT
        if stamp is not None and math.isfinite(stamp) and self._time is not None and stamp>self._time:
            dt=min(stamp-self._time,0.10)
        out=super().__call__(data)
        alpha=-math.expm1(-dt/self.ROAD_TAU)
        self._vertical += alpha*(data['acceleration']['z']*self.ROAD_GAIN-self._vertical)
        self._bank += alpha*(data['rotation']['roll']*self.ROAD_GAIN-self._bank)
        out['acceleration']['x'] *= self.HORIZONTAL_GAIN
        out['acceleration']['y'] *= self.HORIZONTAL_GAIN
        # The engine subtracts gravity. Only road dynamics return, not the old
        # -2.943 offset that moved up/down on entry to and exit from turns.
        out['acceleration']['z'] = self.GRAVITY_REFERENCE+self._vertical
        out['rotation']['roll'] = self._bank
        # Pitch cue stays zero (profile A baseline); do not invent a grade cue.
        return out
