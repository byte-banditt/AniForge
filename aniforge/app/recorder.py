"""Records speech as the 16 kHz mono WAV that Saaras likes best."""

import array
import wave

from PySide6.QtCore import QObject, Signal
from PySide6.QtMultimedia import QAudioFormat, QAudioSource, QMediaDevices

RATE = 16000
MAX_SECONDS = 29  # Saaras accepts up to 30


class Recorder(QObject):
    level = Signal(float, float)  # seconds so far, loudness 0 to 1
    full = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._source, self._data = None, bytearray()

    recording = property(lambda self: self._source is not None)

    def start(self):
        device = QMediaDevices.defaultAudioInput()
        if device.isNull():
            raise RuntimeError("No microphone was found. You can type instead.")
        sound = QAudioFormat()
        sound.setSampleRate(RATE)
        sound.setChannelCount(1)
        sound.setSampleFormat(QAudioFormat.SampleFormat.Int16)
        self._data = bytearray()
        self._source = QAudioSource(device, sound, self)
        self._input = self._source.start()
        if self._input is None:
            self._source = None
            raise RuntimeError("The microphone could not be opened. You can type instead.")
        self._input.readyRead.connect(self._read)

    def _read(self):
        chunk = bytes(self._input.readAll().data())
        self._data += chunk
        samples = array.array("h", chunk[: len(chunk) // 2 * 2])
        seconds = len(self._data) / 2 / RATE
        self.level.emit(seconds, max(map(abs, samples), default=0) / 32768)
        if seconds >= MAX_SECONDS:
            self.full.emit()

    def stop(self, path):
        """Save the recording and return its path."""
        self._source.stop()
        self._source = None
        return save(self._data, path)


def save(data, path):
    data = bytes(data[: MAX_SECONDS * RATE * 2])
    samples = array.array("h", data[: len(data) // 2 * 2])
    if len(samples) < RATE // 2:
        raise RuntimeError("The recording is too short. Hold on a little longer.")
    if max(map(abs, samples)) < 100:
        raise RuntimeError("No sound arrived. Allow the microphone for this app (or for Terminal) in the system's privacy settings.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as audio:
        audio.setnchannels(1)
        audio.setsampwidth(2)
        audio.setframerate(RATE)
        audio.writeframes(samples.tobytes())
    return path
