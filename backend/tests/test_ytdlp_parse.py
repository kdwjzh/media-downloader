"""The engine's readers, fed with recorded yt-dlp output (tests/fixtures/ytdlp). No network."""

import json
from pathlib import Path

import pytest
from test_tags import REVERSED

from app.domain.engine import (
    ConnectionLost,
    EngineError,
    EngineEvent,
    FileProgress,
    FileSizes,
    PostProcessing,
)
from app.domain.errors import ErrorCode
from app.domain.media import QUALITIES, Format, FormatOption, MediaInfo, PlaylistInfo
from app.domain.progress import ProgressTracker
from app.domain.tags import SongSource, Tags, infer
from app.infrastructure.engines.ytdlp import args, parse
from app.infrastructure.engines.ytdlp.errors import classify, is_forbidden

FIXTURES = Path(__file__).parent / "fixtures" / "ytdlp"
SELECTED: dict[str, dict[str, str]] = json.loads((FIXTURES / "selected.json").read_text("utf-8"))


def read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def play(name: str) -> tuple[parse.DownloadOutput, list[EngineEvent]]:
    output = parse.DownloadOutput()
    lines = read(f"download/{name}.txt").splitlines(True)
    events = [event for line in lines if (event := output.feed(line))]
    return output, events


def kinds(events: list[EngineEvent]) -> list[type]:
    """Event types in order, with runs of the same type collapsed."""
    result: list[type] = []
    for event in events:
        if not result or result[-1] is not type(event):
            result.append(type(event))
    return result


def test_mp3_download_reports_sizes_then_progress_then_one_post_processing() -> None:
    output, events = play("mp3")
    # The cover is converted before the download; that must not count as post-processing.
    assert kinds(events) == [FileSizes, FileProgress, PostProcessing]
    assert events[0] == FileSizes((509908,))
    assert events[-2] == FileProgress(0, 1, 509908, 509908, events[-2].speed_bps)  # type: ignore[union-attr]
    assert output.name is not None and output.name.endswith("30秒搶先看！.webm")
    assert output.file is not None and output.file.endswith("30秒搶先看！.mp3")


@pytest.mark.parametrize(
    ("name", "size", "source"), [("m4a", 5492747, ".m4a"), ("m4a_reencoded", 252182, ".webm")]
)
def test_m4a_download_reports_the_same_events_as_mp3(name: str, size: int, source: str) -> None:
    output, events = play(name)
    assert kinds(events) == [FileSizes, FileProgress, PostProcessing]
    assert events.count(PostProcessing()) == 1
    assert events[0] == FileSizes((size,))
    assert output.name is not None and output.name.endswith(source)
    assert output.file is not None and output.file.endswith(".m4a")
    assert output.song is not None


def test_mp4_download_is_two_files_and_one_bar_from_0_to_100() -> None:
    output, events = play("mp4")
    assert kinds(events) == [FileSizes, FileProgress, PostProcessing]
    assert events[0] == FileSizes((19428926, 682151))
    progress = [e for e in events if isinstance(e, FileProgress)]
    assert [p.file_index for p in progress] == sorted(p.file_index for p in progress)
    assert {p.file_index for p in progress} == {0, 1} and {p.file_count for p in progress} == {2}
    # The same events through the domain's tracker: one bar that only goes up (old bug U3).
    tracker = ProgressTracker()
    tracker.expect(events[0].sizes)
    percents = [
        tracker.update(p.file_index, p.file_count, p.downloaded_bytes, p.total_bytes).percent
        for p in progress
    ]
    assert percents == sorted(percents) and percents[-1] == 100  # type: ignore[type-var]
    assert output.file is not None and output.file.endswith(".mp4")


def test_single_file_mp4_has_no_post_processing() -> None:
    _, events = play("mp4_single_file")
    assert kinds(events) == [FileSizes, FileProgress]
    assert {e.file_count for e in events if isinstance(e, FileProgress)} == {1}


