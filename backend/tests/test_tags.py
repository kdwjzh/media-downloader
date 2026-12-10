"""The rules that work out the tags, against 110 real videos (songs.json) and the edge cases.
The rules and the author's decisions are in docs/1.1-計畫.md."""

import json
import time
from pathlib import Path
from typing import Any

import pytest

from app.domain.tags import MAX_TEXT, SongSource, Tags, from_user, infer, one_line

SONGS = json.loads(
    (Path(__file__).parent / "fixtures/ytdlp/songs.json").read_text(encoding="utf-8")
)
# "Song - artist" where nothing (not even the channel) tells the order. The expected value is
# the right answer, so it stays; the rule reads them as "artist - song".
REVERSED = {
    "L95MSV_wzLc", "CEbB9kdu8ng", "uPEW0H0J-YQ", "Oyw1Eo21q5k", "9udS0mpi1L4", "tXzg2ZA-9Us",
    "JpB0UtlKG2Y", "kwwdY1bp-Ck", "CLD5aG3PHNg", "z7GCiVTlv04", "IenOy3g4vWY", "HE9DJZAJaPg",
    "gvqT2Rft9dk", "xediHi1w1f4", "ClkOh5H7UIM",
}  # fmt: skip
_REVERSED = pytest.mark.xfail(
    strict=True, raises=AssertionError, reason="'song - artist': the rule reads 'artist - song'"
)


def source(fields: dict[str, Any]) -> SongSource:
    return SongSource(
        video_title=fields["title"],
        channel=fields.get("channel"),
        song_title=fields.get("track"),
        artists=tuple(fields.get("artists", ())),
        album=fields.get("album"),
        year=fields.get("release_year"),
    )


@pytest.mark.parametrize(
    "song",
    [
        pytest.param(s, id=s["id"], marks=_REVERSED if s["id"] in REVERSED else ())
        for s in SONGS
    ],
)
def test_real_videos(song: dict[str, Any]) -> None:
    assert infer(source(song["ytdlp"])) == Tags(**song["expected"])


@pytest.mark.parametrize(
    ("video_title", "title", "artist"),
    [
        # Dashes: any kind with spaces; without spaces only next to a CJK character.
        ("Coldplay – Yellow", "Yellow", "Coldplay"),
        ("Coldplay — Yellow", "Yellow", "Coldplay"),
        ("周杰倫－晴天", "晴天", "周杰倫"),
        ("周杰倫—晴天 MV", "晴天", "周杰倫"),
        ("S.H.E-中國話", "中國話", "S.H.E"),
        ("A-Lin - 無人知曉", "無人知曉", "A-Lin"),
        ("Spider-Man K-POP mix", "Spider-Man K-POP mix", "Channel"),
        ("Duet (A - B) - Song", "Song", "Duet (A - B)"),
        ("Coldplay - Yellow - (Official Video)", "Yellow", "Coldplay"),
        ("Coldplay -", "Coldplay", "Channel"),
        # Full width, half width and mixed brackets; the text itself keeps its width.
        ("周興哲 - 你，好不好？（Official Video）", "你，好不好？", "周興哲"),
        ("周興哲 - 你，好不好？（電影《某片》主題曲)", "你，好不好？", "周興哲"),
        ("周杰倫　-　晴天", "晴天", "周杰倫"),
        # 'Official' alone is never noise.
        ("Official髭男dism", "Official髭男dism", "Channel"),
        ("Official髭男dism「Pretender」Official Video", "Pretender", "Official髭男dism"),
        ("Someone - Song (Unofficial Video)", "Song (Unofficial Video)", "Someone"),
        # The noise words in either script; the values are not converted.
        ("周杰伦 - 晴天 (歌詞版)", "晴天", "周杰伦"),
        ("周杰伦 - 晴天 (电影《某片》主题曲)", "晴天", "周杰伦"),
        ("【高音质】周杰伦-晴天", "晴天", "周杰伦"),
        ("阿肆 - 喜歡【动态歌词Lyrics】", "喜歡", "阿肆"),
        # Guests.
        ("周杰倫【晴天】(ft. 甲, 乙)", "晴天", "周杰倫, 甲, 乙"),
        ("周杰倫 - 晴天（feat. 甲）", "晴天", "周杰倫, 甲"),
        ("晴天 (feat. 甲)", "晴天", "Channel, 甲"),
        # Apostrophes are not quotes around a title.
        ("Rock 'n' Roll", "Rock 'n' Roll", "Channel"),
        ("Michael Jackson - Don't Stop 'Til You Get Enough", "Don't Stop 'Til You Get Enough",
         "Michael Jackson"),
        # Double quotes: a blank before them, and nothing but noise or a dash after them.
        ('TWICE "LIKEY" MV', "LIKEY", "TWICE"),
        ('12" Remix of "Yellow" by me', '12" Remix of "Yellow" by me', "Channel"),
        # A version after the noise moves into the title only from behind quotes.
        ("EXO-K 'History' M/V (Korean Ver.)", "History (Korean Ver.)", "EXO-K"),
        ('TWICE "LIKEY" MV (Korean Ver.)', "LIKEY (Korean Ver.)", "TWICE"),
        ("IU 'Palette' MV (Teaser)", "IU 'Palette' MV (Teaser)", "Channel"),
        # The whole title keeps what is after a bar; brackets without spaces hold no title.
        ("晴天｜吉他教學", "晴天｜吉他教學", "Channel"),
        ("晴天｜Official MV", "晴天", "Channel"),
        ("晴天 | (Official Video) |", "晴天", "Channel"),
        ("Me at the zoo [HD]", "Me at the zoo [HD]", "Channel"),
        # Invisible characters and line breaks.
        ("周杰倫\u202d - \u202c晴\u200b天", "晴天", "周杰倫"),
        ("周杰倫 - 晴天\r\n第二行", "晴天 第二行", "周杰倫"),
        # Nothing but noise: the title as it is. No title: none.
        ("[MV]", "[MV]", "Channel"),
        ("Official Music Video", "Official Music Video", "Channel"),
        ("", None, "Channel"),
        (" \u202d\n", None, "Channel"),
    ],
)  # fmt: skip
def test_video_titles(video_title: str, title: str | None, artist: str) -> None:
    assert infer(SongSource(video_title, "Channel")) == Tags(title, artist)


