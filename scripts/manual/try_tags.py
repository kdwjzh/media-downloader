"""Asks for a video title and a channel name and prints the tags the rules work out.
No network, no files. It asks instead of taking arguments because titles are full of quotes
and bars, which the shell would read.

Run from the repository root:  python scripts/manual/try_tags.py

Official audio is different in the app: there YouTube gives the song data and the title is not
taken apart.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "backend"))

from app.domain.tags import SongSource, infer  # noqa: E402

if __name__ == "__main__":
    try:
        while title := input("影片標題（直接按 Enter 結束）：").strip():
            tags = infer(SongSource(title, input("頻道名：")))
            print(f"  歌名：{tags.title or '（空）'}\n  演出者：{tags.artist or '（空）'}\n")
    except (EOFError, KeyboardInterrupt):
        print()
