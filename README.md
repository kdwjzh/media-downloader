<!--
What this file is: the user guide of media-downloader: what it is, how to install, use and update it.
Update it when features or usage change; README.md and README.zh-TW.md match section by section, change them together.
Published on GitHub: yes.
-->

[English](README.md) | [繁體中文](README.zh-TW.md)

# Media Downloader

A Windows desktop app for downloading music (MP3 or M4A) and video (MP4) from YouTube. Paste many URLs or a whole playlist, and the download queue handles them one after another.

- Queue: many downloads at once, each with its own progress; cancel, retry, add again.
- Playlists and channels: list every video and tick the ones you want.
- MP3 at 128 / 192 / 320 kbps or M4A (the video's own audio, not converted), both with the cover embedded; MP4 in the qualities the video actually has.
- MP3 and M4A files get title and artist tags automatically, plus album and year when available; you can edit them before downloading.
- History of finished downloads; interface in English and Traditional Chinese, light or dark.

## Requirements

- Windows 10 or 11, 64-bit.
- Microsoft Edge WebView2 Runtime. Windows 11 has it; on an older Windows 10 the installer tells you if it's missing and where to get it.
- Only YouTube is supported and tested.

## Installing

1. Open the [Releases](https://github.com/kdwjzh/media-downloader/releases) page and download two files from the latest version:
   - `MediaDownloader-Setup-<version>.exe` (the installer)
   - `MediaDownloader-Setup-<version>.exe.sha256` (its checksum)
2. Check the installer wasn't damaged or changed (optional, recommended). In PowerShell, in the folder you downloaded to:

   ```powershell
   (Get-FileHash .\MediaDownloader-Setup-<version>.exe -Algorithm SHA256).Hash
   Get-Content .\MediaDownloader-Setup-<version>.exe.sha256
   ```

   The two long strings must be the same (the first is in capitals, which doesn't matter). On Linux or macOS: `sha256sum -c MediaDownloader-Setup-<version>.exe.sha256` (macOS: `shasum -a 256 -c …`) must print `OK`.
3. Run the installer. The installer isn't code-signed, so Windows may show a blue **Windows protected your PC** window. Choose **More info**, check that the app is `MediaDownloader-Setup-<version>.exe` (the publisher shows as **Unknown publisher**), then choose **Run anyway**.
4. Follow the installer. It installs for your user only and doesn't need administrator rights:
   - The app: `%LOCALAPPDATA%\Programs\Media Downloader`
   - yt-dlp, FFmpeg and Deno: `%LOCALAPPDATA%\media-downloader\bin`
5. Start **Media Downloader** from the Start menu.

## Using it

The navigation on the left has three screens: Downloads, History and Settings. Switching screens keeps the preview, ticked items and scroll position.

### Pasting a URL and the preview

1. Copy the URL of a YouTube video and press Ctrl+V anywhere in the window. You can also paste it into "Video or playlist URL" and choose "Look up" or press Enter.
2. The preview shows the thumbnail, title, channel and length. Choose the type (Audio or Video), then the format and quality from one list:
   - MP3: 128, 192 or 320 kbps. The thumbnail is square, and the file gets the cover embedded.
   - M4A: the video's own audio, kept as it is instead of being converted, so it has one quality only ("Original quality"). It is usually smaller than a 320 kbps MP3. Like an MP3, it gets the cover embedded and the song tags. If a video has no audio in that format, it is converted to M4A and the size shows "Size unknown".
   - MP4: only the qualities this video actually has. Above 1080p, and for some ultra-wide videos at 1080p, the video is VP9, which some players can't play.
   - The estimated size is shown below; "Size unknown" when there is no estimate.
3. Choose "Add to queue".

Format and quality remember what you used last. Switching to Video and back to Audio keeps the audio format you chose for that video. If you paste another URL while a preview hasn't been added yet: one already looked up is added with the format chosen at that moment, one still being looked up is added too and starts when found, and one that failed is simply replaced.

### Song tags (MP3 and M4A)

An MP3 or M4A gets the song's title and artist as tags, plus album and year when they are known. Music players show these instead of the file name.

- When YouTube provides the song's data (mostly official audio), the app uses it, including album and year. Otherwise it works out the title and artist from the video title, and uses the channel name when no artist can be found.
- The preview shows the title and artist the file will get. To change them, choose "Edit tags", make your changes and choose "Apply tags", then add it to the queue. "Use suggested tags" fills in the values the app worked out.
- To write no tags, choose "Clear fields", then "Apply tags". The cover stays.
- Only MP3 and M4A files get tags; MP4 files don't. Playlist items are tagged automatically and can't be edited one by one.
- File names are still the video title.

### Playlists

Paste the URL of a playlist or of a channel's videos page to get a list to tick:

- Everything is ticked at first; use "Select all" or tick rows one by one. Private or deleted videos show "Unavailable" and can't be ticked.
- The whole selection uses one type, format and quality. For MP4 the quality is an upper limit (e.g. "MP4 · Up to 1080p"): each video gets the highest quality it has, up to that limit.
- Choose "Add N to queue". "Cancel" or ✕ goes back to the main screen without touching the queue.
- Keyboard only: Tab into the list, arrow keys to move, Space to tick.
- Long lists take a while to look up (over ten seconds for thousands of videos); the wait shows how many seconds have passed.

### Queue

- Each item has its own progress and current stage (waiting, downloading, converting for MP3, processing for M4A, merging for MP4). Change the number of simultaneous downloads in Settings.
- Items in progress or waiting can be cancelled; cancelled ones can be added again; ones that failed because of the network or an unknown error can be retried.
- "Cancel all" asks first. Cancelled items have to be added again one by one.
- A finished item can "Open folder", which selects the file in File Explorer.
- ✕ and "Clear finished" only take items off the queue; they never delete files.
- A failure says why and what to do next (e.g. private video, region restriction, no connection). Unknown errors have "Open log file", where the details are.
- Closing the window with unfinished items asks first; once you confirm, items in progress or waiting stop and the queue isn't kept.

### History

Every finished download is listed here, newest first:

- "Download again" adds it to the queue with the same format, quality and song tags.
- "Open folder" selects the file in File Explorer; if the file is gone, its original folder opens instead.
- The trash icon deletes that entry; "Clear history" asks first. Both delete only entries, never files.

### Settings

Changes apply at once; there is no Save button.

- Download folder: choose "Change…". Unfinished items already in the queue still go to the old folder.
- Simultaneous downloads: 1 to 5, 3 by default.
- If the file already exists: skip, overwrite (the old file is replaced and can't be recovered) or rename automatically.
- Default format: MP3, M4A or MP4, plus MP3 quality and MP4 quality, the same values the preview remembers.
- Language: match system, Traditional Chinese, English.
- Theme: match system (follows Windows' app mode as it changes), light, dark. The title bar changes with it.
- Updates: see [Updating](#updating).
- About: version, licenses, third-party components, "Source code" and "Open log folder".

## Updating

- **Media Downloader**: when a new version is out, a dot appears next to "Settings" in the navigation. In Settings choose "Update now": the app downloads the new installer, checks its SHA-256, closes, installs it and opens again. Your settings and history are kept. If downloads are still running, it asks first. Nothing is downloaded until you choose it.
- **yt-dlp** (what actually downloads from YouTube) updates itself in the background when the app starts, at most once a day. You can also choose "Check for updates" next to yt-dlp in Settings (it can take about 20 seconds). When downloads start failing after YouTube changes something, this is usually the fix.
  - If the automatic update fails, Settings says so under yt-dlp, with the time and what to do, and a dot appears next to "Settings" in the navigation. Choose "Retry"; the notice goes away once yt-dlp updates.
  - After a week or more without using the app, a strip at the top of the Downloads screen shows this update and how it ended, so you know when it's safe to start downloading. When it fails, "Go to Settings" takes you to "Retry".

## Uninstalling

Open Windows **Settings → Apps → Installed apps** (Windows 10: **Apps & features**), find **Media Downloader** and choose Uninstall. The uninstaller asks whether to also delete your settings, history and log files; choose No to keep them for a later reinstall. yt-dlp, FFmpeg and Deno are always removed. Downloaded files are never touched.

## Where your data is

| What | Where |
| --- | --- |
| Settings and history | `%APPDATA%\media-downloader` |
| Log files | `%LOCALAPPDATA%\media-downloader\logs` |
| yt-dlp, FFmpeg, Deno | `%LOCALAPPDATA%\media-downloader\bin` |
| Downloaded files | Your Downloads folder, or the folder chosen in Settings |

The log files don't record video titles, and your user folder is masked in paths.

## FAQ

**What do the error messages mean?**

| Message | Meaning |
| --- | --- |
| This video is private | Only people the uploader allows can watch it. |
| This video is age-restricted / for members only | These need a signed-in account, which isn't supported. |
| This video isn't available in your region | The uploader limited where it can be watched. |
| Video not found / Playlist not found | Removed, private, or the URL is wrong. |
| Live streams aren't supported | Wait until the stream ends and the video is published. |
| This site isn't supported | Only YouTube URLs are accepted. |
| Can't connect | Check your internet connection, then Retry. |
| Something unexpected went wrong | Retry; if it keeps failing, update yt-dlp in Settings. "Open log file" shows the details. |

**Can it download age-restricted or members-only videos?** No. They need signing in with your account, which this app doesn't do.

**Does it work with other sites?** Only YouTube is supported and tested.

**Why does Windows warn me when I run the installer?** The installer isn't code-signed (certificates are paid yearly). See step 3 of [Installing](#installing), and check the SHA-256 if you want to be sure the file is the one released here.

**A 4K video won't play.** Above 1080p, and for some ultra-wide videos at 1080p, YouTube's video is VP9, which some players can't play. Try a player such as VLC, or choose a lower quality.

**The tags of an MP3 or M4A are wrong.** Video titles have no fixed format, so the title and artist the app works out are sometimes wrong (for example, reversed when a lyrics, label or cover channel puts the song before the singer). Move or delete the old file, paste the URL again, and correct the tags with "Edit tags" before adding it. "Download again" in the history repeats the same tags.

**Why do some songs have no album or year?** Those are filled in only when YouTube provides the song's data, which is mostly the case for official audio. Music videos usually don't have it. You can enter them yourself with "Edit tags".

## Terms of use

This app is a tool. You are responsible for making sure that what you download, and how you use it, is legal where you live and allowed by the terms of the site you download from. Only download content you have the right to download.

## License and third-party components

Media Downloader is released under the [MIT License](LICENSE).

The installer includes these components, each under its own license:

| Component | License | Notes |
| --- | --- | --- |
| [yt-dlp](https://github.com/yt-dlp/yt-dlp) | GPL-3.0-or-later | Downloads from YouTube. yt-dlp's own code is Unlicense; the Windows executable shipped here includes GPLv3+ code, so it is GPLv3+ as a whole. Source: [the 2026.12.12 release](https://github.com/yt-dlp/yt-dlp/tree/86991dfea6bcfd83eb25c29579026f60460aed13) |
| [FFmpeg](https://ffmpeg.org/) | GPL-3.0-or-later | Converts and merges; shipped unchanged from [yt-dlp/FFmpeg-Builds](https://github.com/yt-dlp/FFmpeg-Builds/releases/tag/autobuild-2026-10-31-18-18). Source: [FFmpeg at this build's commit](https://github.com/FFmpeg/FFmpeg/tree/6d1bfd760916ab52814b950692d1c1635d29f3c7) and [the build scripts](https://github.com/yt-dlp/FFmpeg-Builds/tree/5ece62897c650b863c1ddda7b6964845344aef2d) |
| [Deno](https://github.com/denoland/deno) | MIT | JavaScript runtime that yt-dlp needs |
| [Noto Sans TC](https://fonts.google.com/noto/specimen/Noto+Sans+TC) | OFL-1.1 | Font |
| [Bricolage Grotesque](https://github.com/ateliertriay/bricolage) | OFL-1.1 | Font |
| [pywebview](https://github.com/r0x0r/pywebview) | BSD-3-Clause | The app window (includes Microsoft's WebView2 SDK) |
| [truststore](https://github.com/sethmlarson/truststore) | MIT | Lets Windows verify certificates |

The app also contains the Python runtime and other Python packages, and React and other npm packages. The full license texts of everything above and of those are in the `licenses` folder where the app is installed (`%LOCALAPPDATA%\Programs\Media Downloader\licenses`).

## Documentation language

This README, [CHANGELOG.md](CHANGELOG.md) and [CLAUDE.md](CLAUDE.md) are in English. The design documents in [`docs/`](docs/) and [`design-system/`](design-system/) are in Traditional Chinese.

## Development

Needs Python 3.12 or later, [uv](https://docs.astral.sh/uv/) and Node.js (LTS).

Install the dependencies the first time:

```bash
cd backend && uv sync && uv run pre-commit install
```

```bash
cd frontend && npm install
```

Fetch the external programs (yt-dlp, FFmpeg, Deno) into `bin/`, checking the SHA-256 their sources publish; `bin/` isn't in git:

```bash
python scripts/fetch_binaries.py
```

Start the development environment (the UI dev server and the desktop window; closing the window stops both):

```bash
python scripts/dev.py
```

Run the one-step check before sending changes (lint, type checks and tests of the backend and the UI):

```bash
python scripts/check.py
```

Build the installer (needs Inno Setup 7; rebuilds from a clean state; the installer and its SHA-256 go to `packaging/output/`, and the dev server must be stopped):

```bash
python scripts/build_installer.py
```

Releases: the version is `__version__` in `backend/app/__init__.py` (kept equal to `pyproject.toml` and `uv.lock` by a test). Pushing a `v<version>` tag makes GitHub Actions run the checks, build the installer and its `.sha256`, and create a draft Release, which is published by running the Release workflow by hand with the tag as its `publish` input. Versions with `-rc.N` are marked as pre-releases.
