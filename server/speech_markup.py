import re
from functools import lru_cache
from unicodedata import name


ANNOTATION = re.compile(r'【([^【】:：]+)[:：]([^【】]*)】')


class InvalidPause(ValueError):
    pass


class InvalidPronunciation(ValueError):
    pass


class InvalidSpeechText(ValueError):
    pass


class UnsupportedPronunciation(ValueError):
    pass


@lru_cache(maxsize=1)
def pinyin_syllables():
    from pypinyin.constants import PINYIN_DICT
    from pypinyin.contrib.tone_convert import to_normal

    return {to_normal(reading) for readings in PINYIN_DICT.values() for reading in readings.split(",")}


def parse_speech_text(text):
    pronunciations = {}
    pauses = {}
    removed = 0

    def replace(match):
        nonlocal removed
        char, value = match.groups()
        position = match.start() - removed
        if char == "停顿":
            duration = re.fullmatch(r"([1-9][0-9]{0,3})\s*ms", value.strip().lower())
            if not duration or int(duration[1]) > 5000:
                raise InvalidPause
            pauses[position] = pauses.get(position, 0) + int(duration[1])
            removed += len(match[0])
            return ""
        reading = value.strip().lower().replace("ü", "v")
        if (len(char) != 1 or not name(char, "").startswith(
                ("CJK UNIFIED IDEOGRAPH-", "CJK COMPATIBILITY IDEOGRAPH-"))
                or not re.fullmatch(r"[a-z]{1,6}[1-5]", reading)
                or reading[:-1] not in pinyin_syllables()):
            raise InvalidPronunciation
        pronunciations[position] = reading
        removed += len(match[0]) - 1
        return char

    plain = ANNOTATION.sub(replace, text)
    if re.search(r'【停顿[:：]', plain) or sum(pauses.values()) > 30_000:
        raise InvalidPause
    if pauses:
        boundaries = [0, *pauses, len(plain)]
        if any(not plain[start:end].strip() for start, end in zip(boundaries, boundaries[1:])):
            raise InvalidPause
    if re.search(r'【[^【】]*[:：]', plain):
        raise InvalidPronunciation
    if not plain.strip() or len(plain.encode("utf-16-le", errors="surrogatepass")) > 400:
        raise InvalidSpeechText
    return plain, pronunciations, pauses


@lru_cache(maxsize=1)
def pronunciation_characters():
    from pypinyin.constants import PINYIN_DICT
    from pypinyin.contrib.tone_convert import to_tone3

    candidates = {}
    for codepoint, readings in PINYIN_DICT.items():
        char = chr(codepoint)
        first, _, alternatives = readings.partition(",")
        try:
            encoded = char.encode("gb2312")
            common = len(encoded) == 2 and 0xB0 <= encoded[0] <= 0xD7
        except UnicodeEncodeError:
            common = False
        # A common, unambiguous homophone works with more model lexicons.
        rank = (not common, bool(alternatives), codepoint)
        reading = to_tone3(first, neutral_tone_with_five=True)
        if reading not in candidates or rank < candidates[reading][0]:
            candidates[reading] = (rank, char)
    return {reading: char for reading, (_, char) in candidates.items()}


def apply_reading_pronunciations(text, pronunciations):
    if not pronunciations:
        return text
    characters = pronunciation_characters()
    result = list(text)
    for index, reading in pronunciations.items():
        if reading not in characters:
            raise UnsupportedPronunciation(reading)
        result[index] = characters[reading]
    return "".join(result)


def speech_sections(text, pauses):
    start = 0
    for end, pause_ms in (*pauses.items(), (len(text), 0)):
        yield text[start:end].strip(), pause_ms
        start = end


