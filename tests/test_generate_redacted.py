"""Redacted text (Scarlet Keys dossiers): visible parts are spoken, each run
of █ becomes static, and the result is a WAV. Fake TTS client, no network."""
import wave

import pytest

import generate


class FakeTTS:
    def __init__(self, fail_stitch=False):
        self.calls = []
        self.fail_stitch = fail_stitch

    def convert(self, **kwargs):
        self.calls.append(kwargs)
        if self.fail_stitch and ("previous_text" in kwargs or "next_text" in kwargs):
            raise RuntimeError("previous_text not supported for this model")
        # 0.5 s of "speech" per call
        return iter([b"\x10\x00" * (generate.SAMPLE_RATE // 2)])


class FakeClient:
    def __init__(self, tts):
        self.text_to_speech = tts


@pytest.fixture
def fake(monkeypatch):
    def make(fail_stitch=False):
        tts = FakeTTS(fail_stitch)
        monkeypatch.setattr(generate, "ElevenLabs", lambda api_key: FakeClient(tts))
        return tts
    return make


def duration(path):
    with wave.open(str(path)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, generate.SAMPLE_RATE)
        return w.getnframes() / w.getframerate()


def test_audio_ext():
    assert generate.audio_ext("Power to █████ and ███.") == "wav"
    assert generate.audio_ext("Plain text.") == "mp3"


def test_static_replaces_redactions(fake, tmp_path):
    tts = fake()
    out = tmp_path / "dossier.wav"
    text = "Power to " + "█" * 20 + " and " + "█" * 4 + ". Channels energy."
    generate.generate_audio_entry(text, out, "key", "voice", "eleven_multilingual_v2")

    spoken = [c["text"] for c in tts.calls]
    assert spoken == ["Power to", "and", ". Channels energy."]
    assert all("█" not in c.get("previous_text", "") + c.get("next_text", "") for c in tts.calls)
    assert tts.calls[1]["previous_text"].endswith("Power to")
    assert tts.calls[1]["next_text"].startswith(". Channels")
    assert all(c["output_format"] == "pcm_24000" for c in tts.calls)
    # 3 × 0.5 s speech + static (20 chars → 1.0 s, 4 chars → min 0.4 s) + 4 × 0.06 s gaps
    assert duration(out) == pytest.approx(1.5 + 1.0 + 0.4 + 0.24, abs=0.01)


def test_punctuation_between_redactions_not_sent(fake, tmp_path):
    tts = fake()
    generate.generate_audio_entry("A " + "█" * 3 + ", " + "█" * 3 + " B", tmp_path / "x.wav", "k", "v")
    assert [c["text"] for c in tts.calls] == ["A", "B"]


def test_retries_without_stitching(fake, tmp_path):
    tts = fake(fail_stitch=True)
    generate.generate_audio_entry("A " + "█" * 3 + " B", tmp_path / "x.wav", "k", "v", "eleven_v3")
    assert [c["text"] for c in tts.calls] == ["A", "A", "B", "B"]
    assert "previous_text" not in tts.calls[-1]


def test_fully_redacted(fake, tmp_path):
    tts = fake()
    out = tmp_path / "x.wav"
    generate.generate_audio_entry("█" * 100, out, "k", "v")
    assert tts.calls == []
    assert duration(out) == pytest.approx(3.0 + 0.12, abs=0.01)
