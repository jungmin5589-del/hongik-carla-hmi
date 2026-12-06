import unittest
from types import SimpleNamespace as NS
from traffic_entry import entry_slot_clear


def vehicle(ident,s,role='ambient',offset=7.,half_length=2.4):
    return dict(actor=NS(id=ident),s=s,offset=offset,role=role,formation_lane=2,
                extent=NS(x=half_length,y=1.))


class EntryTests(unittest.TestCase):
    route=NS(closed=True,length=3050.)
    def test_lapped_ambient_car_blocks_truck_reentry(self):
        truck=vehicle(1,2209.,'truck',half_length=5.5)
        ambient=vehicle(2,5110.)  # Physically s=2060, not 3050 m away.
        current={1:(13.,7.),2:(13.,7.)}
        self.assertFalse(entry_slot_clear(self.route,truck,2066.,7.,13.,[truck,ambient],current))
        ambient['s']=5135.
        self.assertTrue(entry_slot_clear(self.route,truck,2066.,7.,13.,[truck,ambient],current))

    def test_fast_rear_approach_requires_more_than_an_empty_car_footprint(self):
        car=vehicle(1,400.,'fast',offset=-3.5);rear=vehicle(2,70.,offset=-3.5)
        self.assertFalse(entry_slot_clear(self.route,car,100.,-3.5,10.,[car,rear],{2:(25.,-3.5)}))
        self.assertTrue(entry_slot_clear(self.route,car,100.,-3.5,24.,[car,rear],{2:(25.,-3.5)}))

    def test_adjacent_lane_is_not_blocked_and_settling_reentries_are_reserved(self):
        truck=vehicle(1,400.,'truck',half_length=5.5);other=vehicle(2,100.,offset=3.5)
        self.assertTrue(entry_slot_clear(self.route,truck,100.,7.,13.,[truck,other],{2:(13.,3.5)}))
        other['recycle_until_frame']=500
        self.assertFalse(entry_slot_clear(self.route,truck,100.,7.,13.,[truck,other],{2:(13.,7.)}))
        other['staged_fast']=True
        self.assertTrue(entry_slot_clear(self.route,truck,100.,7.,13.,[truck,other],{}))

    def test_dense_same_speed_trucks_keep_full_footprint_clearance(self):
        truck=vehicle(1,400.,'truck',half_length=5.5);other=vehicle(2,114.,'truck',half_length=5.5)
        self.assertTrue(entry_slot_clear(self.route,truck,100.,7.,13.,[truck,other],{2:(13.,7.)}))
        other['s']=111.
        self.assertFalse(entry_slot_clear(self.route,truck,100.,7.,13.,[truck,other],{2:(13.,7.)}))


if __name__=='__main__':unittest.main()
