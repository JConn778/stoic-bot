"""Hearing a spoken turn, without the audio leaving the machine."""

from __future__ import annotations

import io
import struct
import wave

import pytest

from stoic import listen, server


def wav_bytes(seconds=1.0, rate=listen.SAMPLE_RATE, channels=1, width=2) -> bytes:
    frames = int(seconds * rate)
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as handle:
        handle.setnchannels(channels)
        handle.setsampwidth(width)
        handle.setframerate(rate)
        handle.writeframes(struct.pack("<h", 1200) * frames * channels)
    return buffer.getvalue()


class FakeEars:
    """Stands in for a loaded model, so the endpoint can be tested without one."""

    def __init__(self, said="I keep putting it off."):
        self.said = said
        self.heard_samples = None

    def hear(self, wav: bytes) -> listen.Heard:
        samples = listen.decode_wav(wav)
        self.heard_samples = len(samples)
        return listen.Heard(text=self.said, seconds=len(samples) / listen.SAMPLE_RATE)


# ------------------------------------------------------------------ decoding


def test_it_reads_the_wav_the_browser_promises_to_send():
    samples = listen.decode_wav(wav_bytes(0.5))
    assert len(samples) == listen.SAMPLE_RATE // 2


@pytest.mark.parametrize(
    "kwargs",
    [
        {"rate": 44100},      # not resampled by the browser
        {"channels": 2},      # not mixed to mono
        {"width": 1},         # 8-bit
    ],
)
def test_audio_in_any_other_shape_is_refused(kwargs):
    """The browser controls exactly what it sends. Anything else means something
    upstream changed, and saying so beats quietly resampling whatever arrives."""
    with pytest.raises(listen.AudioUnusable):
        listen.decode_wav(wav_bytes(0.2, **kwargs))


def test_something_that_is_not_a_wav_at_all_is_refused():
    with pytest.raises(listen.AudioUnusable):
        listen.decode_wav(b"this is not audio")


def test_a_tapped_button_is_not_sent_to_the_model():
    """Whisper invents speech for near-silence - a stray 'Thank you.' is its
    signature. Too short to be words is answered with no words."""
    ears = listen.Transcriber(model=None, name="test")
    heard = ears.hear(wav_bytes(0.05))
    assert heard.text == ""


# ------------------------------------------------------------------ loading


def test_no_model_on_disk_means_no_microphone(tmp_path):
    """Not an error. The interface simply does not offer one."""
    assert listen.open_transcriber("base.en", models_dir=tmp_path) is None


def test_turning_it_off_is_respected():
    assert listen.open_transcriber(None) is None


def test_loading_never_downloads(tmp_path, monkeypatch):
    """A first `make serve` must not silently pull several hundred megabytes.

    pywhispercpp fetches a model it does not have, so the file is checked for
    first; `scripts/use-whisper.sh` is what deliberately puts it there.
    """
    downloaded = []
    monkeypatch.setattr(
        listen, "model_file", lambda name, d=None: tmp_path / f"ggml-{name}.bin"
    )

    def explode(*args, **kwargs):
        downloaded.append(args)
        raise AssertionError("tried to download a model during startup")

    monkeypatch.setitem(__import__("sys").modules, "pywhispercpp.model", type(
        "M", (), {"Model": staticmethod(explode)}
    ))
    assert listen.open_transcriber("base.en") is None
    assert not downloaded


# ----------------------------------------------------------------- endpoint


def test_the_microphone_is_not_offered_without_a_model(client, monkeypatch):
    monkeypatch.setattr(server, "_transcriber", None)
    assert client.get("/api/corpus").json()["listening"] is False
    refused = client.post("/api/listen", content=wav_bytes(0.5))
    assert refused.status_code == 503
    assert "make whisper" in refused.json()["detail"]


def test_a_spoken_turn_comes_back_as_text(client, monkeypatch):
    ears = FakeEars()
    monkeypatch.setattr(server, "_transcriber", ears)
    assert client.get("/api/corpus").json()["listening"] is True

    body = client.post("/api/listen", content=wav_bytes(2.0)).json()
    assert body["text"] == "I keep putting it off."
    assert body["seconds"] == 2.0
    assert ears.heard_samples == 2 * listen.SAMPLE_RATE


def test_unusable_audio_is_reported_rather_than_guessed_at(client, monkeypatch):
    monkeypatch.setattr(server, "_transcriber", FakeEars())
    bad = client.post("/api/listen", content=wav_bytes(0.2, rate=44100))
    assert bad.status_code == 400
    assert "16000 Hz" in bad.json()["detail"]

    empty = client.post("/api/listen", content=b"")
    assert empty.status_code == 400


def test_a_stuck_button_is_refused_before_the_model_sees_it(client, monkeypatch):
    monkeypatch.setattr(server, "_transcriber", FakeEars())
    too_long = b"x" * (listen.MAX_SECONDS * listen.SAMPLE_RATE * 2 + 4096)
    assert client.post("/api/listen", content=too_long).status_code == 413
