"""Works out a song's tags (title, artist, album, year) from what the platform says about a video.
The rules and where each word comes from: docs/1.1-計畫.md section 5, docs/decisions/0025.

A word goes into the noise lists only when a real title in tests/fixtures/ytdlp/songs.json has it
(the traditional / simplified form of the same word is the one exception)."""

import re
import unicodedata
from collections.abc import Mapping
from dataclasses import dataclass

MAX_TEXT = 500  # of a tag the user typed; Windows limits a whole command line to 32,767


@dataclass(frozen=True)
class SongSource:
    video_title: str
    channel: str | None = None
    song_title: str | None = None
    artists: tuple[str, ...] = ()
    album: str | None = None
    year: int | None = None


@dataclass(frozen=True)
class Tags:
    title: str | None = None
    artist: str | None = None
    album: str | None = None
    year: int | None = None


# Zero-width space, marks that set the writing direction, BOM. Not U+200D: emoji need it.
_INVISIBLE = re.compile("[\u200b\u200e\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_BLANK = re.compile(r"[\s\x00-\x1f\x7f]+")

# "Official" alone is not noise: it is part of names such as Official髭男dism.
_VIDEO = (
    r"(?<![A-Za-z])(?:"
    r"Official (?:(?:Music |Lyric |Dance |4K )?Video|Audio|Visualizer|MV)"
    r"|Lyric Video|Music Video 4K|MV官方完整版|官方完整版 ?MV|M/?V"
    r")(?![A-Za-z])"
)
_WORK = "(?:主[題题]曲|片尾曲)"
_DASH = "[-‐‑–—―－]"
_CJK = "[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7a3]"  # kana, Chinese, Korean

# Brackets that may hold the song title: removed only when all of it is noise.
_NOISE_TAG = re.compile(
    rf"[\[［【(（] ?(?:{_VIDEO}|4K|ONE TAKE|高音[質质]|[動动][態态]歌[詞词]Lyrics) ?[\]］】)）]",
    re.I,
)
# Round brackets hold remarks: removed when there is noise anywhere inside.
_NOISE_REMARK = re.compile(
    rf"[(（][^()（）]*(?:{_VIDEO}|官方|歌[詞词]版|Cover by )[^()（）]*[)）]", re.I
)
_WORK_REMARK = re.compile(rf"[(（][^()（）]*{_WORK}[)）]")
_WORK_PART = re.compile(rf"(?:[電电]影)?《[^》]+》(?:[電电]影)?{_WORK}")
_NOISE_END = re.compile(rf"(?:[\s-]*{_VIDEO}|(?:\s+{_DASH}+)+|[\s|｜]+)$", re.I)
# 'title' MV (KOR Ver.): the version is part of the title, so it moves inside the quotes.
_VERSION_END = re.compile(rf"(['‘’\"”]) {_VIDEO} ([(（][^()（）]*Ver\.[)）])$", re.I)

_GUEST_REMARK = re.compile(r"[(（] ?(?:Prod\. ?& ?)?(?:ft|feat)\. ?([^()（）]+)[)）]", re.I)
_GUEST_END = re.compile(r"\s(?:ft|feat)\.\s*(.+)$", re.I)

_LEADING_TAGS = re.compile(rf"(?:[\[［【]([^\]］】]*)[\]］】]\s*)+(?:{_DASH}\s*)?")
_BAR = re.compile(r"[|｜]|//(?=\s|$)")
_BRACKETED = r"【([^】]+)】|《([^》]+)》|〈([^〉]+)〉|「([^」]+)」|『([^』]+)』|\[ ([^\]]+) \]"
# 曲名 / アーティスト: a slash with blanks around it, and the song comes first.
_SONG_FIRST = re.compile(r"\s[/／]\s")
# Either the title in brackets or quotes (a group matches), or a dash or slash (no group does). A
# dash without spaces counts only next to a CJK character, so A-Lin and K-POP stay whole.
_SEPARATOR = re.compile(
    rf"{_BRACKETED}|(?<=\s)(?:['‘](.+?)['‘’]|[\"“](.+?)[\"”])(?=$|\s*{_DASH})"
    rf"|\s{_DASH}+\s|\s_\s|(?<={_CJK}){_DASH}|{_DASH}(?={_CJK})|{_SONG_FIRST.pattern}"
)
# What a name is compared with: the words before any bracket or bar.
_BEFORE_BRACKETS = re.compile(r"[(（\[［【「『|｜]")
_CHANNEL_END = re.compile(
    r"(?:\s*-\s*Topic|\s*VEVO|\s+Official(?: Channel)?|\s*官方(?:[專专][屬属])?[頻频]道)$", re.I
)


def one_line(text: str) -> str:
    """The text without invisible characters, with line breaks and runs of blanks as one space.
    NFC: some titles come as decomposed letters (Hangul as separate jamo), which players and
    File Explorer may show apart."""
    return _BLANK.sub(" ", _INVISIBLE.sub("", unicodedata.normalize("NFC", text))).strip()


def from_user(values: Mapping[str, object]) -> Tags:
    """The tags the user confirmed, tidied. A field that is missing or blank has no value and
    is not written. Raises ValueError or TypeError for anything that is not such tags."""
    tags = Tags(**values)  # type: ignore[arg-type]  # an unknown name is a TypeError

    def tidy(text: object) -> str | None:
        if text is None:
            return None
        if not isinstance(text, str):
            raise TypeError("a tag is not text")
        text = one_line(text)
        if len(text) > MAX_TEXT:
            raise ValueError("a tag is too long")
        return text or None

    if tags.year is not None and (type(tags.year) is not int or not 1000 <= tags.year <= 9999):
        raise ValueError("not a year")
    return Tags(tidy(tags.title), tidy(tags.artist), tidy(tags.album), tags.year)


def infer(source: SongSource) -> Tags:
    """The song data when it has both a title and an artist, else the video title taken apart,
    with the channel as the artist of last resort. Album and year come only from song data:
    without it the platform's year is that of the video."""
    song_title = one_line(source.song_title or "")
    artists = [name for name in map(one_line, source.artists) if name]
    if song_title and artists:
        return Tags(
            title=one_line(_WORK_REMARK.sub(" ", song_title)) or song_title,
            artist=", ".join(artists),
            album=one_line(source.album or "") or None,
            year=source.year,
        )
    channel = one_line(source.channel or "")
    channel = _CHANNEL_END.sub("", channel) or channel
    title, artist, guests = _from_video_title(one_line(source.video_title), channel)
    names = [name for name in (artist or channel, *guests) if name]
    return Tags(title=title or None, artist=", ".join(names) or None)


def _from_video_title(video_title: str, channel: str) -> tuple[str, str | None, list[str]]:
    guests = [name.strip() for name in _GUEST_REMARK.findall(video_title)]
    text = video_title
    for noise in (_GUEST_REMARK, _NOISE_TAG, _WORK_REMARK, _NOISE_REMARK):
        text = noise.sub(" ", text)
    text = _VERSION_END.sub(r" \2\1", one_line(text))

    # 【tag】artist《title》: the first brackets are a label, unless only they can be split.
    tags = _LEADING_TAGS.match(text)
    if tags:
        found = _split(text[tags.end() :], channel) or _split(tags[1], channel)
    else:
        found = _split(text, channel)
    if not found:
        return _without_noise_end(text) or video_title, None, guests

    artist, title = found
    if guest := _GUEST_END.search(artist):
        artist = artist[: guest.start()]
        guests.append(guest[1])
    if guest := _GUEST_END.search(title):
        title = title[: guest.start()]
        guests.append(guest[1])
    if (inner := re.fullmatch(_BRACKETED, title)) and inner.lastindex:
        title = inner[inner.lastindex].strip()
    if "演唱會" in artist or "演唱会" in artist:
        # 周杰倫地表最強演唱會LIVE: only the channel's name tells where the artist's name ends.
        words = (word for word in channel.split() if len(word) > 1 and artist.startswith(word))
        artist = next(words, artist)
    return title, artist, guests


def _split(text: str, channel: str) -> tuple[str, str] | None:
    """Artist and title around the leftmost separator of the first part that is not noise.
    The part after a dash is the artist when it names the channel; after " / " it always is."""
    parts = (_without_noise_end(part.strip()) for part in _BAR.split(text))
    part = next((part for part in parts if part and not _WORK_PART.fullmatch(part)), "")
    for found in _SEPARATOR.finditer(part):
        artist = part[: found.start()].strip()
        title = (found[found.lastindex] if found.lastindex else part[found.end() :]).strip()
        inside_brackets = len(re.findall(r"[(（\[［]", artist)) != len(
            re.findall(r"[)）\]］]", artist)
        )
        if artist and title and not inside_brackets:
            if not found.lastindex and (
                _SONG_FIRST.fullmatch(found[0]) or _names_channel(title, channel)
            ):
                return title, artist
            return artist, title
    return None


def _names_channel(text: str, channel: str) -> bool:
    """Whether the words of text before any bracket hold the channel's name or begin it
    (DURYODHAN for DURYODHAN 315). Compared in any case or width; the values stay as they are."""
    words, name = _words(_BEFORE_BRACKETS.split(text, 1)[0]), _words(channel)
    if not words or not name:
        return False
    return name[: len(words)] == words or any(
        words[i : i + len(name)] == name for i in range(len(words) - len(name) + 1)
    )


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", unicodedata.normalize("NFKC", text).casefold())


def _without_noise_end(text: str) -> str:
    while (shorter := _NOISE_END.sub("", text).strip()) != text:
        text = shorter
    return text
