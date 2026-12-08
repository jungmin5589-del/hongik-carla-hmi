"""Offline stimulus/guard checks; the scalar replay is not CARLA or MH validation."""
import math
import tempfile
import unittest
from pathlib import Path
from native_carla import NativeScenario
from traffic_intro import lead_targets, following_gap, blend, NOVICE_ONSET_GAP
from vehicle_following import following_speed, imminent_contact, close_trial_following


def replay(lead, gap_target, initial_gap=65., initial_speed=25., dt=.02):
    speed=leader=initial_speed;gap=initial_gap;rows=[]
    for i in range(round(40/dt)+1):
        t=80+i*dt
        next_leader=leader+max(-4*dt,min(1.6*dt,lead(t)/3.6-leader))
        target=following_speed(speed,leader,gap,gap_target(t),25.,
            **close_trial_following('congestion'),closing_gain=1.,closing_deadband=.5)
        emergency=imminent_contact(speed,leader,gap,minimum_gap=.4,horizon=.4)
        # Explicit model assumptions, NOT measured actuator acceleration limits.
        next_speed=speed+max(-4*dt,min(1.6*dt,(0 if emergency else target)-speed))
        gap+=((leader+next_leader)-(speed+next_speed))*.5*dt
        rows.append((t,next_speed*3.6,gap,emergency))
        speed=next_speed;leader=next_leader
    return rows


class QueueApproachTests(unittest.TestCase):
    def test_straight_replay_has_later_shorter_slowdown_than_previous_schedule(self):
        def previous_lead(t):
            x=max(0.,t-90);cycle=x%43
            dip=blend(0,1,cycle,14,18)-blend(0,1,cycle,20,25)
            low=30+4*math.sin(x*.28)-15*dip
            return 90+blend(0,1,t,90,105)*(low-90)
        old=replay(previous_lead,lambda t:blend(65,5,t,90,105))
        new=replay(lambda t:lead_targets('congestion',t)[0],lambda t:following_gap('congestion',t))
        crossing=lambda rows,v:next(r[0] for r in rows if r[1]<v)
        self.assertGreater(crossing(new,85),crossing(old,85))
        self.assertLess(crossing(new,40)-crossing(new,85),crossing(old,40)-crossing(old,85))
        self.assertGreaterEqual(min(r[2] for r in new),9.5)
        self.assertFalse(any(r[3] for r in new))

    def test_varied_step_speed_and_gap_do_not_overlap_in_scalar_replay(self):
        for dt in (.02,.05,.1):
            for gap in (50.,65.,80.):
                for speed in (70/3.6,25.):
                    rows=replay(lambda t:lead_targets('congestion',t)[0],
                        lambda t:following_gap('congestion',t),gap,speed,dt)
                    self.assertGreater(min(r[2] for r in rows),9.,(dt,gap,speed))

    def test_slow_leader_at_ten_metres_still_overrides_ninety(self):
        command=following_speed(25.,30/3.6,10.,10.,25.,
            **close_trial_following('congestion'),closing_gain=1.,closing_deadband=.5)
        self.assertLess(command,30/3.6)
        self.assertTrue(imminent_contact(25.,0.,9.9,minimum_gap=.4,horizon=.4))

    def test_ten_metre_following_can_trigger_alert_without_requiring_old_five(self):
        with tempfile.TemporaryDirectory() as folder:
            sc=NativeScenario('congestion',Path(folder)/'events.jsonl')
            try:
                sc.traffic_readiness={'ready':True}
                sc.tick(90.,True,30.,20.)
                self.assertFalse(sc.onset)
                sc.tick(1.,True,30.,10.);self.assertFalse(sc.onset)
                sc.tick(.6,True,30.,10.);self.assertTrue(sc.onset)
                self.assertEqual(sc.public()['alert_readiness']['gap_threshold_m'],NOVICE_ONSET_GAP)
            finally:sc.events.close()

    def test_s2_and_practice_unchanged(self):
        from drowsy_driver import drowsy_targets
        for t in (0.,89.,90.,95.,100.,105.,180.):
            self.assertEqual(lead_targets('night',t),drowsy_targets(t,False))
            self.assertEqual(lead_targets('congestion',t,True),(30.,0.))
            self.assertEqual(following_gap('night',t),blend(24.,8.,t,30.,45.))

if __name__=='__main__':unittest.main()
