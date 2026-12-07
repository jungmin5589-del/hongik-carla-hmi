"""Reversible S2 signal durations; native group order and states remain in control."""
import math

ROUTE_GREEN_SECONDS = 60.
ROUTE_RED_SECONDS = 10.
ROUTE_CLEARANCE_SECONDS = 1.


class RouteGreenWindow:
    def __init__(self, stops, log):
        route_lights = {stop['light'].id: stop['light'] for stop in stops}
        self.route_ids = set(route_lights)
        self.lights = dict(route_lights)
        self.groups = {}
        for light in route_lights.values():
            group = {other.id: other for other in light.get_group_traffic_lights()}
            group[light.id] = light
            self.groups[light.id] = set(group)
            self.lights.update(group)
        self.log = log
        self.original = {}

    def _record(self, event, **data):
        try:
            self.log(event, **data)
        except Exception:
            print(event, data, flush=True)

    def apply(self):
        if self.original:
            raise RuntimeError('Signal timing already applied or awaiting restoration')
        # Snapshot every changed phase before writing; never assume map defaults.
        values = {(ident, phase): float(getattr(light, 'get_'+phase+'_time')())
                  for ident, light in self.lights.items()
                  for phase in ('green', 'yellow', 'red')}
        if any(not math.isfinite(v) or v <= 0 for v in values.values()):
            raise ValueError('Invalid original signal duration')
        plan = {}
        for ident, group in self.groups.items():
            if group & self.route_ids != {ident}:
                raise ValueError('Ten-second red requires one route approach per signal group')
            others = group - {ident}
            plan[ident, 'green'] = max(values[ident, 'green'], ROUTE_GREEN_SECONDS)
            plan[ident, 'red'] = ROUTE_CLEARANCE_SECONDS if others else ROUTE_RED_SECONDS
            if others:
                # 4-pole Town05: own all-red 1 + three poles * (1+1+1) = 10.
                phase_s = (ROUTE_RED_SECONDS-ROUTE_CLEARANCE_SECONDS)/(3*len(others))
                for other in others:
                    for phase in ('green', 'yellow', 'red'):
                        key = (other, phase)
                        if key in plan and plan[key] != phase_s:
                            raise ValueError('Inconsistent overlapping signal groups')
                        plan[key] = phase_s
        try:
            for (ident, phase), new in plan.items():
                old = values[ident, phase]
                if new == old:
                    continue
                # Register before RPC: a failed reply can still change the server.
                self.original[ident, phase] = old
                getattr(self.lights[ident], 'set_'+phase+'_time')(new)
                self._record('s2_signal_duration', light_id=ident, phase=phase,
                             original_s=old, requested_s=new,
                             approach='route' if ident in self.route_ids else 'cross')
            for ident, group in self.groups.items():
                self._record('s2_signal_red_budget', light_id=ident,
                             group_size=len(group), red_s=ROUTE_RED_SECONDS)
        except Exception:
            self.restore()
            raise

    def restore(self):
        failed = []
        for (ident, phase), original in list(self.original.items()):
            try:
                getattr(self.lights[ident], 'set_'+phase+'_time')(original)
            except Exception as exc:
                failed.append((ident, phase))
                self._record('s2_signal_restore_failed', light_id=ident, phase=phase, error=str(exc))
            else:
                del self.original[ident, phase]
                self._record('s2_signal_duration_restored', light_id=ident, phase=phase, seconds=original)
        return failed
