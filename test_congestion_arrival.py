import unittest
from types import SimpleNamespace
from congestion_arrival import arrival_plan,traffic_readiness
from native_alignment import start_alignment


def fleet():
    rows=[]
    for lane in (-1,1,2):
        for i in range(24 if lane==-1 else 10):
            rows.append(dict(role='fast' if lane==-1 else 'truck',formation_lane=lane,flow_index=i,
                             offset=lane*3.5,s=100.+i*20,staged_intro=True))
    return rows


class ArrivalTests(unittest.TestCase):
    def test_fixed_fleet_enters_behind_without_repositioning_ambient_cars(self):
        rows=fleet();ambient=dict(role='ambient',s=450.,offset=-3.5);rows.append(ambient)
        placements=arrival_plan(rows,100.,60.)
        self.assertEqual(len(placements),44)
        self.assertNotIn(ambient,[p['item'] for p in placements])
        self.assertTrue(all(p['s']<90. for p in placements))
        for lane in (-1,1,2):
            locations=sorted(p['s'] for p in placements if p['item']['formation_lane']==lane)
            self.assertGreaterEqual(min(b-a for a,b in zip(locations,locations[1:])),14.)
        self.assertFalse(traffic_readiness(rows,100.,59.9)['ready'])
        self.assertFalse(traffic_readiness(rows,100.,70.)['ready'])

    def test_alert_waits_for_both_truck_columns_and_fast_flow(self):
        rows=fleet()
        for p in arrival_plan(rows,100.,50.):p['item'].update(staged_intro=False,s=p['s']+35.)
        self.assertFalse(traffic_readiness(rows,100.,59.9)['ready'])
        self.assertTrue(traffic_readiness(rows,100.,108.)['ready'])
        for row in rows:
            if row['formation_lane']==2:row['s']-=300.
        self.assertFalse(traffic_readiness(rows,100.,108.)['ready'])
        for row in rows:
            row['s']=110.;row['recycle_until_frame']=25
        self.assertFalse(traffic_readiness(rows,100.,108.,frame=24)['ready'])

    def test_hidden_pool_is_not_part_of_departure_alignment(self):
        tr=SimpleNamespace(location=SimpleNamespace(x=0.,y=0.),rotation=SimpleNamespace(yaw=0.))
        actor=SimpleNamespace(id=1,get_transform=lambda:tr,get_velocity=lambda:SimpleNamespace(length=lambda:0.))
        ego=dict(actor=actor,role='ego',s=0.,offset=0.)
        hidden=dict(staged_intro=True)
        route=SimpleNamespace(sample=lambda s,offset:([s,offset,0.],0.))
        self.assertTrue(start_alignment(route,[ego,hidden])['ready'])

    def test_distant_cars_ahead_do_not_count_as_a_blocked_left_lane(self):
        rows=fleet()
        for p in arrival_plan(rows,100.,50.):p['item'].update(staged_intro=False,s=p['s']+35.)
        fast=[r for r in rows if r['role']=='fast']
        for r in fast:r['s']=165.
        state=traffic_readiness(rows,100.,110.)
        self.assertGreaterEqual(state['left_fast_count'],2)
        self.assertFalse(state['ready'])
        fast[0]['s']=110.;fast[1]['s']=85.
        self.assertTrue(traffic_readiness(rows,100.,110.)['ready'])


if __name__=='__main__':unittest.main()
