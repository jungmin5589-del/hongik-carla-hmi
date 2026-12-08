"""Request timing, explicit intent and physical-result gates for the midterm UI."""
import tempfile
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from native_carla import StudyNative, NativeNavigation, StudyContext
from midterm_study import OPTIONS,bay_run_in_clear,find_nearby_parking


class MidtermTests(unittest.TestCase):
    def test_bay_rejects_pole_on_approach_even_when_final_bay_is_clear(self):
        route=SimpleNamespace(sample=lambda s,offset:([s,offset,0.],0.))
        self.assertFalse(bay_run_in_clear(route,0.,0.,65.,10.5,[(40.,9.)]))
        self.assertTrue(bay_run_in_clear(route,0.,0.,65.,10.5,[(40.,20.)]))

    def test_shoulder_steering_previews_the_approach_instead_of_current_offset(self):
        study=self.sc.study;study.phase='applying';study.action='safe_stop'
        study.safe_bay={'s':65.,'offset':10.5};study.base_lateral=0.;study.bay_start_s=0.
        self.assertGreater(study.steering_offset(25.,0.),study.steering_offset(20.,0.))
        self.assertEqual(study.steering_offset(65.,0.),10.5)
        study.bay_waiting=True;self.assertEqual(study.steering_offset(25.,.2),.2)

    def test_blocked_shoulder_creeps_slower_and_holds_one_lane_target(self):
        study=self.sc.study;study.phase='applying';study.action='safe_stop'
        study.safe_bay={'s':100.,'offset':10.5};study.offset=.2;self.b.ego_s=20.
        with patch('midterm_study.path_to_bay_clear',return_value=False):
            self.assertEqual(study.raw_targets(15.,0.),(6.,.2))
            study.offset=.3
            self.assertEqual(study.raw_targets(15.,0.),(6.,.2))

    def test_parking_relocation_fits_corners_not_just_vehicle_center(self):
        import carla
        road=SimpleNamespace(get_waypoint=lambda q,**kwargs:SimpleNamespace(lane_type=carla.LaneType.Parking) if 1.5<q.y<4.5 else None)
        b=SimpleNamespace(scenario=SimpleNamespace(start_s=5.,base_offset=3.5),
            vehicles=[{'extent':SimpleNamespace(x=2.4,y=1.08)}],world=SimpleNamespace(get_map=lambda:road),
            route=SimpleNamespace(length=100.,sample=lambda s,offset:([s,offset,0.],0.)))
        bay=find_nearby_parking(b)
        self.assertGreater(bay['s'],b.scenario.start_s);self.assertLess(bay['offset'],3.5)
    def test_physical_signal_stops_at_alignment_but_pass_audio_request_remains_active(self):
        st=self.sc.study;st.action='pass';st.phase='queued'
        self.assertIsNone(st.turn_signal())
        st.pending_at=0.
        self.assertEqual(st.turn_signal(),'left')
        self.assertTrue(st.public()['turn_signal_requested'])
        st.phase='applying';self.assertEqual(st.public()['turn_signal'],'left')
        st.lane_started=True;st.target_offset=-3.5;st.offset=-2.
        self.assertEqual(st.turn_signal(),'left')
        st.offset=-3.4;self.assertIsNone(st.turn_signal());self.assertTrue(st.indicator_requested())
        st.phase='observing';self.assertFalse(st.indicator_requested());st.phase='applying'
        st.offset=0.;self.sc.completed=True;self.assertIsNone(st.turn_signal())
        self.assertFalse(st.public()['turn_signal_requested'])

    def test_no_signal_for_hazard_details_other_actions_or_cancelled_requests(self):
        st=self.sc.study
        for action in (None,'horn','widen','safe_stop','inspect'):
            st.action=action;st.pending_at=10.;st.phase='applying'
            self.assertIsNone(st.turn_signal());self.assertFalse(st.indicator_requested())
        st.action='merge';st.pending_at=10.
        for phase in ('idle','stopping','observing','complete'):
            st.phase=phase;self.assertIsNone(st.turn_signal())
    def test_night_lane_change_is_continuous_over_shorter_run_in(self):
        st=self.sc.study;st.lane_start_s=100.;st.lane_start_offset=0.;st.target_offset=-3.5
        rows=[st.lane_offset(100.+i*.1) for i in range(321)]
        self.assertEqual(rows[0],0.);self.assertAlmostEqual(rows[-1],-3.5)
        self.assertTrue(all(b<=a for a,b in zip(rows,rows[1:])))
        self.assertLess(max(abs(b-a) for a,b in zip(rows,rows[1:])),.025)

    def test_hidden_queue_does_not_block_but_active_fast_rear_car_still_does(self):
        from midterm_study import rear_approach_clear
        from types import SimpleNamespace as N
        actor=N(get_location=lambda:N(x=70.,y=-3.5),get_velocity=lambda:N(length=lambda:30.))
        b=N(ego=N(get_velocity=lambda:N(length=lambda:20.)),ego_s=100.,
            route=N(length=1000.,width=3.5,project=lambda xy,previous:(xy[0],0.),sample=lambda s:([s,0.,0.],0.)),
            vehicles=[{},dict(actor=actor,s=70.,extent=N(y=1.),staged_fast=True)])
        self.assertTrue(rear_approach_clear(b))
        b.vehicles[1]['staged_fast']=False
        self.assertFalse(rear_approach_clear(b))

    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.sc=StudyNative('night',Path(self.temp.name)/'events.jsonl')
        self.b=SimpleNamespace(scenario=self.sc,profile='night',presentation='midterm',condition='B',ego=None)
        self.sc.study.bind(self.b,'B');self.nav=NativeNavigation(self.b)
        self.sc.tick(self.sc.ONSET_SECONDS+1,True,35,24.)
        # UI-action tests begin after the requested post-stimulus minute.
        self.sc.tick(60.,True,35,24.)
        self.assertTrue(self.sc.onset)

    def tearDown(self):
        self.sc.events.close();self.temp.cleanup()

    def cmd(self,action,**details):
        sid=self.sc.session
        return self.nav.command(dict(session_id=sid,navigation_id=sid+'-weaving',action=action,request_id=uuid.uuid4().hex,client_event=details))

    def select(self,action):
        self.cmd('study_open',options_visible=True);self.cmd('study_choice',choice=action)

    def test_horn_replaces_operator_and_unsafe_overtake(self):
        actions={o['action'] for o in OPTIONS['night']}
        self.assertIn('study_horn',actions);self.assertIn('study_pass',actions)
        self.assertNotIn('study_support',actions);self.assertNotIn('study_overtake',actions)

    def test_congestion_offers_horn_instead_of_truck_spacing(self):
        actions={o['action'] for o in OPTIONS['congestion']}
        self.assertIn('study_horn',actions);self.assertNotIn('study_lateral',actions)
    def test_congestion_merge_does_not_end_drive_on_request(self):
        self.sc.profile='congestion';self.b.profile='congestion'
        self.b.route=SimpleNamespace(width=3.5)
        self.select('study_merge');self.cmd('study_merge')
        self.sc.tick(self.sc.study.request_delay+.1,True,30,5.5);self.sc.study.tick(.1,True)
        self.assertEqual(self.sc.study.phase,'applying')
        self.assertFalse(self.sc.completed)

    def test_congestion_horn_executes_once_and_ends_on_audio_without_observation(self):
        self.sc.profile='congestion';self.b.profile='congestion';self.b.command={'mode':'auto'}
        self.select('study_horn');self.assertEqual(self.sc.horn_count,0)
        self.cmd('study_horn')
        self.assertEqual(self.sc.horn_count,1);self.assertEqual(self.sc.study.phase,'applying')
        self.assertEqual(self.sc.public()['horn_duration_s'],2.2)
        self.assertEqual(self.sc.study.targets(30.,0.),(30.,0.))
        self.assertFalse(self.sc.completed);self.assertEqual(self.sc.study.outcome()['observe_s'],0.)
        self.assertFalse(self.sc.study.public()['repeatable'])
        self.cmd('study_horn_finished')
        self.assertTrue(self.sc.completed);self.assertEqual(self.sc.completion_reason,'horn_audio_finished')
        self.assertEqual(self.sc.study.status,'achieved');self.assertEqual(self.b.command['mode'],'paused')
        self.assertEqual(self.sc.study.targets(30.,0.)[0],0.)
        self.cmd('study_horn_finished');self.assertEqual(self.sc.horn_count,1)

    def test_s2_long_horn_does_not_timeout_before_three_seconds(self):
        self.sc.profile='night';self.b.profile='night'
        self.select('study_horn')
        with patch('midterm_study.time.monotonic',return_value=100.):self.cmd('study_horn')
        self.assertEqual(self.sc.public()['horn_duration_s'],3.)
        self.assertEqual(self.sc.study.horn_duration,3.)
        with patch('midterm_study.time.monotonic',return_value=103.1):self.sc.study.tick(.1,True)
        self.assertFalse(self.sc.completed)
        self.cmd('study_horn_finished')
        self.assertTrue(self.sc.completed)
        self.assertEqual(self.sc.completion_reason,'horn_audio_finished')

    def test_horn_without_browser_ack_ends_promptly_without_claiming_audio_success(self):
        self.sc.profile='congestion';self.b.profile='congestion'
        self.select('study_horn')
        with patch('midterm_study.time.monotonic',return_value=100.):self.cmd('study_horn')
        with patch('midterm_study.time.monotonic',return_value=102.):self.sc.study.tick(.1,True)
        self.assertFalse(self.sc.completed)
        with patch('midterm_study.time.monotonic',return_value=103.):self.sc.study.tick(.1,True)
        self.assertTrue(self.sc.completed);self.assertEqual(self.sc.completion_reason,'horn_audio_timeout')
        self.assertEqual(self.sc.study.status,'unfulfilled')

    def test_request_queued_across_deadline_is_not_finished_by_a_stopped_sample(self):
        self.sc.elapsed=299.;self.sc.study.action='pass';self.sc.study.phase='queued'
        self.sc.tick(2.,True,0.,20.)
        self.assertFalse(self.sc.completed)
        self.sc.study.phase='idle';self.sc.tick(.1,True,0.,20.)
        self.assertTrue(self.sc.completed);self.assertEqual(self.sc.completion_reason,'duration_end')

    def test_blocked_pass_preserves_moving_following_target_after_deadline(self):
        self.sc.elapsed=310.;st=self.sc.study;st.phase='applying';st.action='pass'
        st.target_offset=-3.5;self.b.route=SimpleNamespace(width=3.5);self.b.ego_s=100.
        with patch('fallen_cargo.left_lane_clear',return_value=False),patch('midterm_study.rear_approach_clear',return_value=False):
            self.assertEqual(st.raw_targets(28.,0.),(28.,0.))
        self.assertFalse(st.lane_started)
        self.assertIn('앞차를 따라',st.feedback)

    def test_lane_request_interpolates_instead_of_jumping(self):
        study=self.sc.study;study.phase='applying';study.action='pass';study.target_offset=-3.5
        self.b.route=SimpleNamespace(width=3.5);self.b.ego_s=100.
        with patch('fallen_cargo.left_lane_clear',return_value=True),patch('midterm_study.rear_approach_clear',return_value=True):
            for _ in range(40):first=study.targets(30.,0.)
            self.assertEqual(first[1],0.)
            self.sc.elapsed+=2.5;self.b.ego_s=116.
            middle=study.targets(30.,0.)
            self.assertAlmostEqual(middle[1],-1.75)
            self.sc.elapsed+=2.5;self.b.ego_s=132.
            self.assertEqual(study.targets(30.,0.)[1],-3.5)
            self.sc.elapsed+=20.
            self.assertEqual(study.lane_offset(116.),-1.75)
            self.assertEqual(study.steering_offset(116.,0.),-1.75)

    def test_acknowledgement_delay_uses_current_interface_language(self):
        with patch('research_voice.intent_delay',return_value=6.) as delay:
            self.sc.study.voice_language='zh';self.sc.study.schedule('widen',self.sc.session,direct=True)
            delay.assert_called_once_with('widen','zh')
        self.assertEqual(self.sc.study.request_delay,6.)

    def test_passenger_option_starts_without_voice_wait(self):
        # The screen already counted down 3 s before sending the option.
        self.select('study_widen')
        with patch('research_voice.intent_delay',side_effect=AssertionError('Options do not wait for the voice')):
            self.cmd('study_widen',language='zh')
        self.assertEqual(self.sc.study.request_delay,0.)
        self.sc.study.tick(.1,True);self.assertEqual(self.sc.study.phase,'applying')

    def test_opening_ai_does_not_end_or_pause_congestion(self):
        self.sc.profile='congestion';self.b.profile='congestion';self.b.command={'mode':'auto'}
        self.cmd('study_open',options_visible=True)
        self.assertFalse(self.sc.completed);self.assertEqual(self.sc.study.phase,'idle')
        self.assertEqual(self.b.command['mode'],'auto')

    def test_selection_does_not_act_and_countdown_cancel(self):
        self.select('study_widen');self.cmd('study_widen');self.sc.study.tick(.1,False)
        self.assertEqual(self.sc.study.phase,'queued')
        self.cmd('study_cancel_pending');self.sc.tick(4,True,30,6.5);self.sc.study.tick(.1,True)
        self.assertEqual(self.sc.study.phase,'idle');self.assertEqual(self.sc.desired_gap,24.)

    def test_countdown_uses_drive_time_and_executes_once(self):
        self.select('study_widen');self.cmd('study_widen')
        for _ in range(50):self.sc.tick(.1,False,0,6.5);self.sc.study.tick(.1,False)
        self.assertEqual(self.sc.study.phase,'queued')
        self.sc.tick(self.sc.study.request_delay+.01,True,30,6.5);self.sc.study.tick(.1,True)
        self.assertEqual(self.sc.study.phase,'applying');goal=self.sc.study.gap_goal
        for _ in range(10):self.sc.study.tick(.1,True)
        self.assertEqual(self.sc.study.gap_goal,goal)

    def test_condition_a_has_only_fixed_requests(self):
        self.b.condition='A';self.sc.study.condition='A'
        self.assertEqual(self.nav.options(),[])
        with self.assertRaises(ValueError):self.select('study_horn')
        self.cmd('study_fixed_help');self.assertIsNone(self.sc.study.action);self.assertEqual(self.sc.study.phase,'idle')

    def test_fixed_stop_supersedes_active_maneuver(self):
        study=self.sc.study;study.action='pass';study.phase='applying';study.offset=.35
        self.cmd('study_fixed_stop')
        self.assertEqual(study.phase,'stopping')
        self.assertEqual(study.raw_targets(22.,1.),(0.,.35))

    def test_requested_slowdown_is_gradual_but_collision_stop_is_not_delayed(self):
        study=self.sc.study;study.phase='applying';study.action='slow';study.last_dt=.1
        self.b.state={'speed_kph':30.}
        self.assertAlmostEqual(study.targets(30.,0.)[0],29.568)
        study.status='collision'
        self.assertEqual(study.targets(30.,0.)[0],0.)

    def test_execution_uses_prepared_voice_metadata_without_disk_io(self):
        self.sc.study.ack_delays={('zh','widen'):6.};self.sc.study.voice_language='zh'
        with patch('research_voice.intent_delay',side_effect=AssertionError('No disk reads while moving')):
            self.sc.study.schedule('widen',self.sc.session,direct=True)
        self.assertEqual(self.sc.study.request_delay,6.)

    def test_widen_requires_measured_gap(self):
        self.select('study_widen');self.cmd('study_widen');self.sc.tick(self.sc.study.request_delay+.1,True,30,6.5);self.sc.study.tick(.1,True)
        self.assertEqual(self.sc.study.gap_goal,28);self.assertLess(self.sc.desired_gap,28)
        self.assertFalse(self.sc.study._ready(20,10)[0]);self.sc.gap=28
        self.assertTrue(self.sc.study._ready(20,10)[0])

    def test_missing_parking_is_partial_never_claims_safe_exit(self):
        self.sc.study.action='end_ride';self.sc.study.safe_bay=None
        self.assertEqual(self.sc.study._ready(0,6),(True,'partial'))
        self.sc.study.status='partial'
        self.assertIn('확인하지 못했어요',self.sc.study.describe())

    def test_highway_stops_wait_at_a_crawl_without_stopping_in_lane(self):
        for profile in ('night','fog','rattle'):
            with self.subTest(profile=profile):
                self.sc.profile=profile;self.b.profile=profile
                study=self.sc.study;study.phase='applying';study.action='safe_stop'
                study.safe_bay={'s':180.,'offset':10.5};study.offset=0.;self.b.ego_s=100.
                with patch('midterm_study.path_to_bay_clear',return_value=False):
                    target,offset=study.targets(30.,0.);self.assertGreater(target,0.);self.assertLess(target,10.);self.assertEqual(offset,0.)

    def test_blocked_congestion_stop_keeps_rolling_before_shoulder_entry(self):
        self.sc.profile='congestion';self.b.profile='congestion'
        self.b.ego_s=100.;self.b.vehicles=[dict(role='truck',s=102.)]
        study=self.sc.study;study.action='end_ride'
        with patch('midterm_study.find_bay',return_value=dict(s=180.,offset=10.5)):
            study._execute()
        with patch('midterm_study.path_to_bay_clear',return_value=False):
            target,offset=study.targets(30.,0.);self.assertGreater(target,0.);self.assertLess(target,10.);self.assertEqual(offset,0.)
        self.assertTrue(study.bay_waiting)
        self.b.ego_s=150.
        with patch('midterm_study.path_to_bay_clear',return_value=True),patch('midterm_study.find_bay',return_value=dict(s=225.,offset=10.5)):
            speed,offset=study.targets(30.,0.)
        self.assertGreater(speed,0.);self.assertEqual(offset,0.)
        self.assertEqual(study.safe_bay['s'],225.)
        self.assertEqual(study.bay_start_s,150.)

    def test_inspection_requires_actual_view_exposure(self):
        self.sc.study.action='inspect'
        self.assertFalse(self.sc.study._ready(0,5)[0])
        self.cmd('study_view_opened');self.assertTrue(self.sc.study._ready(0,5)[0])

    def test_stop_request_never_crawls_past_the_stop_point(self):
        study=self.sc.study;study.phase='applying';study.action='safe_stop'
        study.safe_bay={'s':100.,'offset':10.2};study.base_lateral=0.;study.offset=10.2
        self.b.ego_s=108.
        with patch('midterm_study.path_to_bay_clear',return_value=True):
            speed,offset=study.targets(12.,10.2)
        self.assertEqual(speed,0.);self.assertEqual(offset,10.2)

    def test_cancel_after_execution_stops_instead_of_reversing_action(self):
        self.sc.study.phase='observing';self.sc.study.action='horn'
        self.sc.study.cancel()
        self.assertEqual(self.sc.study.phase,'stopping');self.assertEqual(self.sc.study.status,'cancelled')
        self.assertEqual(self.sc.study.targets(30.,0.)[0],0.)

    def paused_actor(self,speed):
        self.b.ego=SimpleNamespace(get_location=lambda:SimpleNamespace(x=0.,y=0.),get_velocity=lambda:SimpleNamespace(length=lambda:speed/3.6))
        self.b.route=SimpleNamespace(sample=lambda s:([0.,0.,0.],0.));self.b.ego_s=0.

    def test_cancelled_stop_finishes_when_paused_and_physically_stationary(self):
        self.paused_actor(0.);self.sc.study.phase='observing';self.sc.study.action='horn';self.sc.study.cancel()
        elapsed=self.sc.elapsed
        for _ in range(12):self.sc.study.tick(.1,False)
        self.assertEqual(self.sc.study.phase,'complete');self.assertTrue(self.sc.completed)
        self.assertEqual(self.sc.study.status,'cancelled');self.assertEqual(self.sc.elapsed,elapsed)

    def test_paused_moving_actor_cannot_claim_stop_complete(self):
        self.paused_actor(5.);self.sc.study.phase='stopping'
        for _ in range(20):self.sc.study.tick(.1,False)
        self.assertFalse(self.sc.completed);self.assertEqual(self.sc.study.stopped,0.)

    def test_paused_stop_without_actor_cannot_finish(self):
        self.sc.study.phase='stopping'
        for _ in range(20):self.sc.study.tick(.1,False)
        self.assertFalse(self.sc.completed)


if __name__=='__main__':unittest.main()
