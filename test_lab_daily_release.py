import hashlib,unittest
from unittest.mock import patch
from test_lab_final_release import FinalReleaseTests
from lab_final_release import apply,permitted,DAILY_MOTION

class DailyReleaseTests(FinalReleaseTests):
 def setUp(self):
  super().setUp();self.manifest['schema']='hongik-lab-daily-v1';self.save()
 def test_reviewed_outer_collector_uses_same_conflict_guard(self):
  name='data-server-py/collector/carla_collector.py'
  source=self.package/'files'/name;target=self.target/name
  source.parent.mkdir(parents=True);target.parent.mkdir(parents=True)
  source.write_bytes(b'new collector');target.write_bytes(b'unknown lab collector')
  self.manifest['files'].append(dict(path=name,sha256=hashlib.sha256(source.read_bytes()).hexdigest(),accepted_previous=[hashlib.sha256(b'known collector').hexdigest()]))
  self.save();result=apply(self.package,self.target)
  self.assertEqual(result['conflicts'],[name]);self.assertFalse(result['applied'])
  self.assertEqual((self.target/'live/native_carla.py').read_bytes(),b'old\r\n')
  target.write_bytes(b'known collector')
  with patch('lab_final_release.socket.socket') as sock:
   sock.return_value.__enter__.return_value.connect_ex.return_value=1
   result=apply(self.package,self.target)
  self.assertTrue(result['applied']);self.assertEqual(target.read_bytes(),b'new collector')
  self.assertEqual((self.target/'live/lab.local.json').read_text(),'calibrated')
 def test_daily_allowlist_does_not_open_other_motion_or_settings(self):
  for name in DAILY_MOTION:self.assertTrue(permitted(name,include_motion=True))
  for name in ('data-server-py/sender/udp_sender.py','data-server-py/sixdof_rs.pyd','live/settings/lab-shared.json','live/lab.local.json','../outside.py'):
   self.assertFalse(permitted(name,include_motion=True),name)

if __name__=='__main__':unittest.main()
