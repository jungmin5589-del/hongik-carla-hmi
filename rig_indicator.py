"""Local speaker for confirmed overtake requests in the lab viewer."""
import array
import io
import math
import time
import wave


def pass_requested(mode, scenario, study):
    setting = getattr(getattr(study, 'protocol', None), 'setting', {})
    return bool(setting.get('voice_output', 'pc') == 'pc' and mode == 'auto' and scenario and not scenario.completed and study
                and study.action in ('pass', 'merge') and study.indicator_requested())


def click_wav(frequency):
    rate = 44100
    samples = array.array('h', (int(9500 * math.exp(-i / (rate * .007))
                                    * math.sin(2 * math.pi * frequency * i / rate))
                                for i in range(round(rate * .04))))
    stream = io.BytesIO()
    with wave.open(stream, 'wb') as wav:
        wav.setparams((1, 2, rate, len(samples), 'NONE', 'not compressed'))
        wav.writeframes(samples.tobytes())
    stream.seek(0)
    return stream


class RigIndicator:
    def __init__(self, pygame):
        self.ready = False
        self.next_click = 0.
        self.index = 0
        try:
            pygame.mixer.init()
            self.clicks = [pygame.mixer.Sound(file=click_wav(hz)) for hz in (1650, 1200)]
            self.channel = pygame.mixer.Channel(0)
            self.ready = True
        except pygame.error as exc:
            print('Rig speaker unavailable:', exc, flush=True)

    def update(self, deadline):
        if not self.ready:
            return
        now = time.monotonic()
        if now >= deadline:
            self.next_click = 0.
            self.index = 0
        elif now >= self.next_click:
            self.channel.play(self.clicks[self.index])
            self.index = 1 - self.index
            self.next_click = now + .4
