import numpy as np
import sherpa_onnx as sherpa


class SherpaVoice:
    def __init__(self, family, models):
        path = models / family
        rules = [str(path / name) for name in ("phone.fst", "date.fst", "number.fst")
                 if (path / name).is_file()]
        if family == "kokoro-multi-lang-v1_1":
            model = sherpa.OfflineTtsModelConfig(
                kokoro=sherpa.OfflineTtsKokoroModelConfig(
                    model=str(path / "model.onnx"),
                    voices=str(path / "voices.bin"),
                    tokens=str(path / "tokens.txt"),
                    data_dir=str(path / "espeak-ng-data"),
                    lexicon=",".join(str(path / name) for name in
                                     ("lexicon-us-en.txt", "lexicon-zh.txt")),
                ),
                num_threads=2,
            )
        else:
            model = sherpa.OfflineTtsModelConfig(
                vits=sherpa.OfflineTtsVitsModelConfig(
                    model=str(path / "model.onnx"),
                    lexicon=str(path / "lexicon.txt"),
                    tokens=str(path / "tokens.txt"),
                ),
                num_threads=2,
            )
        config = sherpa.OfflineTtsConfig(model=model, rule_fsts=",".join(rules))
        if not config.validate():
            raise ValueError(f"Invalid Sherpa-ONNX configuration for {family}")
        self.tts = sherpa.OfflineTts(config)

    def synthesize_wav(self, text, wav, speed, speaker):
        audio = self.tts.generate(text, sid=speaker, speed=1 / speed)
        pcm = (np.clip(audio.samples, -1, 1) * 32767).astype("<i2")
        if not pcm.size:
            raise ValueError("The model returned no samples")
        wav.setparams((1, 2, audio.sample_rate, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.tobytes())
