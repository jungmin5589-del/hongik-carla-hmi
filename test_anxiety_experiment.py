import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch
import wave

from rig_indicator import RigIndicator, click_wav, pass_requested
from lab_settings import settings
from launch_lab import restart_required, REVISION


class AnxietyExperimentTests(unittest.TestCase):
    def test_pass_requires_confirmed_request_in_running_drive(self):
        study = SimpleNamespace(action="pass", indicator_requested=lambda: True)
        sc = SimpleNamespace(completed=False)
        self.assertTrue(pass_requested("auto", sc, study))
        self.assertFalse(pass_requested("paused", sc, study))
        study.action = "merge"
        self.assertTrue(pass_requested("auto", sc, study))
        study.protocol = SimpleNamespace(setting={"voice_output":"tablet"})
        self.assertFalse(pass_requested("auto", sc, study))
        study.protocol.setting["voice_output"] = "pc"
        self.assertTrue(pass_requested("auto", sc, study))
        study.action = "pass"
        sc.completed = True
        self.assertFalse(pass_requested("auto", sc, study))
        sc.completed = False
        study.indicator_requested = lambda: False
        self.assertFalse(pass_requested("auto", sc, study))

    def test_click_format_and_cadence(self):
        with wave.open(click_wav(1650)) as cue:
            self.assertEqual((cue.getframerate(), cue.getnchannels(), cue.getnframes()), (44100, 1, 1764))
        mixer = Mock()
        mixer.Sound.side_effect = ["tick", "tock"]
        speaker = RigIndicator(SimpleNamespace(mixer=mixer, error=RuntimeError))
        with patch("rig_indicator.time.monotonic", side_effect=[1.,1.1,1.41,2.1,3.]):
            for deadline in [2.,2.,2.,2.,4.]:
                speaker.update(deadline)
        self.assertEqual([x.args[0] for x in mixer.Channel.return_value.play.call_args_list], ["tick","tock","tick"])

    @patch.dict("os.environ", {"HONGIK_LAB_BALANCED_CAMERAS":"1"})
    def test_balanced_launch_preserves_display_and_guards_active_session(self):
        self.assertEqual(settings()["render"], [1280,720])
        self.assertEqual(settings()["display"], [5760,1080])
        state = dict(runtime_revision=REVISION, lab_rig=True, motion={"enabled":True}, mode="auto")
        with self.assertRaises(RuntimeError):
            restart_required(state, True)
        state["balanced_cameras"] = True
        self.assertFalse(restart_required(state, True))
