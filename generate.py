"""
Audio generation module using ElevenLabs TTS API.
"""

import sys
import time
from pathlib import Path

from elevenlabs import ElevenLabs


def list_voices(api_key):
    """List available ElevenLabs voices."""
    client = ElevenLabs(api_key=api_key)
    response = client.voices.get_all()

    print(f"{'Name':<25} {'Voice ID':<25} {'Category':<15}")
    print("-" * 65)
    for voice in response.voices:
        category = getattr(voice, "category", "unknown")
        print(f"{voice.name:<25} {voice.voice_id:<25} {category:<15}")


def _resolve_voice_id(client, voice_name_or_id):
    """Resolve a voice name to its ID, or return the ID if already one."""
    try:
        response = client.voices.get_all()
        for voice in response.voices:
            if voice.name.lower() == voice_name_or_id.lower():
                return voice.voice_id
            if voice.voice_id == voice_name_or_id:
                return voice.voice_id
    except Exception:
        pass

    return voice_name_or_id


def generate_audio(sections, api_key, output_dir, voice="Rachel"):
    """Generate TTS audio files from extracted sections.

    Args:
        sections: List of scenario dicts from extract step
        api_key: ElevenLabs API key
        output_dir: Base directory for audio output
        voice: Voice name or ID
    """
    client = ElevenLabs(api_key=api_key)
    voice_id = _resolve_voice_id(client, voice)

    output_dir = Path(output_dir)
    total_entries = sum(len(s["entries"]) for s in sections)
    generated = 0
    errors = 0

    print(f"Generating audio for {total_entries} entries using voice '{voice}'")
    print(f"Output directory: {output_dir}\n")

    for scenario in sections:
        scenario_dir = output_dir / scenario["scenario_folder"]
        scenario_dir.mkdir(parents=True, exist_ok=True)
        print(f"--- {scenario['scenario']} ---")

        for entry in scenario["entries"]:
            filename = f"{entry['label']}.mp3"
            filepath = scenario_dir / filename

            if filepath.exists():
                print(f"  [skip] {filename} (already exists)")
                generated += 1
                continue

            try:
                audio_generator = client.text_to_speech.convert(
                    voice_id=voice_id,
                    text=entry["text"],
                    model_id="eleven_multilingual_v2",
                    output_format="mp3_44100_128",
                )

                audio_bytes = b"".join(audio_generator)

                with open(filepath, "wb") as f:
                    f.write(audio_bytes)

                generated += 1
                print(f"  [done] {filename} ({len(audio_bytes) / 1024:.1f} KB)")

                time.sleep(0.2)

            except Exception as e:
                errors += 1
                print(f"  [ERROR] {filename}: {e}", file=sys.stderr)

    print(f"\nComplete: {generated}/{total_entries} files generated, {errors} errors.")
    print(f"Audio saved to: {output_dir}")


REDACTED = "█"
SAMPLE_RATE = 24000  # pcm_24000 is available on every ElevenLabs plan


def audio_ext(text):
    """Redacted text (Scarlet Keys dossiers) is spliced with static as WAV."""
    return "wav" if REDACTED in (text or "") else "mp3"


def static_noise(seconds, rate=SAMPLE_RATE, seed=0):
    """Radio static as 16-bit mono PCM: band-limited noise with a flutter
    and a few crackles, faded in and out. Made locally (no TTS credits)."""
    import random
    from array import array
    rnd = random.Random(seed)
    n = max(int(seconds * rate), 1)
    hp_a = 0.92          # one-pole high-pass (~300 Hz): no rumble
    lp_a = 0.55          # one-pole low-pass (~3.5 kHz): telephone/radio band
    x_prev = hp = lp = 0.0
    flutter, target = 0.8, 0.8
    raw = []
    for i in range(n):
        if i % 600 == 0:
            target = rnd.uniform(0.55, 1.0)
        flutter += (target - flutter) * 0.002
        x = rnd.uniform(-1, 1)
        if rnd.random() < 0.0015:          # crackle
            x *= rnd.uniform(4, 8)
        hp = hp_a * (hp + x - x_prev)
        x_prev = x
        lp += lp_a * (hp - lp)
        raw.append(lp * flutter)
    rms = (sum(v * v for v in raw) / n) ** 0.5 or 1.0
    gain = 3500 / rms                      # about -19 dBFS
    fade = min(int(0.03 * rate), n // 2)
    out = array("h")
    for i, v in enumerate(raw):
        env = min(1.0, i / fade if fade else 1.0, (n - 1 - i) / fade if fade else 1.0)
        out.append(max(-32767, min(32767, int(v * gain * env))))
    return out.tobytes()


def _redaction_seconds(length):
    return min(3.0, max(0.4, length * 0.05))


def _generate_redacted(client, text, filepath, voice_id, model_id):
    """Speak the visible parts and put static where text is blacked out."""
    import re
    import wave
    parts = re.split("(" + REDACTED + "+)", text)

    def context(chunks, tail):
        joined = re.sub(r"\s+", " ", " … ".join(c.strip() for c in chunks if c.strip()))
        return (joined[-300:] if tail else joined[:300]) or None

    silence = b"\x00\x00" * int(0.06 * SAMPLE_RATE)
    pcm = bytearray()
    for i, part in enumerate(parts):
        if not part:
            continue
        if REDACTED in part:
            pcm += silence + static_noise(_redaction_seconds(len(part)), seed=i) + silence
            continue
        if not re.search(r"\w", part):
            continue  # stray punctuation between two redactions
        before = [p for p in parts[:i] if REDACTED not in p]
        after = [p for p in parts[i + 1:] if REDACTED not in p]
        kwargs = dict(voice_id=voice_id, text=part.strip(),
                      model_id=model_id or "eleven_multilingual_v2",
                      output_format=f"pcm_{SAMPLE_RATE}")
        stitch = {k: v for k, v in (("previous_text", context(before, True)),
                                     ("next_text", context(after, False))) if v}
        try:
            audio = b"".join(client.text_to_speech.convert(**kwargs, **stitch))
        except Exception:
            if not stitch:
                raise
            # some models don't take previous/next text
            audio = b"".join(client.text_to_speech.convert(**kwargs))
        pcm += audio
    with wave.open(str(filepath), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SAMPLE_RATE)
        w.writeframes(bytes(pcm))


def generate_audio_entry(text, filepath, api_key, voice_id, model_id=None):
    """Generate a single audio file from text. Text with redactions (█) is
    written as WAV with static in their place — see audio_ext()."""
    client = ElevenLabs(api_key=api_key)
    if REDACTED in text:
        _generate_redacted(client, text, filepath, voice_id, model_id)
        return
    audio_generator = client.text_to_speech.convert(
        voice_id=voice_id,
        text=text,
        model_id=model_id or "eleven_multilingual_v2",
        output_format="mp3_44100_128",
    )
    audio_bytes = b"".join(audio_generator)
    with open(filepath, "wb") as f:
        f.write(audio_bytes)
