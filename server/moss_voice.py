import json
import re
import unicodedata

import cn2an
import numpy as np
import onnxruntime
from pypinyin import Style, lazy_pinyin

PUNCTUATION = str.maketrans(
    {",": "，", ".": "。", "!": "！", "?": "？", ":": "，", ";": "，"}
)
TONES = "ˉˊˇˋ˙"


class MossVoice:
    def __init__(self, model_dir):
        config = json.loads((model_dir / "moss.json").read_text(encoding="utf-8-sig"))
        self.symbols = {symbol: index for index, symbol in enumerate(config["symbols"])}
        self.sample_rate = config["data"]["sampling_rate"]
        self.add_blank = config["data"]["add_blank"]
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = 2
        self.session = onnxruntime.InferenceSession(
            str(model_dir / "moss.onnx"), sess_options=options,
            providers=["CPUExecutionProvider"],
        )

    def synthesize_wav(self, text, wav, speed):
        text = unicodedata.normalize("NFKC", text)
        text = cn2an.transform(text, "an2cn").replace("...", "…").translate(PUNCTUATION)
        text = re.sub(r"\s+", " ", text)
        units = lazy_pinyin(text, style=Style.BOPOMOFO)
        phonemes = "".join(
            unit + TONES[0] if "ㄅ" <= unit[0] <= "ㄩ" and unit[-1] not in TONES else unit
            for unit in units if unit
        )
        phonemes = "".join(symbol for symbol in phonemes if symbol in self.symbols).strip()
        if not any("ㄅ" <= symbol <= "ㄩ" for symbol in phonemes):
            raise ValueError("MOSS requires text containing Mandarin phonemes")
        if phonemes[-1] in TONES:
            phonemes += "。"
        ids = [self.symbols[symbol] for symbol in phonemes]
        if self.add_blank:
            tokens = np.zeros(len(ids) * 2 + 1, dtype=np.int64)
            tokens[1::2] = ids
        else:
            tokens = np.asarray(ids, dtype=np.int64)
        samples = self.session.run(None, {
            "input": tokens[None, :],
            "input_lengths": np.array([tokens.size], dtype=np.int64),
            "scales": np.array([0.667, speed, 0.8], dtype=np.float32),
        })[0]
        pcm = (np.clip(samples, -1, 1) * 32767).astype("<i2")
        wav.setparams((1, 2, self.sample_rate, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.tobytes())