@pytest.mark.parametrize(
    ("video_title", "channel", "title", "artist"),
    [
        # After a dash, the channel's name (in any case or width) means "song - artist".
        ("Barsaat - Banjaare", "Banjaare", "Barsaat", "Banjaare"),
        ("Peli De Terror - Køddy G (VIDEO OFICIAL)", "KØDDY-G", "Peli De Terror",
         "Køddy G (VIDEO OFICIAL)"),
        ("晴天 - ＪＡＹ ＣＨＯＵ", "Jay Chou官方頻道", "晴天", "ＪＡＹ ＣＨＯＵ"),
        ("SUPERHÉROE - Ian Lucas x Fede Vigevani", "Fede Vigevani", "SUPERHÉROE",
         "Ian Lucas x Fede Vigevani"),
        ("FILAM - DURYODHAN", "DURYODHAN 315", "FILAM", "DURYODHAN"),
        ("Perdóname - La Factoría ft. Eddy Lover", "La Factoría", "Perdóname",
         "La Factoría, Eddy Lover"),
        # Only the words before brackets or a bar count, and only after a dash.
        ("YOASOBI - 夜に駆ける (Yoru ni Kakeru)┃Cover by Raon Lee", "Raon",
         "夜に駆ける (Yoru ni Kakeru)┃Cover by Raon Lee", "YOASOBI"),
        ("Ed Sheeran - Perfect (Piano Solo Cover) - The Piano Guys", "The Piano Guys",
         "Perfect (Piano Solo Cover) - The Piano Guys", "Ed Sheeran"),
        ("Ed Sheeran - Perfect | The Piano Guys", "The Piano Guys", "Perfect", "Ed Sheeran"),
        ("アイドル【Covered by Kotoha】", "Kotoha", "Covered by Kotoha", "アイドル"),
        # Part of a word is not the name; a channel only in the artist part changes nothing.
        ("Dai Dai - Shakiras", "Shakira", "Shakiras", "Dai Dai"),
        ("Dua Lipa - Training Season", "Dua Lipa", "Training Season", "Dua Lipa"),
        ("Dua Lipa - Training Season", "", "Training Season", "Dua Lipa"),
        # " / " (either width, blanks around it) means "song / artist".
        ("マリーゴールド / あいみょん", "Channel", "マリーゴールド", "あいみょん"),
        ("マリーゴールド ／ あいみょん(cover) by 天月", "Channel", "マリーゴールド",
         "あいみょん(cover) by 天月"),
        ("【歌ってみた】マリーゴールド / あいみょん", "Channel", "マリーゴールド", "あいみょん"),
        ("YOASOBI - 夜に駆ける / THE HOME TAKE", "Channel", "夜に駆ける / THE HOME TAKE",
         "YOASOBI"),
        ("AC/DC - Thunderstruck", "Channel", "Thunderstruck", "AC/DC"),
        ("12/05晚間整點新聞", "Channel", "12/05晚間整點新聞", "Channel"),
    ],
)  # fmt: skip
def test_the_order_of_song_and_artist(
    video_title: str, channel: str, title: str, artist: str
) -> None:
    assert infer(SongSource(video_title, channel)) == Tags(title, artist)


