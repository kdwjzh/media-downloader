"""Builds the command lines of yt-dlp, and of the FFmpeg run that writes a song's tags.
Every argument here is backed by docs/技術驗證.md, 1.1-技術驗證.md or 1.2-技術驗證.md."""

from pathlib import Path

from app.domain.engine import DownloadRequest
from app.domain.media import Format
from app.domain.tags import Tags
from app.infrastructure import binaries

# Prefixes of the lines we ask yt-dlp to print; parse.py reads them back.
NAME, SIZES, FILE, DL, PP = "MD-NAME ", "MD-SIZES ", "MD-FILE ", "MD-DL ", "MD-PP "
SONG = "MD-SONG "

# Titles longer than a path component can hold make the download fail (item 15).
TRIM = 100

# Measured in docs/技術驗證.md item 23.
# Lookup: an unresponsive network is reported after about 12 s (two requests of 5 s each).
LOOKUP_NETWORK = ["--socket-timeout", "5", "--extractor-retries", "0"]
# Download: yt-dlp goes through the retries twice, so this is 6 attempts. A drop that heals
# within about 35 s resumes by itself; with Wi-Fi really off it fails after about 40 s, and
# in the worst simulated case (connected, but nothing ever answers) after 110 s.
DOWNLOAD_NETWORK = [
    "--socket-timeout", "10", "--retries", "3", "--fragment-retries", "3",
    "--retry-sleep", "5", "--retry-sleep", "fragment:5",
]  # fmt: skip

_SQUARE_COVER = [
    "--embed-thumbnail",
    "--convert-thumbnails",
    "jpg",
    # yt-dlp splits this value like a shell: the double quotes keep the single quotes, which
    # ffmpeg needs so the commas are not read as filter separators (item 17).
    "--ppa",
    "ThumbnailsConvertor+ffmpeg_o:-vf \"crop='min(iw,ih)':'min(iw,ih)'\"",
]


def base() -> list[str]:
    return [
        str(binaries.yt_dlp()),
        "--ignore-config",
        "--encoding",  # without it the output is the system code page (cp950)
        "utf-8",
        "--color",
        "never",
        "--ffmpeg-location",
        str(binaries.ffmpeg().parent),
        "--js-runtimes",
        f"deno:{binaries.deno()}",  # must be absolute; a relative path is silently not found
    ]


def info(url: str) -> list[str]:
    # --no-playlist: a video inside a playlist is a single video. --flat-playlist: a pure
    # playlist URL lists its entries without looking each one up.
    return [*base(), *LOOKUP_NETWORK, "-J", "--flat-playlist", "--no-playlist", "--", url]


def format_selection(format: Format, quality: int) -> list[str]:
    if format is Format.MP3:
        return ["-f", "ba/b", "-x", "--audio-format", "mp3", "--audio-quality", f"{quality}K",
                *_SQUARE_COVER]  # fmt: skip
    if format is Format.M4A:
        # -x does nothing to an M4A; it converts when the video has no AAC audio (ADR 0027).
        # Not by number: 140 is e.g. 140-25 in a video with several languages.
        return ["-f", "ba[acodec^=mp4a]/ba/b", "-x", "--audio-format", "m4a", *_SQUARE_COVER]
    # res: is the short side, so vertical videos pick correctly (height<=N does not).
    return ["-S", f"res:{quality},vcodec:h264,acodec:m4a", "--merge-output-format", "mp4"]


def download(request: DownloadRequest, task_dir: Path) -> list[str]:
    return [
        *base(),
        *DOWNLOAD_NETWORK,
        *format_selection(request.format, request.quality),
        "--no-playlist",
        "-P",
        str(task_dir),  # everything happens in the task's own folder; files.place() moves it out
        "-o",
        "%(title)s.%(ext)s",
        "--windows-filenames",
        "--trim-filenames",
        str(TRIM),
        "--print",
        f"before_dl:{SONG}%(.{{title,channel,uploader,track,artist,artists,album,release_year}})j",
        "--print",
        f"before_dl:{NAME}%(filename)s",
        "--print",
        f"before_dl:{SIZES}%(requested_formats.:.{{format_id,filesize,filesize_approx}})j"
        " %(.{format_id,filesize,filesize_approx})j",
        "--print",
        f"after_move:{FILE}%(filepath)s",
        "--no-quiet",
        "--progress",
        "--newline",
        "--progress-template",
        f"download:{DL}%(info.{{format_id}})j"
        " %(progress.{status,downloaded_bytes,total_bytes,total_bytes_estimate,speed})j",
        "--progress-template",
        f"postprocess:{PP}%(progress.{{status,postprocessor}})j",
        "--",  # so a URL starting with - can never be read as an option
        request.url,
    ]


# What FFmpeg calls each format it writes tags into: to read it, and to write it.
_TAG_FORMATS = {
    Format.MP3: ("mp3", ["-id3v2_version", "3", "-write_id3v1", "0", "-f", "mp3"]),
    Format.M4A: ("mov", ["-movflags", "+faststart", "-f", "ipod"]),
}


def write_tags(source: Path, target: Path, tags: Tags, format: Format) -> list[str]:
    """Copies an MP3 or M4A with its cover and adds the tags that have a value (ADR 0024)."""
    reading, writing = _TAG_FORMATS[format]
    values = {"title": tags.title, "artist": tags.artist, "album": tags.album,
              "date": tags.year}  # fmt: skip
    return [
        str(binaries.ffmpeg()), "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        "-f", reading, "-i", str(source), "-map", "0", "-c", "copy",
        *(part for name, value in values.items() if value is not None
          for part in ("-metadata", f"{name}={value}")),
        *writing, str(target),
    ]  # fmt: skip


def version() -> list[str]:
    return [str(binaries.yt_dlp()), "--ignore-config", "--version"]


def update() -> list[str]:
    return [str(binaries.yt_dlp()), "--ignore-config", "--encoding", "utf-8", "--color", "never",
            "-U"]  # fmt: skip
