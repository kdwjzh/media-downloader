"""Records song samples for backend/tests/fixtures/ytdlp/songs.json (docs/1.1-技術驗證.md).

The comparison of the two ways to write MP3 tags (write, special, failures, id3, flat) was
removed after 1.1a; it is in the commit that added docs/1.1-技術驗證.md.
Starts yt-dlp only through app.infrastructure.process (argument lists, Job Object).

  python scripts/spike/s12_tags.py search "<query>" [...]   list ids, channels, titles of a search
  python scripts/spike/s12_tags.py fields <id> [...]        lookup (-J, as the engine does) and
                                                            print one songs.json entry per video;
                                                            fill in category and expected by hand
"""

import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.infrastructure import process  # noqa: E402
from app.infrastructure.engines.ytdlp import args  # noqa: E402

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
    with ThreadPoolExecutor(4) as pool:  # spike only; the app itself never uses a pool
        rows = list(pool.map(lookup, ids))
    for row in rows:
        if "error" in row:
            print(json.dumps(row, ensure_ascii=False))
            continue
        entry = {
            "id": row.pop("id"),
            "category": None,
            "provided_to_youtube": row.pop("provided"),
            "ytdlp": row,
            "expected": {"title": None, "artist": None, "album": None, "year": None},
        }
        print(json.dumps(entry, ensure_ascii=False, indent=1) + ",")


if __name__ == "__main__":
    cmd, rest = sys.argv[1], sys.argv[2:]
    {"search": search, "fields": fields}[cmd](rest)
