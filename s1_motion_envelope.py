"""Approved S1 body-longitudinal input gain; never opens sockets or changes limits."""
import math

BOOST = 1.3
HOLD_SECONDS = 60.0
END_SECONDS = 80.0


def surge_gain(elapsed, running=True):
    """Use the scenario driving clock, not wall time or world time."""
    if not running or not math.isfinite(elapsed) or elapsed <= 0:
        return 1.0
    if elapsed <= HOLD_SECONDS:
        return BOOST
    if elapsed >= END_SECONDS:
        return 1.0
    u = (elapsed - HOLD_SECONDS) / (END_SECONDS - HOLD_SECONDS)
    return BOOST + (1.0 - BOOST) * u * u * (3.0 - 2.0 * u)


class S1SurgeEnvelope:
    def __init__(self, drive_clock):
        self.drive_clock = drive_clock
        self.status = dict(enabled=True, boost=BOOST, hold_s=HOLD_SECONDS,
                           end_s=END_SECONDS, elapsed_s=0.0, running=False, gain=1.0,
                           clock='scenario driving elapsed seconds', axis='surge input')

    def __call__(self, data):
        elapsed, running = self.drive_clock()
        gain = surge_gain(elapsed, running)
        self.status.update(elapsed_s=elapsed if math.isfinite(elapsed) else None,
                           running=bool(running), gain=gain)
        if gain == 1.0:
            return data  # Exact baseline passthrough after 80 s and when paused.
        acc = data['acceleration']
        yaw = math.radians(data['rotation']['yaw'])
        c, s = math.cos(yaw), math.sin(yaw)
        longitudinal = acc['x'] * c + acc['y'] * s
        extra = longitudinal * (gain - 1.0)
        data['acceleration'] = dict(acc, x=acc['x'] + extra * c,
                                    y=acc['y'] + extra * s)
        return data
