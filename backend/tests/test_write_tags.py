"""YtDlpEngine writing MP3 tags with the real FFmpeg. yt-dlp is replaced by a stand-in that
"downloads" an MP3 made here; no network.

Never skipped: without FFmpeg these fail, so CI cannot pass without having run them. What was
written is read back by the small ID3 reader below, not by FFmpeg: a mistake FFmpeg makes both
ways would not show."""

import threading
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest

from app.domain.engine import DownloadCancelled, DownloadRequest, DownloadResult
from app.domain.media import Format
from app.domain.tags import Tags
from app.infrastructure import binaries
from app.infrastructure.engines.ytdlp import args
from app.infrastructure.engines.ytdlp import engine as engine_module
from app.infrastructure.engines.ytdlp.engine import YtDlpEngine
from app.infrastructure.process import JobProcess, run

WAIT = 20
NAME = "機密歌名"  # the file name, so the video title: must never reach the log
RECORDED = Path(__file__).parent / "fixtures/ytdlp/download/mp3_song_data.txt"
SONG_LINE = next(
    line
    for line in RECORDED.read_text(encoding="utf-8").splitlines()
    if line.startswith(args.SONG)
)
INFERRED = Tags("不具名的花", "告五人", "我肯定在幾百年前就說過愛你", 2019)


@dataclass
class Id3:
    version: int
    texts: dict[str, str]
    utf16: set[str]
    cover: bytes
    has_v1: bool


def read_id3(path: Path) -> Id3:
    """Just enough of ID3v2.3 for the files made here."""
    data = path.read_bytes()
    assert data[:3] == b"ID3"
    end = 10 + sum(byte << shift for byte, shift in zip(data[6:10], (21, 14, 7, 0), strict=True))
    found = Id3(data[3], {}, set(), b"", data[-128:-125] == b"TAG")
    at = 10
    while at < end and data[at]:
        name, size = data[at : at + 4].decode(), int.from_bytes(data[at + 4 : at + 8], "big")
        body = data[at + 10 : at + 10 + size]
        if name[0] == "T":
            if body[0] == 1:
                found.utf16.add(name)
            found.texts[name] = body[1:].decode(("latin-1", "utf-16")[body[0]]).rstrip("\0")
        elif name == "APIC":
            found.cover = body[body.index(b"\xff\xd8") :]
        at += 10 + size
    return found


