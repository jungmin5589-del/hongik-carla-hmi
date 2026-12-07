import ast
from pathlib import Path
import unittest
from s2_signal_timing import RouteGreenWindow


class Light:
    def __init__(self, ident, green=10., fail=False):
        self.id=ident
        self.green=green
        self.writes=[]
        self.fail=fail
        self.group=[self]

    def get_group_traffic_lights(self):
        return self.group

    def get_green_time(self):
        return self.green

    def set_green_time(self, value):
        self.writes.append(value)
        self.green=value
        if self.fail:
            raise RuntimeError('RPC failed')


class SignalTimingTests(unittest.TestCase):
    def manager(self, *lights):
        self.events=[]
        return RouteGreenWindow([{'light':light} for light in lights],
                                lambda event, **data:self.events.append((event,data)))

    def test_route_only_deduplicated_and_original_restored(self):
        own=Light(1);cross=Light(2)
        timing=self.manager(own,own)
        timing.apply()
        self.assertEqual(own.writes,[60.])
        self.assertEqual(cross.writes,[])
        self.assertEqual(timing.restore(),[])
        self.assertEqual(own.writes,[60.,10.])
        self.assertEqual(timing.restore(),[])
        self.assertEqual(len(own.writes),2)

    def test_existing_long_green_never_shortened(self):
        light=Light(1,75.)
        timing=self.manager(light);timing.apply();timing.restore()
        self.assertEqual(light.writes,[])

    def test_double_apply_preserves_original(self):
        light=Light(1)
        timing=self.manager(light);timing.apply()
        with self.assertRaises(RuntimeError):timing.apply()
        timing.restore()
        self.assertEqual(light.green,10.)

    def test_bad_snapshot_prevents_all_mutations(self):
        first=Light(1);bad=Light(2,float('nan'))
        timing=self.manager(first,bad)
        with self.assertRaises(ValueError):timing.apply()
        self.assertEqual(first.writes,[])

    def test_partial_rpc_failure_rolls_back_and_can_retry(self):
        first=Light(1);bad=Light(2,fail=True)
        timing=self.manager(first,bad)
        with self.assertRaises(RuntimeError):timing.apply()
        self.assertEqual(first.green,10.)
        self.assertEqual(timing.original,{2:10.})
        bad.fail=False
        self.assertEqual(timing.restore(),[])
        self.assertEqual(bad.green,10.)

    def test_closed_log_does_not_prevent_restoration(self):
        lights=[Light(1),Light(2)]
        timing=self.manager(*lights);timing.apply()
        def closed(*args,**kwargs):raise ValueError('closed file')
        timing.log=closed
        self.assertEqual(timing.restore(),[])
        self.assertEqual([l.green for l in lights],[10.,10.])

    def test_only_green_duration_is_mutated(self):
        source=Path(__file__).with_name('s2_signal_timing.py').read_text(encoding='utf-8')
        attrs={n.func.attr for n in ast.walk(ast.parse(source))
               if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)}
        self.assertTrue('set_green_time' in attrs)
        self.assertFalse(attrs & {'set_state','freeze','reset_group','set_red_time','set_yellow_time'})


    def test_cross_green_shortened_but_unrelated_light_untouched(self):
        own=Light(1);cross=Light(2);unrelated=Light(3)
        own.group=[own,cross]
        timing=self.manager(own,own);timing.apply()
        self.assertEqual(own.green,60.)
        self.assertEqual(cross.green,3.)
        self.assertEqual(unrelated.writes,[])
        timing.restore()
        self.assertEqual((own.green,cross.green),(10.,10.))

    def test_route_priority_when_groups_overlap(self):
        a,b,c=Light(1),Light(2),Light(3)
        a.group=b.group=[a,b,c]
        timing=self.manager(a,b);timing.apply()
        self.assertEqual((a.green,b.green,c.green),(60.,60.,3.))
        self.assertEqual(c.writes,[3.])

    def test_shorter_cross_green_not_lengthened(self):
        own,cross=Light(1),Light(2,2.)
        own.group=[own,cross]
        timing=self.manager(own);timing.apply()
        self.assertEqual(cross.writes,[])

    def test_cross_failure_restores_route_as_well(self):
        own,cross=Light(1),Light(2,fail=True)
        own.group=[own,cross]
        timing=self.manager(own)
        with self.assertRaises(RuntimeError):timing.apply()
        self.assertEqual(own.green,10.)
        cross.fail=False
        self.assertEqual(timing.restore(),[])
        self.assertEqual(cross.green,10.)

    def test_integration_night_only_and_neutral_before_restoration(self):
        source=Path(__file__).with_name('native_carla.py').read_text(encoding='utf-8')
        tree=ast.parse(source)
        setup=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='setup')
        night=[n for n in ast.walk(setup) if isinstance(n,ast.If) and ast.unparse(n.test)=="profile == 'night'"]
        self.assertTrue(any('RouteGreenWindow' in ast.unparse(n) for n in night))
        clear=next(n for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='clear_actors')
        code=ast.unparse(clear)
        self.assertLess(code.index('self.motion.detach()'),code.index('timing.restore()'))
        self.assertLess(code.index('self.scenario = None'),code.index('if timing_failed:'))


if __name__=='__main__':unittest.main()
