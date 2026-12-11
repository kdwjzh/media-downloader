"""Original audio (m4a): what YouTube offers, and what is inside a saved file
(docs/1.2-技術驗證.md). Starts programs only through app.infrastructure.process.

The comparison of m4a, opus and mp3 was done in 1.2c with more of this script; the commands
and results are in that document.

  python scripts/spike/s13_audio.py formats <id> [...]    the audio-only formats of each video
  python scripts/spike/s13_audio.py look <file> [...]     streams, MP4 tags and audio hashes
"""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.infrastructure import binaries, process  # noqa: E402
from app.infrastructure.engines.ytdlp import args  # noqa: E402

URL = "https://www.youtube.com/watch?v="
KEYS = ("format_id", "ext", "acodec", "abr", "filesize", "filesize_approx", "language")

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]


def lookup(video_id: str) -> dict:
    command = args.info(URL + video_id)
    # Two downloads of one lookup: what yt-dlp itself would pick for each kind.
    at = command.index("-J")
    command[at:at] = ["-f", "ba[acodec^=mp4a],ba[acodec=opus]"]
    code, out, err = process.run(command, timeout=120)
    if code != 0:
        return {"id": video_id, "error": err.strip()[-300:]}
    data = json.loads(out)
    return {
        **{k: data.get(k) for k in ("id", "title", "duration", "live_status")},
        "audio": [
            {k: f.get(k) for k in KEYS}
            for f in data["formats"]
            if (f.get("acodec") or "none") != "none" and (f.get("vcodec") or "none") == "none"
        ],
        "picked": [d["format_id"] for d in data.get("requested_downloads") or []],
    }


def formats(ids: list[str]) -> None:
    with ThreadPoolExecutor(4) as pool:  # spike only; the app itself never uses a pool
        print(json.dumps(list(pool.map(lookup, ids)), ensure_ascii=False, indent=1))


def mp4_tags(data: bytes) -> list[tuple[str, str]]:
    """The iTunes tags of an MP4, read without FFmpeg; a cover as its hash."""
    found: list[tuple[str, str]] = []

    def walk(at: int, end: int, inside: str) -> None:
        while at + 8 <= end:
            size = int.from_bytes(data[at : at + 4], "big")
            name = data[at + 4 : at + 8].decode("latin-1")
            if size < 8:
                return
            if name in ("moov", "udta", "ilst"):
                walk(at + 8, at + size, name)
            elif name == "meta":
                walk(at + 12, at + size, name)
            elif inside == "ilst":
                value = data[at + 24 : at + size]
                text = hashlib.md5(value).hexdigest() if name == "covr" else value.decode("utf-8", "replace")
                found.append((name, text))
            at += size

    walk(0, len(data), "")
    return found


def look(files: list[str]) -> None:
    for file in files:
        ffmpeg = [str(binaries.ffmpeg()), "-hide_banner", "-nostdin", "-i", file]
        _, _, about = process.run(ffmpeg, 60)
        print(file)
        print("\n".join(x for x in about.splitlines() if "Duration:" in x or "Stream #" in x))
        print(mp4_tags(Path(file).read_bytes()))
        # Equal packets: not re-encoded. Equal sound: it also plays the same.
        for what, codec in (("packets", "copy"), ("sound", "pcm_s16le")):
            _, out, _ = process.run(
                [*ffmpeg, "-map", "0:a", "-c:a", codec, "-f", "hash", "-hash", "md5", "-"], 600
            )
            print(what, out.strip())


if __name__ == "__main__":
    {"formats": formats, "look": look}[sys.argv[1]](sys.argv[2:])
