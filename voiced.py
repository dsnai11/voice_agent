"""Does a short piece of microphone sound carry a human voice? Used only to decide whether Ria should stop speaking.

A voice has a pitch: in the 180-3000 Hz band (where speech is clear and fan hum, rumble and thumps mostly are not) the wave
repeats 80 to 400 times a second. Hiss, knocks and rumble do not repeat like that. No model needed.
Other people talking, a TV or a song also have a voice: this cannot tell them from the customer.
"""
import numpy as np

RATE = 16000
WINDOW = 960                       # 60 ms: long enough for two periods of a low voice
LOW_HZ, HIGH_HZ = 180, 3000
LAG_MIN, LAG_MAX = RATE // 400, RATE // 80
PERIODIC = 0.45                    # how strongly the wave must repeat (1 = perfectly)
BAND_SHARE = 0.20                  # at least this part of the energy lies in the speech band


def score(window: np.ndarray) -> tuple:
    """(how strongly it repeats at a voice pitch, share of the energy in the speech band)."""
    x = np.asarray(window, dtype="float64")
    if x.size < LAG_MAX * 2:
        return 0.0, 0.0
    x = x - x.mean()
    spec = np.fft.rfft(x, 2048)
    freq = np.fft.rfftfreq(2048, 1 / RATE)
    total = float(np.sum(np.abs(spec) ** 2)) + 1e-12
    spec[(freq < LOW_HZ) | (freq > HIGH_HZ)] = 0
    share = float(np.sum(np.abs(spec) ** 2)) / total
    y = np.fft.irfft(spec, 2048)[: x.size]
    best = 0.0
    for lag in range(LAG_MIN, LAG_MAX + 1):
        a, b = y[:-lag], y[lag:]
        d = float(np.sqrt(np.dot(a, a) * np.dot(b, b)))
        if d > 1e-12:
            best = max(best, float(np.dot(a, b)) / d)
    return best, share


def speech_level(audio: np.ndarray) -> float:
    """How loud the speech in a clip is: the louder 30 ms pieces (80th percentile), so pauses do not pull it down."""
    x = np.asarray(audio, dtype="float64")
    frames = [float(np.sqrt(np.mean(x[i:i + 480] ** 2))) for i in range(0, max(1, x.size - 479), 480)]
    return float(np.percentile(frames, 80))


class CustomerLevel:
    """Remembers how loud THIS caller speaks, and gives the loudness below which sound is somebody else's: a TV, people across the room.
    Measured on 396 real sentences: only about 1 in 200 of a caller's own sentences was below a fifth of their usual level."""

    def __init__(self, share: float, cap: float = 0.04):
        self.share, self.cap, self.levels = share, cap, []

    def heard(self, audio: np.ndarray) -> None:
        self.levels = (self.levels + [speech_level(audio)])[-6:]

    def forget(self) -> None:
        self.levels = []

    def is_far(self, clip: np.ndarray) -> bool:
        """The whole clip is far quieter than the caller: it is not the caller. (A little above the block threshold: short peaks of a TV pass that one.)"""
        if self.share <= 0 or len(self.levels) < 2:
            return False
        return speech_level(clip) < min(self.cap, 1.25 * self.share * float(np.median(self.levels)))

    def floor(self, base: float) -> float:
        """The speech threshold to use: `base` (room noise) until two real sentences were heard."""
        if self.share <= 0 or len(self.levels) < 2:
            return base
        return max(base, min(self.cap, self.share * float(np.median(self.levels))))


def is_voice(window: np.ndarray) -> bool:
    periodic, share = score(window)
    return periodic >= PERIODIC and share >= BAND_SHARE
