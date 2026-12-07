import ast
from pathlib import Path
import unittest
from s2_signal_timing import RouteGreenWindow


class Light:
    def __init__(self, ident, green=10., yellow=3., red=2.):
        self.id=ident
        self.times=dict(green=green,yellow=yellow,red=red)
        self.writes=[]
        self.fail=None
        self.group=[self]

    def get_group_traffic_lights(self):
        return self.group

    def __getattr__(self, name):
        for phase in ('green','yellow','red'):
            if name=='get_'+phase+'_time':
                return lambda phase=phase:self.times[phase]
            if name=='set_'+phase+'_time':
                def write(value,phase=phase):
                    self.times[phase]=value
                    self.writes.append((phase,value))
                    if self.fail==phase:raise RuntimeError('RPC failed')
                return write
        raise AttributeError(name)


def group(size=4):
    lights=[Light(i+1) for i in range(size)]
    for light in lights:light.group=lights
    return lights


class SignalTimingTests(unittest.TestCase):
    def manager(self, *lights):
        self.events=[]
        return RouteGreenWindow([{'light':light} for light in lights],
                                lambda event, **data:self.events.append((event,data)))

    def test_four_pole_cycle_red_exactly_ten_and_route_yellow_preserved(self):
        lights=group();own=lights[0]
        timing=self.manager(own);timing.apply()
        self.assertEqual(own.times,dict(green=60.,yellow=3.,red=1.))
        self.assertEqual(own.times['red']+sum(sum(l.times.values()) for l in lights[1:]),10.)
        self.assertTrue(all(l.times==dict(green=1.,yellow=1.,red=1.) for l in lights[1:]))
        timing.restore()
        self.assertTrue(all(l.times==dict(green=10.,yellow=3.,red=2.) for l in lights))

    def test_duplicate_lanes_do_not_duplicate_mutations(self):
        lights=group();timing=self.manager(lights[0],lights[0]);timing.apply()
        self.assertEqual(len(lights[0].writes),2)
        self.assertEqual([len(l.writes) for l in lights[1:]],[3,3,3])
        timing.restore();counts=[len(l.writes) for l in lights]
        self.assertEqual(timing.restore(),[])
        self.assertEqual(counts,[len(l.writes) for l in lights])

    def test_unrelated_signals_untouched(self):
        lights=group();unrelated=Light(99)
        self.manager(lights[0]).apply()
        self.assertEqual(unrelated.writes,[])

    def test_two_and_three_pole_groups_keep_ten_second_red(self):
        for size in (2,3):
            lights=group(size);timing=self.manager(lights[0]);timing.apply()
            budget=lights[0].times['red']+sum(sum(l.times.values()) for l in lights[1:])
            self.assertAlmostEqual(budget,10.)
            timing.restore()

    def test_multiple_route_directions_rejected_before_mutation(self):
        lights=group();timing=self.manager(lights[0],lights[1])
        with self.assertRaises(ValueError):timing.apply()
        self.assertTrue(all(not l.writes for l in lights))

    def test_existing_long_green_never_shortened(self):
        lights=group();lights[0].times['green']=75.
        timing=self.manager(lights[0]);timing.apply();timing.restore()
        self.assertFalse(any(p=='green' for p,v in lights[0].writes))

    def test_double_apply_preserves_original(self):
        lights=group();timing=self.manager(lights[0]);timing.apply()
        with self.assertRaises(RuntimeError):timing.apply()
        timing.restore()
        self.assertEqual(lights[0].times['green'],10.)

    def test_bad_snapshot_prevents_all_mutations(self):
        lights=group();lights[2].times['red']=float('nan')
        timing=self.manager(lights[0])
        with self.assertRaises(ValueError):timing.apply()
        self.assertTrue(all(not l.writes for l in lights))

    def test_partial_cross_rpc_failure_rolls_back_all_phases_and_can_retry(self):
        lights=group();bad=lights[2];bad.fail='yellow'
        timing=self.manager(lights[0])
        with self.assertRaises(RuntimeError):timing.apply()
        self.assertEqual(timing.original,{(bad.id,'yellow'):3.})
        bad.fail=None
        self.assertEqual(timing.restore(),[])
        self.assertTrue(all(l.times==dict(green=10.,yellow=3.,red=2.) for l in lights))

    def test_closed_log_does_not_prevent_restoration(self):
        lights=group();timing=self.manager(lights[0]);timing.apply()
        def closed(*args,**kwargs):raise ValueError('closed file')
        timing.log=closed
        self.assertEqual(timing.restore(),[])
        self.assertTrue(all(l.times==dict(green=10.,yellow=3.,red=2.) for l in lights))

    def test_no_state_forcing_or_freezing(self):
        source=Path(__file__).with_name('s2_signal_timing.py').read_text(encoding='utf-8')
        for name in ('set_state','freeze','reset_group'):
            self.assertNotIn(name,source)
        # Fake lights implement duration access only: state mutations would fail.
        lights=group();timing=self.manager(lights[0]);timing.apply();timing.restore()

    def test_restoration_uses_measured_values_not_map_defaults(self):
        lights=group()
        for i,l in enumerate(lights):l.times=dict(green=7.+i,yellow=2.+i,red=1.5+i)
        old=[dict(l.times) for l in lights]
        timing=self.manager(lights[0]);timing.apply();timing.restore()
        self.assertEqual([l.times for l in lights],old)

    def test_each_group_gets_budget_and_change_events(self):
        lights=group();timing=self.manager(lights[0]);timing.apply()
        budgets=[d for e,d in self.events if e=='s2_signal_red_budget']
        self.assertEqual(len(budgets),1)
        self.assertEqual(budgets[0]['red_s'],10.)
        self.assertEqual({d['phase'] for e,d in self.events if e=='s2_signal_duration'},
                         {'green','yellow','red'})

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
