from pypinyin import Style, pinyin
from TTS.tts.layers.xtts.tokenizer import VoiceBpeTokenizer, multilingual_cleaners


class CloneTokenizer(VoiceBpeTokenizer):
    pronunciations = None

    def preprocess_text(self, text, lang):
        if lang != "zh" or not self.pronunciations:
            return super().preprocess_text(text, lang)

        # Keep the marked positions through XTTS normalization, which can expand numbers.
        marker = next(chr(code) for code in range(0xE000, 0xE100) if chr(code) not in text)
        marked = "".join(marker if index in self.pronunciations else char
                         for index, char in enumerate(text))
        normalized = list(multilingual_cleaners(marked, lang))
        positions = [index for index, char in enumerate(normalized) if char == marker]
        if len(positions) != len(self.pronunciations):
            raise ValueError("XTTS normalization changed the pronunciation markers")

        # Restore the original characters before Pinyin conversion so neighboring
        # polyphonic characters still get their usual phrase context.
        for index, source in zip(positions, self.pronunciations):
            normalized[index] = text[source]
        syllables = pinyin("".join(normalized), style=Style.TONE3,
                           neutral_tone_with_five=True, errors=list)
        for index, pronunciation in zip(positions, self.pronunciations.values()):
            syllables[index] = [pronunciation]
        return "".join(item[0] for item in syllables)
