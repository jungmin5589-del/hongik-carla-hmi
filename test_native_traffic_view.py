import unittest
from types import SimpleNamespace as NS
from native_traffic_view import visible_vehicle_snapshot,navigation_actor_id


class SnapshotTests(unittest.TestCase):
    def test_navigation_remains_connected_before_and_after_delayed_lead(self):
        import json,tempfile,threading
        from pathlib import Path
        from unittest.mock import patch
        import numpy as np
        from native_carla import NativeNavigation,NativeScenario
        from midterm_study import StudyRequests
        tr=NS(location=NS(x=600.,y=0.,z=0.),rotation=NS(yaw=0.))
        body=NS(get_transform=lambda:tr,get_velocity=lambda:NS(length=lambda:0.))
        snapshot=NS(frame=105,find=lambda ident:body)
        route=NS(width=3.5,length=3000.,lane_offsets=(-3.5,0.,3.5,7.),
                 points=np.array([[0.,0.],[3000.,0.]]),arc=np.array([0.,3000.]),
                 sample=lambda s,off:(np.array([s,off,0.]),0.),project=lambda xy,old:(xy[0],0.))
        with tempfile.TemporaryDirectory() as temp:
            sc=NativeScenario('congestion',Path(temp)/'events.jsonl')
            try:
                bridge=NS(ego=NS(id=1,get_location=lambda:tr.location),scenario=sc,
                          profile='congestion',ego_s=600.,route=route,lock=threading.RLock(),
                          state=dict(phase='live',speed_kph=0.),command=dict(mode='paused'),
                          world=NS(get_snapshot=lambda:snapshot),vehicles=[dict(actor=NS(id=1))],
                          road_map=NS(get_waypoint=lambda *a,**kw:None))
                nav=NativeNavigation(bridge);nav.options=lambda:[];bridge.navigation=nav
                with patch('native_carla.narration',return_value=dict(text='test')):
                    for mode,has_lead,gap in [('paused',False,None),('auto',False,None),('auto',True,10.5)]:
                        with self.subTest(mode=mode,lead_present=has_lead):
                            sc.study=None
                            bridge.command['mode']=mode;sc.lead_present=has_lead;sc.gap=gap or 1000.
                            nav.state_cache=None
                            data=json.loads(json.dumps(nav.state()))
                            self.assertTrue(data['connected'])
                            self.assertEqual(data['schema'],2)
                            self.assertEqual(data['nurec']['scenario']['gap_m'],gap)
                            detail=data['session']['navigation']['research_event']['live_detail']
                            self.assertIn('현재 속도',detail)
                            if has_lead:self.assertIn('앞차 간격 약 10.5 m',detail)
                            else:self.assertNotIn('앞차 간격',detail)
                            self.assertEqual(data['session']['stage'],'ready' if mode=='paused' else 'running')
                            sc.study=StudyRequests(sc);sc.study.bind(bridge,'B');nav.state_cache=None
                            study_data=json.loads(json.dumps(nav.state()))
                            self.assertTrue(study_data['connected'])
                            study_detail=study_data['session']['navigation']['research_event']['live_detail']
                            self.assertEqual('앞차 간격' in study_detail,has_lead)
                            self.assertNotIn('1000',study_detail)
            finally:sc.events.close()

    def test_a_missed_hidden_frame_still_cannot_tween_recycled_traffic(self):
        item=dict(actor=NS(id=7))
        first=navigation_actor_id(item)
        item['recycle_count']=1
        second=navigation_actor_id(item)
        self.assertNotEqual(first,second)
        self.assertEqual(second,navigation_actor_id(item))
        item['recycle_count']=2
        self.assertNotEqual(second,navigation_actor_id(item))

    def test_navigation_uses_two_lanes_and_one_snapshot_for_map_and_actors(self):
        import tempfile
        from pathlib import Path
        from unittest.mock import patch
        import numpy as np
        from native_carla import NativeNavigation,NativeScenario
        tr=NS(location=NS(x=110.,y=0.,z=0.),rotation=NS(yaw=0.))
        body=NS(get_transform=lambda:tr,get_velocity=lambda:NS(length=lambda:10.))
        snapshot=NS(frame=104,find=lambda ident:body)
        route=NS(width=3.5,length=1000.,lane_offsets=(-3.5,0.),points=np.array([[0.,0.],[1000.,0.]]),
                 arc=np.array([0.,1000.]),sample=lambda s,off:(np.array([s,off,0.]),0.),project=lambda xy,old:(xy[0],0.))
        with tempfile.TemporaryDirectory() as temp:
            sc=NativeScenario('night',Path(temp)/'events.jsonl')
            try:
                bridge=NS(ego=NS(id=1),scenario=sc,profile='night',ego_s=100.,route=route,
                          state=dict(phase='live',frame=10,speed_kph=35.),command=dict(mode='auto'),
                          world=NS(get_snapshot=lambda:snapshot),vehicles=[dict(actor=NS(id=1)),
                           dict(actor=NS(id=2),role='fast',extent=NS(x=2.,y=1.,z=.7),recycle_until_frame=104)])
                nav=NativeNavigation.__new__(NativeNavigation);nav.bridge=bridge;nav.options=lambda:[]
                with patch('native_carla.narration',return_value=dict(text='test')):
                    data=nav.raw_state()
                self.assertEqual(data['map'],'CARLA Town05')
                self.assertEqual(data['ego']['lane_count'],2)
                self.assertEqual(data['frame'],104)
                self.assertEqual(len(data['road']['lanes']),2)
                self.assertEqual(data['road']['lanes'][1]['points'][0]['forward_m'],-25.)
                self.assertEqual(data['actors'],[])
            finally:sc.events.close()

    def test_reentry_ignores_stale_and_underground_snapshots(self):
        actor=NS(id=7)
        item=dict(actor=actor,recycle_until_frame=103)
        body=NS(get_transform=lambda:NS(location=NS(z=0.)))
        snapshot=NS(frame=103,find=lambda ident:body if ident==7 else None)
        self.assertIsNone(visible_vehicle_snapshot(item,snapshot,0.))
        snapshot.frame=104
        self.assertIs(visible_vehicle_snapshot(item,snapshot,0.),body)
        body.get_transform=lambda:NS(location=NS(z=-1000.))
        self.assertIsNone(visible_vehicle_snapshot(item,snapshot,0.))
        for flag in ('staged_intro','staged_fast'):
            item[flag]=True
            self.assertIsNone(visible_vehicle_snapshot(item,snapshot,-1000.))
            item[flag]=False
        snapshot.find=lambda ident:None
        self.assertIsNone(visible_vehicle_snapshot(item,snapshot,0.))


if __name__=='__main__':unittest.main()
