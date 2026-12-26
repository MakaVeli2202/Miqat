"""Short local cues, played in a worker so the banner keeps moving."""
import io
import math
import wave
from array import array
from functools import lru_cache


def bell(t, frequency):
    if t <= 0:
        return 0
    phase = math.tau * frequency * t
    return min(t * 100, 1) * math.exp(-14 * t) * (math.sin(phase) + 0.27 * math.sin(phase * 1.5))


@lru_cache(maxsize=3)
def cue_bytes(kind):
    rate = 22050
    duration = {"soon": 0.18, "now": 0.65, "adhkar": 0.34}[kind]
    samples = array("h")
    for i in range(int(rate * duration)):
        t = i / rate
        if kind == "soon":
            phase = math.tau * (410 * t + 8 * (1 - math.exp(-45 * t)))
            value = 5400 * min(1, t * 250) * math.exp(-26*t) * math.sin(phase)
        elif kind == "now":
            value = 4100 * (bell(t, 523.25) + bell(t - 0.175, 783.99))
        else:
            value = 3400 * bell(t, 659)
        samples.append(round(value * min(1, (duration-t)*80)))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setparams((1, 2, rate, 0, "NONE", "not compressed"))
        wav.writeframes(samples.tobytes())
    return buf.getvalue()


def scale_clip(source, target, level):
    with wave.open(str(source), "rb") as audio:
        params = audio.getparams()
        gain = min(100, max(0, level)) / 100
        if params.sampwidth != 2 or params.comptype != "NONE":
            raise ValueError("Choose a 16-bit PCM WAV file.")
        with wave.open(str(target), "wb") as result:
            result.setparams(params)
            while chunk := audio.readframes(8192):
                result.writeframesraw(array("h", (round(v * gain) for v in array("h", chunk))).tobytes())
        return params.nframes / params.framerate


def play(winsound, kind):
    try:
        winsound.PlaySound(cue_bytes(kind), winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        return True
    except (RuntimeError, OSError):
        return False
