import ast
import copy
import math
from pathlib import Path
from types import SimpleNamespace as NS
import unittest

from s1_motion_envelope import surge_gain, S1SurgeEnvelope
from motion_link import MotionLink

ROOT = Path(__file__).resolve().parent


def sample(yaw=0.0, lon=2.0, lat=3.0):
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return dict(acceleration=dict(x=lon*c-lat*s, y=lon*s+lat*c, z=.4),
                rotation=dict(yaw=yaw, roll=1.2, pitch=-2.0, pitch_cue=-.03),
                speed_kmh=90.0, sim_time=10000.0)


class EnvelopeTests(unittest.TestCase):
    def test_schedule_and_smooth_endpoints(self):
        for t, expected in [(0,1),(.04,1.3),(30,1.3),(60,1.3),(65,1.253125),
                            (70,1.15),(75,1.046875),(80,1),(90,1)]:
            self.assertAlmostEqual(surge_gain(t),expected)
        values=[surge_gain(60+i*.01) for i in range(2001)]
        self.assertTrue(all(a>=b for a,b in zip(values,values[1:])))
        self.assertLess(abs(surge_gain(60.001)-surge_gain(60)),1e-8)
        self.assertLess(abs(surge_gain(79.999)-surge_gain(80)),1e-8)
        self.assertLessEqual(max(abs(b-a)/.01 for a,b in zip(values,values[1:])),.022501)

    def test_only_body_longitudinal_changes_in_every_heading(self):
        for yaw in [-180,-90,-30,0,45,90,179]:
            for lon in [-2,0,2]:
                data=sample(yaw,lon);before=copy.deepcopy(data)
                S1SurgeEnvelope(lambda:(30,True))(data)
                c,s=math.cos(math.radians(yaw)),math.sin(math.radians(yaw))
                a=data['acceleration']
                self.assertAlmostEqual(a['x']*c+a['y']*s,lon*1.3)
                self.assertAlmostEqual(-a['x']*s+a['y']*c,3.0)
                self.assertEqual(a['z'],before['acceleration']['z'])
                for key in ['rotation','speed_kmh','sim_time']:self.assertEqual(data[key],before[key])

    def test_pause_uses_no_wall_clock_and_resume_keeps_trial_time(self):
        clock=[65.0,True];env=S1SurgeEnvelope(lambda:tuple(clock))
        a=env(sample());clock[1]=False
        self.assertEqual(env(sample()),sample())
        clock[1]=True;self.assertEqual(env(sample()),a)
        self.assertEqual(env.status['elapsed_s'],65)

    def test_baseline_passthrough_and_new_trial_reset(self):
        clock=[81.0,True];env=S1SurgeEnvelope(lambda:tuple(clock));d=sample();acc=d['acceleration']
        self.assertIs(env(d),d);self.assertIs(d['acceleration'],acc)
        clock[0]=0;self.assertEqual(env(sample()),sample())
        clock[0]=1;self.assertAlmostEqual(env(sample())['acceleration']['x'],2.6)
        for t in [float('nan'),float('inf'),-1]:self.assertEqual(surge_gain(t),1)

    def test_attach_only_enables_for_s1_non_practice_with_clock(self):
        for profile,practice,clock,expected in [
            ('congestion',False,lambda:(1,True),True),
            ('congestion',True,lambda:(1,True),False),
            ('night',False,lambda:(1,True),False),
            ('fog',False,lambda:(1,True),False),
            ('congestion',False,None,False)]:
            link=MotionLink.__new__(MotionLink);link.status={'motion_profile':'A'};calls=[]
            link.detach=lambda:None
            def collect(world,ego,background=False,spike_guard=False,scales=None,sample_transform=None):
                calls.append((sample_transform,scales,spike_guard))
            link.collector=NS(run_collector=collect);link.ws=NS(publish_event=lambda *a,**k:None)
            link.attach(None,NS(id=1),profile,drive_clock=clock,practice=practice)
            transform,scales,guard=calls[0]
            self.assertEqual(isinstance(transform,S1SurgeEnvelope),expected)
            self.assertEqual(link.status['s1_surge_envelope']['enabled'],expected)
            if profile=='congestion':self.assertEqual(scales['surge'],.6)

    def test_old_collector_cannot_silently_skip_the_envelope(self):
        link=MotionLink.__new__(MotionLink);link.status={};link.detach=lambda:None
        link.collector=NS(run_collector=lambda world,ego,background:None)
        with self.assertRaisesRegex(RuntimeError,'updated collector'):
            link.attach(None,NS(id=1),'congestion',drive_clock=lambda:(1,True))

    def test_collector_applies_existing_conditioning_before_extra_gain(self):
        text=(ROOT/'data-server-py/collector/carla_collector.py').read_text(encoding='utf-8')
        tree=ast.parse(text);fn=next(n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='_collector_loop')
        sent=[];order=[];world=NS(get_map=lambda:NS(name='Carla/Maps/Town04'),
                                 wait_for_tick=lambda **kw:NS(timestamp=NS(elapsed_seconds=1.0)))
        def stage(label,gain):
            def apply(data):
                order.append(label);data['acceleration']['x']*=gain;return data
            return apply
        def guard(acc):order.append('guard');return acc
        ns=dict(_stop_event=NS(is_set=lambda:bool(sent)),DT=.04,
                _build_data=lambda *a:sample(lon=1),process_and_send_6dof=lambda d:sent.append(copy.deepcopy(d)),
                _viewer_frame=lambda *a:{},publish_frame=lambda d:None)
        exec(compile(ast.Module(body=[fn],type_ignores=[]),'<collector-loop>','exec'),ns)
        ns['_collector_loop'](world,NS(id=1,is_alive=True),guard,stage('conditioner',.6),stage('envelope',1.3))
        self.assertEqual(order,['guard','conditioner','envelope'])
        self.assertAlmostEqual(sent[0]['acceleration']['x'],.78)


if __name__=='__main__':unittest.main()
