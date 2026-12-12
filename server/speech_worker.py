import base64
import io
import json
import sys
import traceback
import wave
from pathlib import Path

from clone_voice import (CloneVoice, InvalidCloneText, InvalidPause, InvalidPronunciation,
                         InvalidReference, parse_clone_text, validate_reference)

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


if (model_dir / "moss.onnx").is_file() and (model_dir / "moss.json").is_file():
    try:
        synthesize("moss", "你好。", 1.0)
    except Exception:
        traceback.print_exc()

for line in sys.stdin:
    try:
        request = json.loads(line)
        if request["voice"] == "clone":
            text, pronunciations, pauses = parse_clone_text(request["text"])
            reference = base64.b64decode(request["reference"], validate=True)
            validate_reference(reference)
            if "clone" not in voices:
                voices["clone"] = CloneVoice(model_dir / "xtts-v2")
            audio = voices["clone"].synthesize(text, reference, request["speed"], pronunciations, pauses)
        else:
            audio = synthesize(request["voice"], request["text"], request["speed"])
        print(base64.b64encode(audio).decode("ascii"), flush=True)
    except InvalidReference:
        print("invalid-reference", flush=True)
    except InvalidPronunciation:
        print("invalid-pronunciation", flush=True)
    except InvalidPause:
        print("invalid-pause", flush=True)
    except InvalidCloneText:
        print("invalid-clone-text", flush=True)
    except Exception:
        traceback.print_exc()
        print("error", flush=True)