@pytest.mark.parametrize(
    ("channel", "artist"),
    [
        ("陈佳 - Topic", "陈佳"),
        ("EdSheeranVEVO", "EdSheeran"),
        ("Ado Official", "Ado"),
        ("TAIKING Official Channel", "TAIKING"),
        ("孫淑媚官方頻道", "孫淑媚"),
        ("田馥甄官方專屬頻道", "田馥甄"),
        ("周杰伦官方频道", "周杰伦"),
        ("OFFICIAL HIGE DANDISM", "OFFICIAL HIGE DANDISM"),
        ("VEVO", "VEVO"),
        ("Two\nlines", "Two lines"),
        ("", None),
        (None, None),
    ],
)
def test_the_channel_is_the_artist_of_last_resort(channel: str | None, artist: str | None) -> None:
    assert infer(SongSource("晴天", channel)) == Tags("晴天", artist)


def test_a_concert_name_is_cut_only_after_a_word_of_the_channel_name() -> None:
    title = "【五月天人生無限公司演唱會-倔強】"
    assert infer(SongSource(title, "五月天 Mayday")) == Tags("倔強", "五月天")
    assert infer(SongSource(title, "Someone")) == Tags("倔強", "五月天人生無限公司演唱會")


def test_song_data_wins_over_the_video_title() -> None:
    song = SongSource("甲 - 乙", "丙", "歌\n名 (feat. 丁)", ("戊", " ", "己"), "專\n輯", 2004)
    assert infer(song) == Tags("歌 名 (feat. 丁)", "戊, 己", "專 輯", 2004)


@pytest.mark.parametrize(("song_title", "artists"), [("歌", ()), (None, ("戊",)), (" ", ("戊",))])
def test_half_the_song_data_is_not_used(song_title: str | None, artists: tuple[str, ...]) -> None:
    song = SongSource("甲 - 乙", "丙", song_title, artists, "專輯", 2004)
    assert infer(song) == Tags("乙", "甲")


def test_a_song_title_that_is_only_a_note_is_kept() -> None:
    assert infer(SongSource("", None, "(片尾曲)", ("甲",))) == Tags("(片尾曲)", "甲")


def test_a_long_row_of_dashes_does_not_hang() -> None:
    # Removing the dashes at the end one at a time took 16 s here; now it is milliseconds.
    started = time.perf_counter()
    infer(SongSource("- " * 600))
    assert time.perf_counter() - started < 5


def test_one_line() -> None:
    assert one_line(" 第一行\r\n第二行\t\x00三\u2028四 ") == "第一行 第二行 三 四"
    assert one_line("👩‍🎤 ☕️") == "👩‍🎤 ☕️"  # the joiners inside an emoji stay


def test_korean_in_separate_letters_becomes_whole_syllables() -> None:
    # Video 6F2CAjmm4J4 has its title's Hangul as separate letters (NFD).
    letters = "\u1106\u116e\u11ab\u1107\u1167\u11af"  # the two syllables as six letters
    whole = "\ubb38\ubcc4"
    title = f"{letters} (Moon Byul) 'Nice 2 meet U' Special Clip"
    assert infer(SongSource(title)).title == f"{whole} (Moon Byul) 'Nice 2 meet U' Special Clip"
    assert from_user({"artist": letters}).artist == whole


def test_tags_from_the_user_are_tidied() -> None:
    values = {"title": " 第一行\n第二行 ", "artist": " \u200b", "album": None, "year": 2019}
    assert from_user(values) == Tags("第一行 第二行", None, None, 2019)
    assert from_user({}) == Tags()
    assert from_user({"title": "歌" * MAX_TEXT}).title == "歌" * MAX_TEXT


@pytest.mark.parametrize(
    "values",
    [
        {"genre": "Pop"}, {"title": 1}, {"artist": ["a"]}, {"album": "歌" * (MAX_TEXT + 1)},
        {"year": "2019"}, {"year": True}, {"year": 2019.0}, {"year": 999}, {"year": 10000},
    ],
)  # fmt: skip
def test_tags_the_user_cannot_give(values: dict[str, object]) -> None:
    with pytest.raises((ValueError, TypeError)):
        from_user(values)
