"""Turning what you said into text, on this machine.

The counterpart to reading answers aloud. Same rule as everything else here:
nothing leaves the computer. The browser's own speech recognition would have
been a morning's work, but it uploads the audio - Safari's to Apple, Chrome's
to Google - and the words spoken to this program are the ones `.env.example`
warns about: work, grief, illness, money. Sending them away by microphone
instead of by API would undo the reason for running the model locally.

So: whisper.cpp, via `pywhispercpp`, loading a model from disk.

**Audio arrives already decoded.** The browser records in whatever container it
prefers - webm/opus in Chrome, mp4/aac in Safari - and then decodes and
resamples it *itself*, using the Web Audio API, before sending 16 kHz mono WAV.
That is not a detail: it means this file needs no ffmpeg, no audio codec and no
third dependency. The browser already contains a decoder for the format it just
chose, so it is the natural place to do the work.

**Absent is not broken.** No library, no model, or a model that will not load,
all mean the same thing to a caller: `open_transcriber()` returns None and the
interface simply does not offer a microphone. It is the posture `Journal.open`
takes, for the same reason - a feature that cannot run should not be able to
stop the program that hosts it.
"""

from __future__ import annotations

import array
import io
import wave
from dataclasses import dataclass
from pathlib import Path

# whisper.cpp is trained on 16 kHz mono. The browser resamples to this before
# sending, so anything else here means the client and this file disagree.
SAMPLE_RATE = 16_000

# Whisper pads or truncates to 30-second windows internally; anything under a
# fifth of a second is a misfire - a tapped button, a cough - and transcribing
# it wastes a second to produce nothing or, worse, a hallucinated "Thank you."
MIN_SAMPLES = SAMPLE_RATE // 5

# A spoken answer to a challenge can run long, but not this long. Ten minutes
# of audio is a stuck button, and whisper would chew on it for a while.
MAX_SECONDS = 600


class AudioUnusable(ValueError):
    """The bytes posted were not the mono 16 kHz WAV this expects."""


@dataclass(frozen=True)
class Heard:
    text: str
    seconds: float


def decode_wav(data: bytes) -> array.array:
    """16-bit mono WAV bytes to samples, using only the standard library.

    Deliberately strict. The browser controls exactly what it sends, so a file
    that is not in this one shape means something upstream changed, and saying
    so is more useful than resampling whatever turns up.
    """
    try:
        with wave.open(io.BytesIO(data), "rb") as handle:
            channels = handle.getnchannels()
            width = handle.getsampwidth()
            rate = handle.getframerate()
            frames = handle.readframes(handle.getnframes())
    except (wave.Error, EOFError) as exc:
        raise AudioUnusable(f"not a readable WAV: {exc}") from exc

    if channels != 1 or width != 2 or rate != SAMPLE_RATE:
        raise AudioUnusable(
            f"expected mono 16-bit {SAMPLE_RATE} Hz WAV, got {channels}ch "
            f"{width * 8}-bit {rate} Hz"
        )
    if len(frames) > MAX_SECONDS * SAMPLE_RATE * 2:
        raise AudioUnusable("that recording is longer than ten minutes")

    samples = array.array("h")
    samples.frombytes(frames)
    return samples


class Transcriber:
    """A loaded whisper model. Constructed only by `open_transcriber`."""

    def __init__(self, model, name: str):
        self._model = model
        self.name = name

    def hear(self, wav: bytes) -> Heard:
        samples = decode_wav(wav)
        seconds = len(samples) / SAMPLE_RATE
        if len(samples) < MIN_SAMPLES:
            return Heard(text="", seconds=seconds)

        # whisper.cpp wants floats in -1..1.
        audio = [sample / 32768.0 for sample in samples]
        segments = self._model.transcribe(audio)
        said = " ".join(segment.text.strip() for segment in segments).strip()
        return Heard(text=said, seconds=seconds)


def model_file(model_name: str, models_dir: Path | None = None) -> Path | None:
    """Where the model would be on disk, or None if the library is absent."""
    try:
        from pywhispercpp import constants
    except Exception:  # noqa: BLE001 - not installed
        return None
    directory = Path(models_dir) if models_dir else Path(constants.MODELS_DIR)
    return directory / f"ggml-{model_name}.bin"


def open_transcriber(model_name: str | None, models_dir: Path | None = None):
    """Load the model, or return None if it cannot be loaded.

    None rather than an exception: every caller's correct response to a missing
    model is to carry on without a microphone, and making each of them write
    that try/except invites one of them to get it wrong.

    **It will not download anything.** Asked for a model it does not have,
    pywhispercpp fetches it - which, on a first `make serve`, would be several
    hundred megabytes arriving with no explanation and the server apparently
    hung. So the file is checked for first, and `scripts/use-whisper.sh` is
    what deliberately puts it there.
    """
    if not model_name:
        return None
    path = model_file(model_name, models_dir)
    if path is None or not path.exists():
        return None
    try:
        from pywhispercpp.model import Model
    except Exception:  # noqa: BLE001 - not installed, or built for another CPU
        return None
    try:
        # print_progress belongs in a terminal, not in a server's log.
        model = Model(str(path), print_realtime=False, print_progress=False)
    except Exception:  # noqa: BLE001 - corrupt, or out of memory
        return None
    return Transcriber(model, model_name)
