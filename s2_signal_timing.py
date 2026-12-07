"""Temporary route-specific green windows; never force states or freeze lights."""
import math

ROUTE_GREEN_SECONDS = 60.
CROSS_GREEN_SECONDS = 3.


class RouteGreenWindow:
    def __init__(self, stops, log):
        route_lights = {stop['light'].id: stop['light'] for stop in stops}
        self.route_ids = set(route_lights)
        self.lights = dict(route_lights)
        # CARLA cycles the other poles before giving our approach green again.
        # Shorten those green phases too; yellow/all-red clearance stays intact.
        for light in route_lights.values():
            for other in light.get_group_traffic_lights():
                self.lights[other.id] = other
        self.log = log
        self.original = {}

    def _record(self, event, **data):
        try:
            self.log(event, **data)
        except Exception:
            # A closed session log must not prevent restoring the next light.
            print(event, data, flush=True)

    def apply(self):
        if self.original:
            raise RuntimeError('Signal timing already applied or awaiting restoration')
        # Read every duration before the first mutation.
        values = {ident: float(light.get_green_time()) for ident, light in self.lights.items()}
        if any(not math.isfinite(v) or v <= 0 for v in values.values()):
            raise ValueError('Invalid original green duration')
        try:
            for ident, light in self.lights.items():
                old = values[ident]
                new = max(old, ROUTE_GREEN_SECONDS) if ident in self.route_ids else min(old, CROSS_GREEN_SECONDS)
                if new == old:
                    continue
                # Register before RPC: a failed reply may still have changed the server.
                self.original[ident] = old
                light.set_green_time(new)
                self._record('s2_signal_green_window', light_id=ident,
                         original_green_s=old, requested_green_s=new,
                         approach="route" if ident in self.route_ids else "cross")
        except Exception:
            self.restore()
            raise

    def restore(self):
        failed = []
        for ident, original in list(self.original.items()):
            try:
                self.lights[ident].set_green_time(original)
            except Exception as exc:
                failed.append(ident)
                self._record('s2_signal_restore_failed', light_id=ident, error=str(exc))
            else:
                del self.original[ident]
                self._record('s2_signal_green_restored', light_id=ident, green_s=original)
        return failed