def test_a_retry_that_works_reports_connection_lost_then_progress_again() -> None:
    _, events = play("retry_then_resume")
    assert kinds(events) == [FileSizes, FileProgress, ConnectionLost, FileProgress]
    assert [e for e in events if isinstance(e, ConnectionLost)] == [ConnectionLost(1)]


def test_retries_are_counted_here_because_yt_dlp_starts_over() -> None:
    output, events = play("retry_then_give_up")
    attempts = [e.attempt for e in events if isinstance(e, ConnectionLost)]
    assert "Retrying (1/3)" in read("download/retry_then_give_up.txt").split("Retrying (3/3)")[1]
    assert len(attempts) > 3 and attempts == list(range(1, len(attempts) + 1))
    assert output.file is None
    # The message is on the line after an empty "ERROR:".
    assert classify(output.other_text).code is ErrorCode.NETWORK


def test_a_403_comes_before_any_progress_line() -> None:
    # Recorded 2026-11-16: the cover was fetched and converted, then the file itself refused.
    output, events = play("http_403")
    assert events == [FileSizes((252182,))]
    assert not output.downloaded and output.file is None
    assert is_forbidden(output.other_text)
    assert classify(output.other_text).code is ErrorCode.UNKNOWN  # what a second 403 becomes


def test_only_a_403_error_counts_as_forbidden() -> None:
    assert is_forbidden(read("errors/http_403.txt"))
    assert not is_forbidden("WARNING: HTTP Error 403: Forbidden\nERROR: Private video")
    others = [p for p in (FIXTURES / "errors").glob("*.txt") if p.stem != "http_403"]
    assert not any(is_forbidden(p.read_text(encoding="utf-8")) for p in others)
    assert not is_forbidden(play("retry_then_give_up")[0].other_text)
    assert play("mp3")[0].downloaded and play("mp4")[0].downloaded


def test_the_song_data_of_a_download() -> None:
    output, events = play("mp3_song_data")
    assert kinds(events) == [FileSizes, FileProgress, PostProcessing]
    assert output.song == SongSource(
        "不具名的花", "告五人Accusefive", "不具名的花", ("告五人",),
        "我肯定在幾百年前就說過愛你", 2019,
    )  # fmt: skip
    output, events = play("mp3_year_only")  # a year of the video, but no song data
    assert kinds(events) == [FileSizes, FileProgress, PostProcessing]
    assert output.song == SongSource("YOASOBI「群青」Official Music Video", "YOASOBI", year=2020)
    assert infer(output.song) == Tags("群青", "YOASOBI")


@pytest.mark.parametrize("text", ["{", "", "[]", "null", "1"])
def test_song_data_that_cannot_be_read_does_not_stop_the_download(text: str) -> None:
    output = parse.DownloadOutput()
    assert output.feed(f"{args.SONG}{text}\n") is None
    assert output.song is None


def test_song_data_of_the_wrong_kind_is_left_out() -> None:
    odd = {"title": 1, "artists": "ab", "artist": "甲", "track": [], "release_year": "2019"}
    assert parse.song(odd) == SongSource("", artists=("甲",))
    # The channels that uploaded the video together are not the artists.
    assert parse.song({"title": "t", "creators": ["a", "b"], "creator": "a, b"}) == SongSource("t")


def test_a_lookup_suggests_the_same_tags_as_the_download() -> None:
    songs = json.loads((FIXTURES / "songs.json").read_text(encoding="utf-8"))
    for recorded in songs:
        info = parse.info("u", json.dumps(recorded["ytdlp"]))
        assert isinstance(info, MediaInfo)
        output = parse.DownloadOutput()
        output.feed(args.SONG + json.dumps(recorded["ytdlp"]))
        assert output.song is not None and info.tags == infer(output.song)
        if recorded["id"] not in REVERSED:  # the known wrong ones, see test_tags.py
            assert info.tags == Tags(**recorded["expected"])


def lookup(name: str) -> MediaInfo | PlaylistInfo:
    return parse.info("https://example.invalid/pasted", read(f"info/{name}.json"))


