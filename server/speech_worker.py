import base64
import io
import json
import sys
import traceback
import wave
from pathlib import Path

from clone_voice import CloneVoice, InvalidReference, validate_reference
from speech_markup import (InvalidPause, InvalidPronunciation, InvalidSpeechText,
                           UnsupportedPronunciation, apply_reading_pronunciations,
                           parse_speech_text, speech_sections)

model_dir = Path(sys.argv[1])
voices = {}


def synthesize(voice_id, text, speed):
    family, separator, speaker = voice_id.partition(":")
    if family not in voices:
        if separator:
            from sherpa_voice import SherpaVoice

            voices[family] = SherpaVoice(family, model_dir)
        elif family == "moss":
            from moss_voice import MossVoice

            voices[family] = MossVoice(model_dir)
        else:
            from piper_tts.voice import PiperVoice

            voices[family] = PiperVoice.load(
                model_dir / f"{family}.onnx", download_dir=model_dir
            )
    output = io.BytesIO()
    with wave.open(output, "wb") as wav:
        voice = voices[family]
        if separator:
            voice.synthesize_wav(text, wav, speed, int(speaker))
        elif family == "moss":
            voice.synthesize_wav(text, wav, speed)
        else:
            from piper_tts.config import SynthesisConfig

            voice.synthesize_wav(text, wav, SynthesisConfig(length_scale=speed))
    return output.getvalue()


def synthesize_reading(voice_id, text, speed, pronunciations, pauses):
    text = apply_reading_pronunciations(text, pronunciations)
    if not pauses:
        return synthesize(voice_id, text, speed)

    import numpy as np

    joined = io.BytesIO()
    with wave.open(joined, "wb") as output:
        for index, (section, pause_ms) in enumerate(speech_sections(text, pauses)):
            with wave.open(io.BytesIO(synthesize(voice_id, section, speed)), "rb") as clip:
                audio_format = clip.getparams()[:3]
                if index == 0:
                    output.setparams(clip.getparams())
                elif audio_format != output.getparams()[:3]:
                    raise ValueError("Reading segments have different audio formats")
                samples = np.frombuffer(clip.readframes(clip.getnframes()), dtype="<i2").copy()
            channels, width, rate = audio_format
            fade_length = min(rate * 8 // 1000, samples.size // 2)
            if fade_length:
                fade = np.linspace(0, 1, fade_length)
                if index > 0:
                    samples[:fade_length] = samples[:fade_length] * fade
                if pause_ms:
                    samples[-fade_length:] = samples[-fade_length:] * fade[::-1]
            output.writeframesraw(samples.tobytes())
            if pause_ms:
                output.writeframesraw(bytes(channels * width * (rate * pause_ms // 1000)))
    return joined.getvalue()


if (model_dir / "moss.onnx").is_file() and (model_dir / "moss.json").is_file():
    try:
        synthesize("moss", "你好。", 1.0)
    except Exception:
        traceback.print_exc()

for line in sys.stdin:
    try:
        request = json.loads(line)
        text, pronunciations, pauses = parse_speech_text(request["text"])
        if request["voice"] == "clone":
            reference = base64.b64decode(request["reference"], validate=True)
            validate_reference(reference)
            if "clone" not in voices:
                voices["clone"] = CloneVoice(model_dir / "xtts-v2")
            audio = voices["clone"].synthesize(text, reference, request["speed"], pronunciations, pauses)
        else:
            audio = synthesize_reading(request["voice"], text, request["speed"], pronunciations, pauses)
        print(base64.b64encode(audio).decode("ascii"), flush=True)
    except InvalidReference:
        print("invalid-reference", flush=True)
    except InvalidPronunciation:
        print("invalid-pronunciation", flush=True)
    except InvalidPause:
        print("invalid-pause", flush=True)
    except InvalidSpeechText:
        print("invalid-speech-text", flush=True)
    except UnsupportedPronunciation:
        print("unsupported-pronunciation", flush=True)
    except Exception:
        traceback.print_exc()
        print("error", flush=True)
