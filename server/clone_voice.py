import io
import sys
import tempfile
import wave
from pathlib import Path


class InvalidReference(ValueError):
    pass


def validate_reference(data):
    try:
        with wave.open(io.BytesIO(data), "rb") as audio:
            channels = audio.getnchannels()
            width = audio.getsampwidth()
            frames = audio.getnframes()
            rate = audio.getframerate()
            if (
                channels not in (1, 2)
                or width not in (1, 2, 3, 4)
                or not 8000 <= rate <= 96000
                or frames == 0
                or len(audio.readframes(frames)) != frames * channels * width
            ):
                raise InvalidReference
    except (wave.Error, EOFError, ValueError, OverflowError) as error:
        raise InvalidReference from error


class CloneVoice:
    def __init__(self, model_dir):
        import torch
        from TTS.tts.configs.xtts_config import XttsConfig
        from TTS.tts.models.xtts import Xtts

        use_cuda = torch.cuda.is_available()
        if not use_cuda:
            torch.set_num_threads(min(4, torch.get_num_threads()))

        config = XttsConfig()
        config.load_json(str(model_dir / "config.json"))
        self.model = Xtts(config)
        self.model.load_checkpoint(config, checkpoint_dir=str(model_dir), eval=True)
        if use_cuda:
            self.model.cuda()
        device = torch.cuda.get_device_name() if use_cuda else "CPU"
        print(f"XTTS-v2 inference device: {device}", file=sys.stderr, flush=True)

    def synthesize(self, text, reference, speed):
        import numpy as np

        with tempfile.TemporaryDirectory(prefix="voice-reference-") as directory:
            path = Path(directory) / "reference.wav"
            with wave.open(io.BytesIO(reference), "rb") as source:
                rate = source.getframerate()
                frames = source.readframes(min(source.getnframes(), 30 * rate))
                # Pad very short recordings so XTTS can compute its audio features.
                silent_frame = (b"\x80" if source.getsampwidth() == 1 else
                                b"\x00" * source.getsampwidth()) * source.getnchannels()
                padding = max(0, rate - source.getnframes())
                with wave.open(str(path), "wb") as target:
                    target.setparams(source.getparams())
                    target.writeframes(frames + silent_frame * padding)
            conditioning, embedding = self.model.get_conditioning_latents(audio_path=[str(path)])
        result = self.model.inference(
            text, "zh-cn", conditioning, embedding, speed=1 / speed, enable_text_splitting=True
        )
        pcm = (np.clip(result["wav"], -1, 1) * 32767).astype("<i2")
        output = io.BytesIO()
        with wave.open(output, "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", "not compressed"))
            wav.writeframes(pcm.tobytes())
        return output.getvalue()