@pytest.mark.parametrize("name", ["wide", "vertical", "uhd", "old43"])
def test_mp4_options_match_what_yt_dlp_really_selects(name: str) -> None:
    info = lookup(name)
    assert isinstance(info, MediaInfo)
    truth = SELECTED[name]
    ladder = QUALITIES[Format.MP4]
    # A quality is worth offering only when yt-dlp would download something different for it.
    expected = [
        q for i, q in enumerate(ladder) if i == 0 or truth[str(q)] != truth[str(ladder[i - 1])]
    ]
    assert [o.quality for o in info.options if o.format is Format.MP4] == expected
    formats = json.loads(read(f"info/{name}.json"))["formats"]
    for quality in expected:
        picked = parse.pick_formats(formats, quality)
        assert picked is not None
        assert "+".join(f["format_id"] for f in picked if f) == truth[str(quality)], quality


def test_wide_video_info() -> None:
    info = lookup("wide")
    assert isinstance(info, MediaInfo)
    assert (info.url, info.title, info.channel, info.duration_sec, info.platform) == (
        "https://example.invalid/pasted",
        "公視新創電影《最後的詩句》30秒搶先看！",
        "公視戲劇 PTS Drama",
        42,
        "youtube",
    )
    assert info.thumb == "https://i.ytimg.com/vi/FtSUD4KDscE/maxresdefault.jpg"
    sizes = {(o.format, o.quality): o.size_bytes for o in info.options}
    assert [k for k in sizes if k[0] is Format.MP3] == [(Format.MP3, q) for q in (128, 192, 320)]
    assert sizes[(Format.MP3, 320)] == 320_000 // 8 * 42
    assert sizes[(Format.MP4, 1080)] == 19428926 + 682151


@pytest.mark.parametrize("name", ["wide", "vertical", "uhd", "old43"])
def test_m4a_is_one_option_with_the_size_of_the_original_audio(name: str) -> None:
    info = lookup(name)
    assert isinstance(info, MediaInfo)
    formats = json.loads(read(f"info/{name}.json"))["formats"]
    [size] = [f["filesize"] for f in formats if f["format_id"] == "140"]
    assert [o for o in info.options if o.format is Format.M4A] == [
        FormatOption(Format.M4A, 0, size)
    ]


def m4a_size(*formats: dict[str, object]) -> int | None:
    [option] = [o for o in parse.options({"formats": formats}) if o.format is Format.M4A]
    return option.size_bytes


def test_the_m4a_size_is_of_the_format_yt_dlp_picks() -> None:
    def audio(id: str, size: int, language: int, quality: float) -> dict[str, object]:
        return {"format_id": id, "acodec": "mp4a.40.2", "vcodec": "none", "filesize": size,
                "language_preference": language, "quality": quality}  # fmt: skip

    # Xj0Jtjg3lHQ, several languages: yt-dlp downloads 140-25.
    assert m4a_size(
        audio("139-25", 1, 10, 2), audio("140-drc", 2, 10, 2.5), audio("140-0", 3, -1, 3),
        audio("140-25", 4, 10, 3),
    ) == 4  # fmt: skip


def test_without_aac_audio_the_m4a_size_is_unknown() -> None:
    opus = {"format_id": "251", "acodec": "opus", "vcodec": "none", "filesize": 9}
    video = {"format_id": "18", "acodec": "mp4a.40.2", "vcodec": "avc1", "filesize": 9}
    assert m4a_size(opus, video) is None
    assert m4a_size() is None


def test_vertical_video_uses_the_short_side() -> None:
    info = lookup("vertical")
    assert isinstance(info, MediaInfo)
    assert max(o.quality for o in info.options if o.format is Format.MP4) == 1080  # 1080x1920


def test_playlist() -> None:
    info = lookup("playlist")
    assert isinstance(info, PlaylistInfo)
    assert info.title == "Top 100 Songs Global" and len(info.entries) == 99
    first = info.entries[0]
    assert first.available and first.title and first.duration_sec and first.channel
    assert first.url.startswith("https://www.youtube.com/watch?v=") and first.thumb


