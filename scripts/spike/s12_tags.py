"""1.1a spike: which song fields yt-dlp gives, and two ways to write MP3 tags.

Starts yt-dlp and FFmpeg only through app.infrastructure.process (argument lists, Job Object).

  python scripts/spike/s12_tags.py search "<query>" [...]   list ids, titles, channels of a search
  python scripts/spike/s12_tags.py fields <id> [...]        lookup (-J, as the engine does),
                                                            print and keep the song fields
  python scripts/spike/s12_tags.py flat <playlist url>      song fields of --flat-playlist entries
"""

import json
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.infrastructure import process  # noqa: E402
from app.infrastructure.engines.ytdlp import args  # noqa: E402

OUT = Path(tempfile.gettempdir()) / "media-downloader-1.1a"
SONG = ["track", "artist", "artists", "album", "album_artist", "album_artists", "release_year",
        "release_date", "creator", "creators", "uploader", "channel", "track_number"]  # fmt: skip
URL = "https://www.youtube.com/watch?v="

if sys.stdout:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]


def search(queries: list[str]) -> None:
    for q in queries:
        code, out, err = process.run(
            [*args.base(), *args.LOOKUP_NETWORK, "-J", "--flat-playlist", "--", f"ytsearch10:{q}"],
            timeout=60,
        )
        print(f"## {q}")
        for e in json.loads(out).get("entries") or []:
            print(f"{e.get('id')}\t{e.get('channel')}\t{e.get('title')}")


def lookup(video_id: str) -> dict:
    code, out, err = process.run(args.info(URL + video_id), timeout=90)
    if code != 0:
        return {"id": video_id, "error": err.strip().splitlines()[-1:]}
    data = json.loads(out)
    row = {"id": video_id, "title": data.get("title"), "provided": "Provided to YouTube by"
           in (data.get("description") or "")[:80]}  # fmt: skip
    row.update({k: data[k] for k in SONG if data.get(k) is not None})
    return row


