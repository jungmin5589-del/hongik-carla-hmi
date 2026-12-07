import json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import urllib.error
from restore_s2_calm import FILES,digest,restore_snapshot,ensure_app_closed

class RestoreTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.backup=self.root/'backup';self.live=self.root/'live'
        (self.backup/'runtime').mkdir(parents=True);self.live.mkdir()
        self.manifest={}
        for name in FILES:
            (self.backup/'runtime'/name).write_bytes(b'calm');(self.live/name).write_bytes(b'road-feel')
            self.manifest[name]=dict(backup_sha256=digest(self.backup/'runtime'/name),
                                    allowed_live_sha256=[digest(self.live/name),digest(self.backup/'runtime'/name)])
        (self.backup/'restore_manifest.json').write_text(json.dumps(self.manifest))

    def test_check_is_read_only_then_restore_is_repeatable(self):
        restore_snapshot(self.backup,self.live)
        self.assertTrue(all((self.live/n).read_bytes()==b'road-feel' for n in FILES))
        restore_snapshot(self.backup,self.live,True);restore_snapshot(self.backup,self.live,True)
        self.assertTrue(all((self.live/n).read_bytes()==b'calm' for n in FILES))

    def test_future_update_prevents_all_writes(self):
        (self.live/FILES[-1]).write_bytes(b'future')
        with self.assertRaisesRegex(ValueError,'Newer/different'):restore_snapshot(self.backup,self.live,True)
        self.assertEqual((self.live/FILES[0]).read_bytes(),b'road-feel')

    def test_corrupt_backup_prevents_all_writes(self):
        (self.backup/'runtime'/FILES[-1]).write_bytes(b'corrupt')
        with self.assertRaisesRegex(ValueError,'Backup changed'):restore_snapshot(self.backup,self.live,True)
        self.assertEqual((self.live/FILES[0]).read_bytes(),b'road-feel')

    def test_running_app_blocks_restore(self):
        with patch('urllib.request.urlopen'):
            with self.assertRaisesRegex(RuntimeError,'아직 켜져'):ensure_app_closed()

    def test_windows_refusal_has_time_to_arrive_without_accepting_timeout(self):
        with patch('urllib.request.urlopen',side_effect=urllib.error.URLError(ConnectionRefusedError())) as probe:
            ensure_app_closed()
            self.assertEqual(probe.call_args.kwargs['timeout'],8)
        with patch('urllib.request.urlopen',side_effect=urllib.error.URLError(TimeoutError())):
            with self.assertRaises(RuntimeError):ensure_app_closed()

    def test_refused_connection_means_closed_but_timeout_blocks(self):
        with patch('urllib.request.urlopen',side_effect=urllib.error.URLError(ConnectionRefusedError())):ensure_app_closed()
        with patch('urllib.request.urlopen',side_effect=urllib.error.URLError(TimeoutError())):
            with self.assertRaises(RuntimeError):ensure_app_closed()

if __name__=='__main__':unittest.main()