def test_private_playlist_entries_are_unavailable_and_carry_nothing_else() -> None:
    info = lookup("playlist_unavailable")
    assert isinstance(info, PlaylistInfo)
    gone = [e for e in info.entries if not e.available]
    assert len(info.entries) == 42 and len(gone) == 7
    assert all((e.title, e.duration_sec, e.channel, e.thumb) == (None,) * 4 and e.url for e in gone)


def test_live_stream_is_refused() -> None:
    with pytest.raises(EngineError) as error:
        lookup("live")
    assert error.value.code is ErrorCode.LIVE_NOT_SUPPORTED


def test_failed_lookup_output_is_unknown() -> None:
    with pytest.raises(EngineError) as error:
        parse.info("https://example.invalid/x", "null")
    assert error.value.code is ErrorCode.UNKNOWN


ERRORS = {
    "not_a_url": ErrorCode.INVALID_URL,
    "no_host": ErrorCode.INVALID_URL,
    "unsupported_site": ErrorCode.UNSUPPORTED_SITE,
    "not_found": ErrorCode.NOT_FOUND,
    "removed": ErrorCode.NOT_FOUND,
    "live_recording_gone": ErrorCode.NOT_FOUND,
    # A stream that has not started yet (2026-11-15): yt-dlp fails instead of answering.
    "live_upcoming": ErrorCode.LIVE_NOT_SUPPORTED,
    "private": ErrorCode.PRIVATE,
    "age_restricted": ErrorCode.AGE_RESTRICTED,
    "geo_blocked": ErrorCode.GEO_BLOCKED,
    # A real one (2026-11-15); the video id and the name of the level are masked.
    "members_only": ErrorCode.MEMBERS_ONLY,
    "playlist_not_found": ErrorCode.PLAYLIST_NOT_FOUND,
    "offline_lookup_proxy": ErrorCode.NETWORK,
    "offline_update_proxy": ErrorCode.NETWORK,
    # Wi-Fi really switched off (2026-11-14), as printed by scripts/manual/engine.py.
    "offline_lookup_real": ErrorCode.NETWORK,
    "offline_download_real": ErrorCode.NETWORK,
    "update_no_permission": ErrorCode.UNKNOWN,
    "http_403": ErrorCode.UNKNOWN,  # seen once while recording; the next try worked
}


def test_every_error_sample_has_an_expectation() -> None:
    assert {p.stem for p in (FIXTURES / "errors").glob("*.txt")} == set(ERRORS)


@pytest.mark.parametrize("name", ERRORS)
def test_error_samples_are_classified(name: str) -> None:
    text = read(f"errors/{name}.txt")
    error = classify(text)
    assert error.code is ERRORS[name]
    assert error.detail == text.strip()  # the raw text goes to the log file


def test_unmatched_text_is_unknown_and_keeps_the_original() -> None:
    text = "ERROR: something nobody has seen before"
    error = classify(text)
    assert (error.code, error.detail) == (ErrorCode.UNKNOWN, text)


def test_warnings_before_the_error_do_not_decide_the_code() -> None:
    text = "WARNING: skipped an entry: Private video\nERROR: something else broke"
    assert classify(text).code is ErrorCode.UNKNOWN


def test_update_result() -> None:
    assert parse.update_result(0, read("update_up_to_date.txt"), "") is False
    updated = "Updating to stable@2026.10.26 ...\nUpdated yt-dlp to stable@2026.10.26"
    assert parse.update_result(0, updated, "") is True
    with pytest.raises(EngineError) as error:
        parse.update_result(100, "", read("errors/update_no_permission.txt"))
    assert error.value.code is ErrorCode.UNKNOWN
    with pytest.raises(EngineError) as error:
        parse.update_result(100, "", read("errors/offline_update_proxy.txt"))
    assert error.value.code is ErrorCode.NETWORK
