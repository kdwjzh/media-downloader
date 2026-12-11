"""YtDlpEngine: the MediaEngine that drives the official yt-dlp executable."""

import logging
import os
import threading
from collections.abc import Callable
from pathlib import Path

from app.domain.engine import (
    DownloadCancelled,
    DownloadRequest,
    DownloadResult,
    EngineError,
    EngineEvent,
    OnDuplicate,
)
from app.domain.errors import ErrorCode
from app.domain.media import Format, MediaInfo, PlaylistInfo
from app.domain.tags import Tags, infer
from app.infrastructure import binaries
from app.infrastructure.engines.ytdlp import args, files, parse, urls
from app.infrastructure.engines.ytdlp.errors import classify, is_forbidden
from app.infrastructure.process import JobProcess, run

# Backstops for a process that hangs; the network arguments in args.py end normal failures
# much sooner. A playlist of 1,700 entries takes 11 s to list.
LOOKUP_TIMEOUT = 60
VERSION_TIMEOUT = 20
UPDATE_TIMEOUT = 180
TAGS_TIMEOUT = 60  # takes about 0.15 s

log = logging.getLogger(__name__)


class _Forbidden(Exception):
    """HTTP 403 before any data moved: worth one more try."""


class YtDlpEngine:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._running: dict[str, JobProcess | None] = {}  # None: between two tries
        self._cancelled: set[str] = set()

    def fetch_info(self, url: str) -> MediaInfo | PlaylistInfo:
        urls.check(url)
        try:
            code, out, err = run(args.info(url), LOOKUP_TIMEOUT)
        except TimeoutError as error:
            raise EngineError(ErrorCode.NETWORK, str(error)) from error
        if code != 0:
            raise classify(err)
        return parse.info(url, out)

    def download(
        self, request: DownloadRequest, on_event: Callable[[EngineEvent], None]
    ) -> DownloadResult:
        urls.check(request.url)
        try:
            return self._download(request, on_event)
        except OSError as error:
            # The download folder is gone or read-only, the file to overwrite is open in
            # another program, the disk is full. The message holds a path: log file only.
            raise EngineError(ErrorCode.UNKNOWN, f"{type(error).__name__}: {error}") from error

    def _download(
        self, request: DownloadRequest, on_event: Callable[[EngineEvent], None]
    ) -> DownloadResult:
        with self._lock:
            # Registered for both tries, so a cancel between them is not lost.
            self._running[request.task_id] = None
        try:
            try:
                return self._attempt(request, on_event, retry_forbidden=True)
            except _Forbidden:
                log.info("task %s: HTTP 403 before any data, trying once more", request.task_id)
                return self._attempt(request, on_event, retry_forbidden=False)
        finally:
            with self._lock:
                self._running.pop(request.task_id, None)
                self._cancelled.discard(request.task_id)

    def _attempt(
        self,
        request: DownloadRequest,
        on_event: Callable[[EngineEvent], None],
        retry_forbidden: bool,
    ) -> DownloadResult:
        """One run of yt-dlp in a fresh task folder, which is gone again when this returns."""
        task_dir = files.create_task_dir(request.dest_dir, request.task_id)
        process: JobProcess | None = None
        try:
            # One stream: yt-dlp prints download progress on stdout and post-processing
            # progress on stderr, and the events must stay in order.
            process = JobProcess(args.download(request, task_dir), merge_stderr=True)
            self._register(request.task_id, process)
            assert process.popen.stdout

            output = parse.DownloadOutput()
            existing: Path | None = None
            name_checked = False
            for line in process.popen.stdout:
                event = output.feed(line)
                if output.name and not name_checked:
                    name_checked = True
                    wanted = files.target(
                        request.dest_dir, files.final_name(output.name, request.format)
                    )
                    if request.on_duplicate is OnDuplicate.SKIP and wanted.exists():
                        existing = wanted  # known about 5 s before the first byte would move
                        process.kill()
                        break
                if event:
                    on_event(event)
            code = process.popen.wait()

            self._raise_if_cancelled(request.task_id)
            if existing:
                return DownloadResult(str(existing), existing.stat().st_size, skipped=True)
            if code != 0 or not output.file or not output.name:
                # Only before the first byte: afterwards the user has seen progress, and
                # starting over would take it back.
                if retry_forbidden and not output.downloaded and is_forbidden(output.other_text):
                    raise _Forbidden
                raise classify(output.other_text)
            file = Path(output.file)
            tags = None if request.format is Format.MP4 else self._tag(request, output, file)
            placed, skipped = files.place(
                file,
                request.dest_dir,
                files.final_name(output.name, request.format),
                request.on_duplicate,
            )
            return DownloadResult(
                str(placed), placed.stat().st_size, skipped, None if skipped else tags
            )
        finally:
            if process:
                process.kill()
                process.popen.wait()
                process.close()
            with self._lock:
                if request.task_id in self._running:
                    self._running[request.task_id] = None
            files.remove_dir(task_dir)

    def _tag(
        self, request: DownloadRequest, output: parse.DownloadOutput, file: Path
    ) -> Tags | None:
        """Writes the tags into the finished song and returns them. A failure costs the tags, never
        the song: it goes to the log and the file stays as it was."""
        tags = request.tags
        if tags is None and output.song:
            tags = infer(output.song)
        if tags is None:
            log.warning("task %s: no song data, the file gets no tags", request.task_id)
        if tags is None or tags == Tags():
            return tags
        # Not .mp3 or .m4a, so it cannot be the song itself. Left alone on failure: it goes with the
        # task folder.
        tagged = file.with_name("md-tags.tmp")
        try:
            code, _, err = run(
                args.write_tags(file, tagged, tags, request.format),
                TAGS_TIMEOUT,
                lambda process: self._register(request.task_id, process),
            )
            if code == 0:
                os.replace(tagged, file)
            problem = f"exit code {code}: {err.strip()}" if code else ""
        except OSError as error:  # TimeoutError too; its text can hold a path
            problem = f"{type(error).__name__}, WinError {error.winerror}"
        self._raise_if_cancelled(request.task_id)
        if problem:
            # FFmpeg names the files, and the song's name is the video title: not for the log.
            for path in (file, tagged):
                problem = problem.replace(str(path), "<file>")
            log.warning("task %s: tags not written: %s", request.task_id, problem)
        return tags

    def _register(self, task_id: str, process: JobProcess) -> None:
        """From now on cancel() ends this process."""
        with self._lock:
            self._running[task_id] = process
            cancelled = task_id in self._cancelled
        if cancelled:
            process.kill()  # cancelled while there was no process to stop

    def _raise_if_cancelled(self, task_id: str) -> None:
        with self._lock:
            cancelled = task_id in self._cancelled
        if cancelled:
            raise DownloadCancelled(task_id)

    def cancel(self, task_id: str) -> None:
        with self._lock:
            if task_id not in self._running:
                return
            self._cancelled.add(task_id)
            process = self._running[task_id]
        if process:
            process.kill()  # download() notices, cleans up and raises DownloadCancelled

    def stop_all(self) -> None:
        """For closing the app: cancels every running download."""
        with self._lock:
            task_ids = list(self._running)
        for task_id in task_ids:
            self.cancel(task_id)

    def remove_stale_temp(self, dest_dir: str) -> None:
        """For starting the app: deletes task folders left by a run that ended abnormally,
        and the old yt-dlp an update left behind."""
        files.remove_stale(dest_dir)
        _remove_old_exe()

    def version(self) -> str:
        try:
            code, out, err = run(args.version(), VERSION_TIMEOUT)
        except (OSError, TimeoutError) as error:
            raise EngineError(ErrorCode.UNKNOWN, str(error)) from error
        if code != 0 or not out.strip():
            raise EngineError(ErrorCode.UNKNOWN, err.strip())
        return out.strip()

    def update(self) -> bool:
        """True: a newer version was installed. False: already the newest.

        Raises EngineError: NETWORK when GitHub cannot be reached; UNKNOWN for everything
        else, including a folder that cannot be written (exit code 100) and GitHub's hourly
        request limit. The raw output is in .detail.
        """
        try:
            code, out, err = run(args.update(), UPDATE_TIMEOUT)
        except TimeoutError as error:
            raise EngineError(ErrorCode.NETWORK, str(error)) from error
        except OSError as error:
            raise EngineError(ErrorCode.UNKNOWN, str(error)) from error
        updated = parse.update_result(code, out, err)
        if updated:
            _remove_old_exe()
        return updated


def _remove_old_exe() -> None:
    """yt-dlp -U renames the running yt-dlp.exe to yt-dlp.exe.old and schedules its own
    deletion a few seconds later, but that helper dies with our job (docs/技術驗證.md item
    26). A download still running the old one keeps it locked: then it goes next start."""
    try:
        binaries.yt_dlp().with_name("yt-dlp.exe.old").unlink(missing_ok=True)
    except OSError:
        pass
