import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from lab_final_release import apply,permitted

class FinalReleaseTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);root=Path(self.temp.name)
  self.target=root/'installed';self.package=root/'release'
  for base in (self.target/'live',self.target/'python',self.package/'files/live'):base.mkdir(parents=True)
  (self.target/'python/python.exe').write_bytes(b'fixture')
  (self.target/'live/native_carla.py').write_bytes(b'old\r\n')
  (self.target/'live/lab.local.json').write_text('calibrated')
  (self.target/'data-server-py').mkdir();(self.target/'data-server-py/field.py').write_text('field edits')
  (self.package/'files/live/native_carla.py').write_bytes(b'new')
  self.manifest=dict(schema='hongik-lab-final-v1',revision='fixture',source_commit='fixture',files=[dict(path='live/native_carla.py',sha256=hashlib.sha256(b'new').hexdigest(),accepted_previous=[hashlib.sha256(b'old\n').hexdigest()])])
  self.save()
 def save(self):(self.package/'manifest.json').write_text(json.dumps(self.manifest))
 def test_read_only_check_and_known_source_install_preserve_calibration(self):
  self.assertEqual(apply(self.package,self.target,True)['conflicts'],[])
  self.assertEqual((self.target/'live/native_carla.py').read_bytes(),b'old\r\n')
  with patch('lab_final_release.socket.socket') as socket:
   socket.return_value.__enter__.return_value.connect_ex.return_value=1
   r=apply(self.package,self.target)
  self.assertTrue(r['applied']);self.assertEqual((Path(r['backup'])/'live/native_carla.py').read_bytes(),b'old\r\n')
  self.assertEqual((self.target/'live/lab.local.json').read_text(),'calibrated')
  self.assertEqual((self.target/'data-server-py/field.py').read_text(),'field edits')
 def test_unknown_field_controller_blocks_every_write(self):
  (self.target/'live/native_carla.py').write_text('custom field controller')
  result=apply(self.package,self.target)
  self.assertEqual(result['conflicts'],['live/native_carla.py']);self.assertFalse(result['applied'])
  self.assertFalse((self.target/'update-backups').exists())
 def test_tampered_payload_fails_before_writes(self):
  (self.package/'files/live/native_carla.py').write_text('tampered')
  with self.assertRaisesRegex(ValueError,'checksum'):apply(self.package,self.target)
  self.assertEqual((self.target/'live/native_carla.py').read_bytes(),b'old\r\n')
 def test_private_motion_escape_and_duplicate_paths_are_denied(self):
  for name in ('live/','live/lab.local.json','live/settings/lab-shared.json','data-server-py/collector/collector.py','live/data-server-py/collector/collector.py','live/motion_link.py','live/research.sqlite3','live/../native_carla.py','../outside.py','cache/music/song.mp3'):
   self.assertFalse(permitted(name),name)
  self.manifest['files']*=2;self.save()
  with self.assertRaisesRegex(ValueError,'duplicate'):apply(self.package,self.target,True)
 def test_running_app_blocks_install(self):
  with patch('lab_final_release.socket.socket') as socket:
   socket.return_value.__enter__.return_value.connect_ex.return_value=0
   with self.assertRaisesRegex(RuntimeError,'Close the driving app'):apply(self.package,self.target)
  self.assertFalse((self.target/'update-backups').exists())

if __name__=='__main__':unittest.main()
