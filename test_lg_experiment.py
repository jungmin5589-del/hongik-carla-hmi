import os,sys,unittest
from unittest.mock import patch
from start_lg_experiment import validate_existing
from lab_viewer import preview_layout
import start_experiment

class LGTests(unittest.TestCase):
 def test_running_motion_or_unknown_server_is_never_restarted(self):
  for state in ({},{'kind':'other','motion':{'enabled':False}},{'kind':'hongik-native-carla','motion':{'enabled':True}}):
   with self.assertRaises(RuntimeError):validate_existing(state)
 def test_current_drive_cannot_be_interrupted(self):
  with self.assertRaises(RuntimeError):validate_existing({'kind':'hongik-native-carla','motion':{'enabled':False},'mode':'auto','scenario':{'completed':False}})
  validate_existing(None);validate_existing({'kind':'hongik-native-carla','motion':{'enabled':False},'mode':'paused'})
 def test_lg_is_chosen_when_surround_is_first_or_primary(self):
  with patch.dict(os.environ,{'HONGIK_LG_PREVIEW':'1'}):
   for rects in ([[1920,0,5760,1200],[0,0,1920,1080]],[[0,0,5760,1200],[-1920,0,1920,1080]]):
    pos,size,center=preview_layout(rects);lg=rects[1]
    self.assertGreaterEqual(pos[0],lg[0]);self.assertLessEqual(pos[0]+size[0],lg[0]+lg[2]);self.assertFalse(center)
 def test_ambiguous_monitor_selection_stops(self):
  with patch.dict(os.environ,{'HONGIK_LG_PREVIEW':'1'}):
   with self.assertRaises(RuntimeError):preview_layout([[0,0,5760,1200]])
 def test_regular_preview_unchanged(self):
  with patch.dict(os.environ,{'HONGIK_LG_PREVIEW':'0'}):
   self.assertEqual(preview_layout([]),([40,60],[1200,225],False))
 def test_same_latest_experiment_page_and_no_motion_argument(self):
  with patch.dict(os.environ,{},clear=True),patch.object(sys,'argv',['fixture']),patch('launch_lab.main') as launch,patch('lab_viewer.monitors',return_value=[[0,0,5760,1200]]),patch('start_experiment.urllib.request.urlopen',side_effect=OSError),patch('start_experiment.webbrowser.open') as browser:
   start_experiment.main(preview=True)
   self.assertIn('--preview',sys.argv);self.assertIn('--no-browser',sys.argv);self.assertNotIn('--motion',sys.argv)
   self.assertEqual(os.environ['HONGIK_LAB_BALANCED_CAMERAS'],'1');launch.assert_called_once()
   browser.assert_called_once_with('http://127.0.0.1:8774/experiment')
if __name__=='__main__':unittest.main()