@pytest.fixture(scope="module")
def song(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """One second of sound with a cover, as yt-dlp leaves it."""
    ffmpeg = binaries.ffmpeg()
    assert ffmpeg.is_file(), "FFmpeg is not in bin/: run python scripts/fetch_binaries.py"
    path = tmp_path_factory.mktemp("song") / "song.mp3"
    code, _, err = run(
        [str(ffmpeg), "-v", "error", "-f", "lavfi", "-i", "sine=duration=1",
         "-f", "lavfi", "-i", "color=red:size=64x64", "-map", "0", "-map", "1", "-frames:v", "1",
         "-c:a", "libmp3lame", "-c:v", "mjpeg", "-disposition:v", "attached_pic",
         "-id3v2_version", "3", str(path)],
        WAIT,
    )  # fmt: skip
    assert code == 0, err
    return path


Download = Callable[..., DownloadResult]


@pytest.fixture
def engine() -> YtDlpEngine:
    return YtDlpEngine()


@pytest.fixture
def download(
    engine: YtDlpEngine, song: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Download:
    """Downloads into tmp_path. content: what yt-dlp "downloaded"; line: its song data."""

    def go(
        tags: Tags | None = None,
        content: bytes | None = None,
        line: str = SONG_LINE,
        format: Format = Format.MP3,
    ) -> DownloadResult:
        class YtDlp:
            def __init__(self, command: list[str], merge_stderr: bool = False) -> None:
                file = Path(command[command.index("-P") + 1]) / f"{NAME}.{format}"
                file.write_bytes(song.read_bytes() if content is None else content)
                self.popen = self
                self.stdout = iter(
                    [line, f"{args.NAME}{file.with_suffix('.webm')}", f"{args.FILE}{file}"]
                )

            def wait(self) -> int:
                return 0

            def kill(self) -> None: ...

            def close(self) -> None: ...

        # Only yt-dlp: run() has its own reference to the real JobProcess.
        monkeypatch.setattr(engine_module, "JobProcess", YtDlp)
        quality = 320 if format is Format.MP3 else 720
        url = "https://www.youtube.com/watch?v=d49y7fqbpYU"
        request = DownloadRequest("t1", url, format, quality, str(tmp_path), tags=tags)
        return engine.download(request, lambda event: None)

    return go


def endless(monkeypatch: pytest.MonkeyPatch) -> None:
    """Makes FFmpeg read the song over and over, so it is certainly still running."""
    real = args.write_tags

    def command(source: Path, target: Path, tags: Tags) -> list[str]:
        return [part for p in real(source, target, tags)
                for part in (("-stream_loop", "-1", p) if p == "-i" else (p,))]  # fmt: skip

    monkeypatch.setattr(args, "write_tags", command)


@pytest.mark.parametrize(
    "tags",
    [
        Tags("晴天", "周杰倫", "葉惠美", 2003),
        Tags("夜に駆ける", "ヨルシカ", "だから僕は音楽を辞めた", 2019),
        Tags("봄날", "방탄소년단", "윙즈", 2017),
        Tags("👩‍🎤🎵 ☕️", "😀", "é ß — “”"),
        Tags("-y", "=a=b;#", 'C:\\x "q" \'q\' %(title)s \\', 1999),
    ],
    ids=["chinese", "japanese", "korean", "emoji", "special"],
)
def test_tags_are_written_as_they_are_and_the_cover_stays(
    download: Download, song: Path, tmp_path: Path, tags: Tags
) -> None:
    result = download(tags)
    assert result.tags == tags
    assert [p.name for p in tmp_path.iterdir()] == [f"{NAME}.mp3"]
    written, before = read_id3(Path(result.file_path)), read_id3(song)
    expected = {"TIT2": tags.title, "TPE1": tags.artist, "TALB": tags.album}
    if tags.year:
        expected["TYER"] = str(tags.year)
    assert {k: v for k, v in written.texts.items() if k != "TSSE"} == expected
    assert written.version == 3 and not written.has_v1
    assert written.utf16 == {k for k, v in expected.items() if v and not v.isascii()}
    assert before.cover and written.cover == before.cover
    assert result.size_bytes == Path(result.file_path).stat().st_size  # of the tagged file


def test_without_given_tags_they_come_from_the_song_data(download: Download) -> None:
    result = download()
    assert result.tags == INFERRED
    texts = read_id3(Path(result.file_path)).texts
    assert (texts["TIT2"], texts["TPE1"], texts["TYER"]) == ("不具名的花", "告五人", "2019")


def test_given_tags_are_not_filled_up_from_the_song_data(download: Download) -> None:
    result = download(Tags("只有歌名"))
    assert set(read_id3(Path(result.file_path)).texts) == {"TIT2", "TSSE"}


@pytest.mark.parametrize(
    ("tags", "line"), [(Tags(), SONG_LINE), (None, "nothing"), (None, f"{args.SONG}{{broken")]
)
def test_with_nothing_to_write_the_file_is_not_touched(
    download: Download, song: Path, tags: Tags | None, line: str
) -> None:
    result = download(tags, line=line)
    assert result.tags == tags
    assert Path(result.file_path).read_bytes() == song.read_bytes()


def test_an_mp4_gets_no_tags(download: Download) -> None:
    result = download(Tags("歌"), content=b"video", format=Format.MP4)
    assert result.tags is None
    assert Path(result.file_path).read_bytes() == b"video"


@pytest.mark.parametrize("why", ["not an mp3", "too long", "timeout", "cannot replace"])
def test_when_writing_fails_the_song_is_delivered_without_tags(
    download: Download,
    song: Path,
    tmp_path: Path,
    why: str,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    content = b"not an mp3" * 500 if why == "not an mp3" else song.read_bytes()
    tags = Tags("長" * 40000 if why == "too long" else "秘密")  # Windows refuses the command line
    if why == "timeout":
        endless(monkeypatch)
        monkeypatch.setattr(engine_module, "TAGS_TIMEOUT", 0.5)
    if why == "cannot replace":

        def denied(source: Path, target: Path) -> None:
            raise PermissionError(13, "Access is denied", str(source), 5, str(target))

        monkeypatch.setattr("app.infrastructure.engines.ytdlp.engine.os.replace", denied)
    result = download(tags, content=content)
    assert result.tags == tags  # what "download again" tries once more
    assert [p.name for p in tmp_path.iterdir()] == [f"{NAME}.mp3"]
    assert Path(result.file_path).read_bytes() == content
    assert "task t1: tags not written" in caplog.text
    for private in (NAME, str(tmp_path), "秘密", "長"):
        assert private not in caplog.text


def test_cancel_while_ffmpeg_runs_stops_it_and_leaves_nothing(
    engine: YtDlpEngine, download: Download, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    endless(monkeypatch)
    running = threading.Event()
    processes: list[JobProcess] = []
    register = engine._register

    def registered(task_id: str, process: JobProcess) -> None:
        register(task_id, process)
        processes.append(process)
        if isinstance(process, JobProcess):  # FFmpeg; yt-dlp is the stand-in
            running.set()

    monkeypatch.setattr(engine, "_register", registered)
    outcome: list[object] = []

    def work() -> None:
        try:
            outcome.append(download(Tags("歌")))
        except Exception as error:
            outcome.append(error)

    thread = threading.Thread(target=work, daemon=True)
    thread.start()
    assert running.wait(WAIT)
    engine.cancel("t1")
    thread.join(WAIT)
    assert not thread.is_alive()
    assert [type(o) for o in outcome] == [DownloadCancelled]
    assert processes[-1].popen.poll() is not None
    assert list(tmp_path.iterdir()) == []


def test_cancel_between_yt_dlp_and_ffmpeg_is_not_lost(
    engine: YtDlpEngine, download: Download, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    endless(monkeypatch)
    command = args.write_tags

    def cancelled_first(source: Path, target: Path, tags: Tags) -> list[str]:
        engine.cancel("t1")
        return command(source, target, tags)

    monkeypatch.setattr(args, "write_tags", cancelled_first)
    with pytest.raises(DownloadCancelled):
        download(Tags("歌"))
    assert list(tmp_path.iterdir()) == []
