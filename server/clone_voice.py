import io
import re
import sys
import tempfile
import wave
from pathlib import Path

from speech_markup import speech_sections


SAMPLE_RATE = 24000
MAX_SEGMENT_LENGTH = 56
SENTENCE_END = re.compile(r'[。！？!?；;\n]+|(?<!\d)\.|\.(?!\d)')
CLAUSE_END = re.compile(r'[，、：,:]+|\s+')


def split_clone_text(text):
    text = text.strip()
    while len(text) > MAX_SEGMENT_LENGTH:
        # Reserve enough text for the last segment when the split is forced.
        limit = min(MAX_SEGMENT_LENGTH, len(text) - 12)
        boundary = limit
        for pattern in (SENTENCE_END, CLAUSE_END):
            matches = pattern.finditer(text, 0, limit + 1)
            # Prefer natural breaks without emitting very short segments.
            stops = [match.end() for match in matches
                     if MAX_SEGMENT_LENGTH // 2 <= match.end() <= limit]
            if stops:
                boundary = stops[-1]
                break
        yield text[:boundary].rstrip()
        text = text[boundary:].lstrip()
    if text:
        yield text


def split_clone_audio_sections(text, pauses):
    for section, pause_ms in speech_sections(text, pauses):
        parts = list(split_clone_text(section))
        for index, part in enumerate(parts):
            yield part, pause_ms if index == len(parts) - 1 else 0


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
        from clone_tokenizer import CloneTokenizer

        use_cuda = torch.cuda.is_available()
        if not use_cuda:
            torch.set_num_threads(min(4, torch.get_num_threads()))

        config = XttsConfig()
        config.load_json(str(model_dir / "config.json"))
        self.model = Xtts(config)
        self.model.load_checkpoint(config, checkpoint_dir=str(model_dir), eval=True)
        self.model.tokenizer = CloneTokenizer(str(model_dir / "vocab.json"))
        if use_cuda:
            self.model.cuda()
        device = torch.cuda.get_device_name() if use_cuda else "CPU"
        print(f"XTTS-v2 inference device: {device}", file=sys.stderr, flush=True)

    def synthesize(self, text, reference, speed, pronunciations, pauses):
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

        segments = list(split_clone_audio_sections(text, pauses))
        output = io.BytesIO()
        offset = 0
        with wave.open(output, "wb") as wav:
            wav.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            for index, (segment, pause_ms) in enumerate(segments):
                start = text.index(segment, offset)
                offset = start + len(segment)
                self.model.tokenizer.pronunciations = {
                    len(segment[:position - start].lower()): reading for position, reading in pronunciations.items()
                    if start <= position < offset
                }
                try:
                    result = self.model.inference(
                        segment, "zh-cn", conditioning, embedding, speed=1 / speed,
                        enable_text_splitting=False,
                    )
                finally:
                    self.model.tokenizer.pronunciations = None
                samples = np.clip(result["wav"], -1, 1)
                if not samples.size:
                    raise ValueError("XTTS returned no samples")
                # Taper only the joins to avoid clicks at waveform discontinuities.
                fade_length = min(SAMPLE_RATE * 8 // 1000, samples.size // 2)
                if fade_length and len(segments) > 1:
                    fade = np.linspace(0, 1, fade_length)
                    if index > 0:
                        samples[:fade_length] *= fade
                    if index < len(segments) - 1:
                        samples[-fade_length:] *= fade[::-1]
                wav.writeframesraw((samples * 32767).astype("<i2").tobytes())
                if pause_ms:
                    wav.writeframesraw(b"\x00\x00" * (SAMPLE_RATE * pause_ms // 1000))
        return output.getvalue()