def fields(ids: list[str]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(4) as pool:  # spike only; the app itself never uses a pool
        rows = list(pool.map(lookup, ids))
    path = OUT / "fields.jsonl"
    with path.open("a", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(json.dumps(row, ensure_ascii=False))


def flat(url: str) -> None:
    code, out, err = process.run(args.info(url), timeout=120)
    entries = json.loads(out).get("entries") or []
    keys = sorted({k for e in entries for k in e})
    print("keys of flat entries:", keys)
    print("song fields present:", sorted(set(keys) & set(SONG)))


# ---- writing tags: A = yt-dlp --embed-metadata with meta_ overrides, B = FFmpeg afterwards ----

TAGS = "MD-TAGS "  # before_dl print of the song fields, in the same run as the download
CLEARED = ["genre", "comment", "purl", "description", "synopsis"]


def template_text(text: str) -> str:
    """A user's text as the FROM of --parse-metadata, which is an output template.

    shortcut: only what the docs and metadataparser.py say needs escaping (% and :); the
    'special' run checks whether that is enough.
    """
    return text.replace("%", "%%").replace(":", "\\:")


def writer_a(tags: dict[str, str]) -> list[str]:
    opts = ["--embed-metadata"]
    for key, value in tags.items():
        opts += ["--parse-metadata", f"{template_text(value)}:%(meta_{key})s"]
    for key in CLEARED:
        opts += ["--parse-metadata", f":(?P<meta_{key}>)"]  # the README's way to set nothing
    return opts


def download_args(url: str, task_dir: Path, extra: list[str]) -> list[str]:
    from app.domain.engine import DownloadRequest
    from app.domain.media import Format

    request = DownloadRequest("spike", url, Format.MP3, 192, str(task_dir))
    full = args.download(request, task_dir)
    tags_print = ["--print", f"before_dl:{TAGS}%(.{{track,artist,artists,album,release_year,"
                  "release_date,creator,uploader,channel,title})j"]  # fmt: skip
    cut = full.index("--")
    return [*full[:cut], *tags_print, *extra, *full[cut:]]


def run_download(argv: list[str]) -> tuple[int, list[tuple[float, str]], float]:
    import time

    started = time.monotonic()
    job = process.JobProcess(argv, merge_stderr=True)
    lines = []
    try:
        assert job.popen.stdout
        for line in job.popen.stdout:
            lines.append((time.monotonic() - started, line.rstrip("\r\n")))
        code = job.popen.wait()
    finally:
        job.kill()
        job.close()
    return code, lines, time.monotonic() - started


def ffmpeg_tags(src: Path, dst: Path, tags: dict[str, str]) -> list[str]:
    from app.infrastructure import binaries

    meta = []
    for key, value in tags.items():
        meta += ["-metadata", f"{'date' if key == 'date' else key}={value}"]
    return [str(binaries.ffmpeg()), "-hide_banner", "-nostdin", "-y", "-i", str(src),
            "-map", "0", "-c", "copy", "-id3v2_version", "3", *meta,
            "-f", "mp3", str(dst)]  # fmt: skip


def writer_b(mp3: Path, tags: dict[str, str]) -> tuple[int, str, float]:
    """Writes into a new file next to it and replaces the original only on success."""
    import os
    import time

    tmp = mp3.with_name(mp3.stem + ".tags.tmp")
    started = time.monotonic()
    code, out, err = process.run(ffmpeg_tags(mp3, tmp, tags), timeout=60)
    took = time.monotonic() - started
    if code == 0:
        os.replace(tmp, mp3)
    else:
        tmp.unlink(missing_ok=True)
    return code, err, took


def read_id3(path: Path) -> dict:
    """Just enough of ID3v2.3/2.4 to report version, frames and text encodings (no mutagen)."""
    data = path.read_bytes()
    result: dict = {"id3v1": data[-128:-125] == b"TAG", "frames": []}
    if data[:3] != b"ID3":
        return result
    version = data[3]
    result["version"] = f"2.{version}"

    def syncsafe(b: bytes) -> int:
        return (b[0] << 21) | (b[1] << 14) | (b[2] << 7) | b[3]

    end, pos = 10 + syncsafe(data[6:10]), 10
    names = {0: "latin1", 1: "utf16", 2: "utf16be", 3: "utf8"}
    codecs = {0: "latin-1", 1: "utf-16", 2: "utf-16-be", 3: "utf-8"}
    while pos + 10 <= end and data[pos] != 0:
        fid = data[pos : pos + 4].decode("latin-1")
        raw = data[pos + 4 : pos + 8]
        size = syncsafe(raw) if version == 4 else int.from_bytes(raw, "big")
        body = data[pos + 10 : pos + 10 + size]
        pos += 10 + size
        if fid == "APIC":
            mime_end = body.index(b"\0", 1)
            result["frames"].append({"id": fid, "mime": body[1:mime_end].decode(),
                                     "type": body[mime_end + 1], "bytes": size})  # fmt: skip
        elif fid.startswith("T") or fid == "COMM":
            enc = body[0]
            text = body[1:].decode(codecs.get(enc, "latin-1"), errors="replace").rstrip("\0")
            result["frames"].append({"id": fid, "enc": names.get(enc), "text": text})
        else:
            result["frames"].append({"id": fid, "bytes": size})
    if result["id3v1"]:
        result["id3v1_title"] = data[-125:-95].rstrip(b"\0").decode("latin-1")
    return result


def events(lines: list[tuple[float, str]]) -> list[str]:
    from app.infrastructure.engines.ytdlp.parse import DownloadOutput

    out = DownloadOutput()
    seen = []
    for _, line in lines:
        event = out.feed(line)
        if event is not None and type(event).__name__ != "FileProgress":
            seen.append(type(event).__name__)
    return seen


def pp_times(lines: list[tuple[float, str]]) -> dict[str, float]:
    starts, took = {}, {}
    for t, line in lines:
        if line.startswith(args.PP):
            s = json.loads(line[len(args.PP) :])
            if s.get("status") == "started":
                starts[s["postprocessor"]] = t
            elif s.get("status") == "finished" and s["postprocessor"] in starts:
                took[s["postprocessor"]] = round(t - starts[s["postprocessor"]], 2)
    return took


def write(cases: list[tuple[str, str, dict[str, str]]], out_dir: Path) -> None:
    """Each case: (name, video id, tags). Produces A-<name>.mp3 and B-<name>.mp3."""
    import shutil

    out_dir.mkdir(parents=True, exist_ok=True)
    report = []
    for name, video_id, tags in cases:
        for way in ("A", "B"):
            task = OUT / f"task-{way}-{name}"
            shutil.rmtree(task, ignore_errors=True)
            task.mkdir(parents=True)
            extra = writer_a(tags) if way == "A" else []
            code, lines, took = run_download(download_args(URL + video_id, task, extra))
            row: dict = {"case": name, "way": way, "exit": code, "seconds": round(took, 1),
                         "pp": pp_times(lines), "events": events(lines)}  # fmt: skip
            row["song_fields"] = next((ln[len(TAGS):] for _, ln in lines if ln.startswith(TAGS)),
                                      None)  # fmt: skip
            mp3s = list(task.glob("*.mp3"))
            if code != 0 or not mp3s:
                row["tail"] = [ln for _, ln in lines[-6:]]
                row["left_in_task_dir"] = sorted(p.name for p in task.iterdir())
                report.append(row)
                print(json.dumps(row, ensure_ascii=False))
                continue
            if way == "B":
                bcode, berr, btook = writer_b(mp3s[0], tags)
                row.update(ffmpeg_exit=bcode, ffmpeg_seconds=round(btook, 2))
                if bcode:
                    row["ffmpeg_err"] = berr.strip().splitlines()[-3:]
            row["left_in_task_dir"] = sorted(p.name for p in task.iterdir())
            target = out_dir / f"{way}-{name}.mp3"
            shutil.copyfile(mp3s[0], target)
            row["id3"] = read_id3(target)
            report.append(row)
            print(json.dumps(row, ensure_ascii=False))
    (out_dir / "report.jsonl").write_text(
        "\n".join(json.dumps(r, ensure_ascii=False) for r in report) + "\n", encoding="utf-8"
    )


CASES = [
    ("官方音源-不具名的花", "d49y7fqbpYU",
     {"title": "不具名的花", "artist": "告五人", "album": "我肯定在幾百年前就說過愛你",
      "date": "2019"}),
    ("中文MV-晴天", "DYptgVvkVLQ", {"title": "晴天", "artist": "周杰倫"}),
    ("英文MV-Shape of You", "JGwWNGJdvx8", {"title": "Shape of You", "artist": "Ed Sheeran"}),
    ("日文MV-群青", "Y4nEEZwckuU", {"title": "群青", "artist": "YOASOBI", "date": "2020"}),
]  # fmt: skip

LONG_TEXT = "很長的歌名" * 60  # 300 characters
SPECIAL = [
    ("特殊1-範本與跳脫", "jNQXAC9IVRw",
     {"title": '100%(title)s %% 100% "雙引號" \'單引號\' C:\\Users\\a\\b \\n 結尾\\',
      "artist": "A:B: %(uploader)s"}),
    ("特殊2-換行emoji長字串", "jNQXAC9IVRw",
     {"title": "第一行\n第二行 😀🎵", "artist": "Perfect", "album": LONG_TEXT}),
]  # fmt: skip


def failures(out_dir: Path) -> None:
    """A: --embed-metadata alone (what it writes by default) and a Metadata step that fails.
    B: FFmpeg failing on a file that is not an MP3."""
    import shutil

    from app.infrastructure.engines.ytdlp.errors import classify

    out_dir.mkdir(parents=True, exist_ok=True)
    zoo = URL + "jNQXAC9IVRw"
    for name, extra in [
        ("A-對照-只加embed-metadata", ["--embed-metadata"]),
        (
            "A-失敗-Metadata出錯",
            [*writer_a({"title": "x y"}), "--ppa", "Metadata+ffmpeg_o:-bogus 1"],
        ),
    ]:
        task = OUT / f"task-{name}"
        shutil.rmtree(task, ignore_errors=True)
        task.mkdir(parents=True)
        code, lines, took = run_download(download_args(zoo, task, extra))
        row = {"case": name, "exit": code, "seconds": round(took, 1), "events": events(lines),
               "left_in_task_dir": sorted(p.name for p in task.iterdir())}  # fmt: skip
        if code:
            text = "\n".join(ln for _, ln in lines)
            row["error_code"] = classify(text).code.value
            row["tail"] = [ln for _, ln in lines if "ERROR" in ln][-2:]
        mp3s = list(task.glob("*.mp3"))
        if mp3s:
            shutil.copyfile(mp3s[0], out_dir / f"{name}.mp3")
            row["id3"] = read_id3(mp3s[0])
        print(json.dumps(row, ensure_ascii=False))

    task = OUT / "task-B-失敗"
    shutil.rmtree(task, ignore_errors=True)
    task.mkdir(parents=True)
    bad = task / "不是mp3.mp3"
    bad.write_bytes(b"not an mp3 at all" * 100)
    code, err, took = writer_b(bad, {"title": "x"})
    print(json.dumps({"case": "B-失敗-不是MP3", "ffmpeg_exit": code,
                      "err": err.strip().splitlines()[-2:],
                      "original_unchanged": bad.read_bytes() == b"not an mp3 at all" * 100,
                      "left_in_task_dir": sorted(p.name for p in task.iterdir())},
                     ensure_ascii=False))  # fmt: skip


if __name__ == "__main__":
    cmd, rest = sys.argv[1], sys.argv[2:]
    commands = {
        "search": search,
        "fields": fields,
        "flat": lambda r: flat(r[0]),
        "write": lambda r: write(CASES, Path(r[0])),
        "special": lambda r: write(SPECIAL, Path(r[0])),
        "failures": lambda r: failures(Path(r[0])),
        "id3": lambda r: print(json.dumps(read_id3(Path(r[0])), ensure_ascii=False, indent=1)),
    }
    commands[cmd](rest)
