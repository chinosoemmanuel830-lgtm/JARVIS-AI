"""Microphone input with simple voice activity detection (volume based)."""
import time
from collections import deque

import numpy as np
import sounddevice as sd

from config import voice_settings as cfg

BLOCK = 480                                   # 30 milliseconds of audio
BLOCK_SECONDS = BLOCK / cfg.SAMPLE_RATE


def list_input_devices():
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
            if d["max_input_channels"] > 0]


def rms(block):
    """Loudness of an audio block (0.0 = silent, 1.0 = maximum)."""
    x = block.astype(np.float32) / 32768.0
    return float(np.sqrt(np.mean(x * x)))


class Microphone:
    def __init__(self):
        self.stream = None
        self.threshold = 0.02

    def open(self):
        self.stream = sd.InputStream(
            samplerate=cfg.SAMPLE_RATE, channels=1, dtype="int16",
            blocksize=BLOCK, device=cfg.INPUT_DEVICE,
        )
        self.stream.start()

    def close(self):
        if self.stream is not None:
            self.stream.stop()
            self.stream.close()
            self.stream = None

    def read_block(self):
        data, _ = self.stream.read(BLOCK)
        return data[:, 0]

    def calibrate(self, seconds=1.5):
        """Measure background noise and set the speech threshold."""
        levels = [rms(self.read_block()) for _ in range(int(seconds / BLOCK_SECONDS))]
        ambient = float(np.median(levels))
        self.threshold = max(ambient * cfg.SENSITIVITY, 0.01)
        return ambient

    def flush(self):
        """Throw away audio that piled up (e.g. while JARVIS was speaking)."""
        time.sleep(0.3)
        while self.stream.read_available >= BLOCK:
            self.stream.read(BLOCK)

    def listen(self, wait_seconds=None, lead_in=None):
        """Wait for speech, record until a pause, return audio (float32).
        Returns None if nothing is heard within wait_seconds.
        lead_in: audio blocks already heard (used after an interruption)."""
        pre = deque(lead_in or [], maxlen=20)       # ~0.6 s of audio before speech
        started = time.time()
        loud = 3 if lead_in else 0
        while loud < 3:
            block = self.read_block()
            pre.append(block)
            loud = loud + 1 if rms(block) > self.threshold else 0
            if wait_seconds is not None and time.time() - started > wait_seconds:
                return None

        frames = list(pre)
        silent = 0
        max_blocks = int(cfg.MAX_RECORD_SECONDS / BLOCK_SECONDS)
        silence_blocks = int(cfg.SILENCE_SECONDS / BLOCK_SECONDS)
        while len(frames) < max_blocks and silent < silence_blocks:
            block = self.read_block()
            frames.append(block)
            silent = 0 if rms(block) > self.threshold else silent + 1
        return np.concatenate(frames).astype(np.float32) / 32768.0
