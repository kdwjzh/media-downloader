# yt-dlp samples

Real output of yt-dlp 2026.10.26, recorded with `scripts/spike/s11_record.py` (2026-11-14).
Compared with yt-dlp 2026.12.06 in 1.1e: the same output shapes, events and error classes, so they were not recorded again (`docs/1.1-技術驗證.md` section 13).

- Personal paths are replaced with `<TEMP>`, `<REPO>`, `<HOME>`.
- `info/*.json` keep only the fields the engine could read; the kept values are unchanged.
  Format URLs are dropped (they are signed for the recording machine's address).
- `download/*.txt` are stdout and stderr together, the way the engine reads them.
- `download/http_403.txt` was recorded on 2026-11-16 with `s11_record.py forbidden`: five downloads
  at a time until YouTube refused one (the 70th).
- `download/mp3_song_data.txt` (song data) and `download/mp3_year_only.txt` (a `release_year` but no
  song data) were recorded on 2026-12-08 with the `MD-SONG` line; the recordings before them don't have it.
- `download/m4a.txt` (the original audio, not re-encoded) and `download/m4a_reencoded.txt` (as if the
  video had no AAC audio) were recorded on 2026-12-11 with yt-dlp 2026.12.06: the MP3 arguments with
  the format selection of `docs/1.2-技術驗證.md` section 2. The app cannot download M4A yet.
- `selected.json` is what yt-dlp itself chose for every MP4 quality of the four sample videos.
- `errors/update_no_permission.txt` is the line recorded on 2026-11-12 (docs/技術驗證.md item 9).
- `songs.json` (54 on 2026-12-06, 17 more on 2026-12-08, 39 more on 2026-12-10, `scripts/spike/s12_tags.py fields`): the song fields of 110 public videos,
  as the engine's lookup (`-J`) returns them, with the MP3 tags expected for each
  (`expected`, following the decisions in docs/1.1-計畫.md). `provided_to_youtube` is whether the description starts with
  "Provided to YouTube by". Only the fields listed in the script are kept; values are unchanged
  (one title keeps its invisible U+202D and U+202C).
- `*_proxy.txt` and the `retry_*` downloads were produced with a local proxy.
  `errors/offline_*_real.txt` are from really switching Wi-Fi off (the engine's `detail` text).
