// Shapes the UI renders, as agreed in docs/介面與後端的約定.md.
// Stage 4 fills them from the bridge instead of src/mock.

export type Format = 'mp3' | 'mp4' | 'm4a'

export const MP3_BITRATES = [128, 192, 320] as const

// The only quality of an M4A: the original audio.
export const M4A_QUALITY = 0

// MP4 height ceilings, best first; must match the backend's QUALITIES (domain/media.py).
export const MP4_HEIGHTS = [2160, 1440, 1080, 720, 480, 360, 240, 144] as const

// Simultaneous downloads the settings page offers; must match the backend's MAX_CONCURRENT.
export const CONCURRENT_CHOICES = [1, 2, 3, 4, 5] as const

// Keys of `error.*` in the language files; must match the backend's ErrorCode.
export type ErrorCode =
  | 'invalidUrl'
  | 'unsupportedSite'
  | 'notFound'
  | 'private'
  | 'ageRestricted'
  | 'membersOnly'
  | 'geoBlocked'
  | 'playlistNotFound'
  | 'liveNotSupported'
  | 'playlistUrl'
  | 'network'
  | 'unknown'
  | 'checksumMismatch'

// Only these get a Retry button; retrying the others cannot succeed.
export const RETRYABLE: ReadonlySet<ErrorCode> = new Set(['network', 'unknown', 'checksumMismatch'])

/** One selectable format and quality. MP3: kbps. M4A: M4A_QUALITY. MP4: height, short side for vertical videos. */
export interface FormatOption {
  format: Format
  quality: number
  /** Estimated by the backend; absent when the source gives no size. */
  sizeBytes?: number
}

/** Song tags of an MP3 or M4A. A field without a value is not written. */
export interface Tags {
  title?: string
  artist?: string
  album?: string
  year?: number
}

export interface MediaInfo {
  url: string
  title: string
  channel?: string
  durationSec: number
  platform: string
  /** Everything this video offers: the three MP3 bitrates, M4A and the heights it really has. */
  options: FormatOption[]
  thumb?: string
  /** What an MP3 or M4A of it gets when addToQueue() is called without tags. */
  tags: Tags
}

/** What the preview and the playlist have chosen. `audio` is the audio format to go back
 *  to after switching to video and back (1.2e E8). */
export interface Choice {
  format: Format
  audio: 'mp3' | 'm4a'
  mp3Bitrate: number
  /** A ceiling: the video gets its best height at or under it. */
  mp4Height: number
}

/** A video found: `tags` are the person's own for the MP3 or M4A, `{}` for none. Left out: the
 *  suggested ones. Kept in here so they go away with the video they belong to. */
export interface ReadyPreview {
  kind: 'ready'
  info: MediaInfo
  tags?: Tags
}

export type Preview =
  /** `started`: Date.now() when the lookup began, for the "still looking" line. */
  | { kind: 'loading'; url: string; started: number }
  | ReadyPreview
  /** `back`: an add that failed; Retry puts that preview and choice back (1.2b S3). */
  | {
      kind: 'error'
      url: string
      code: ErrorCode
      back?: { preview: ReadyPreview; choice: Choice; touched: boolean }
    }
  // Shown as the tick list in place of the preview and the queue (pages/playlist.md).
  | { kind: 'playlist'; playlist: PlaylistInfo }

export type TaskStatus =
  | 'queued'
  | 'fetching'
  | 'downloading'
  | 'retrying'
  | 'converting'
  | 'merging'
  | 'done'
  | 'failed'
  | 'cancelled'

export interface QueueItem {
  id: string
  url: string
  title?: string
  thumb?: string
  format: Format
  quality: number
  status: TaskStatus
  percent?: number
  doneBytes?: number
  totalBytes?: number
  speedBps?: number
  etaSec?: number
  attempt?: number
  sizeBytes?: number
  /** Done without downloading: the file already existed and duplicates are skipped. */
  skipped?: boolean
  error?: ErrorCode
}

// ---- Section 5.2 F: playlists

export interface PlaylistEntry {
  url: string
  title?: string
  channel?: string
  durationSec?: number
  /** Small thumbnail URL (at most 336x188). */
  thumb?: string
  /** False: private or deleted. Then only `url` is there; the row is dimmed and cannot be ticked. */
  available: boolean
}

export interface PlaylistInfo {
  url: string
  title: string
  channel?: string
  platform: string
  entries: PlaylistEntry[]
}

export type LookupResult = { kind: 'video'; info: MediaInfo } | { kind: 'playlist'; playlist: PlaylistInfo }

// ---- G: history

export interface HistoryEntry {
  id: string
  url: string
  title: string
  format: Format
  quality: number
  sizeBytes: number
  /** ISO 8601 in UTC; show it with Intl.DateTimeFormat in local time. */
  finishedAt: string
  /** A data: URL of the small thumbnail kept on this computer. */
  thumb?: string
}

// ---- H: settings, updates, about, open, progress

export type OnDuplicate = 'skip' | 'overwrite' | 'rename'
export type Language = 'system' | 'zh-TW' | 'en'
export type Theme = 'system' | 'light' | 'dark'

export interface Settings {
  /** Only changes through chooseDownloadFolder(). */
  downloadDir: string
  maxConcurrent: number
  onDuplicate: OnDuplicate
  /** format, mp3Bitrate and mp4Height are the defaults and what was used last. */
  format: Format
  mp3Bitrate: number
  mp4Height: number
  language: Language
  theme: Theme
}

/** What updateSettings() may change. */
export type SettingsChanges = Partial<Omit<Settings, 'downloadDir'>>

export interface AppUpdateInfo {
  currentVersion: string
  /** Only when a newer version exists. */
  latestVersion?: string
  /** Only when an update is under way or failed (the page was reloaded meanwhile). */
  status?: AppUpdateStatus
}

export type AppUpdateStage = 'idle' | 'downloading' | 'verifying' | 'ready' | 'installing' | 'failed'

export interface AppUpdateStatus {
  stage: AppUpdateStage
  /** Downloading only. */
  receivedBytes?: number
  /** Downloading, when the server says. */
  totalBytes?: number
  /** Failed only: network, unknown or checksumMismatch. */
  error?: ErrorCode
}

export interface EngineUpdateResult {
  updated: boolean
  version: string
}

/** The automatic yt-dlp update (contract 2.17). */
export interface EngineUpdateStatus {
  /** ISO 8601, UTC: the last success, or the failed automatic try. */
  checkedAt?: string
  /** Only when the last automatic update failed and nothing succeeded since. */
  error?: 'network' | 'unknown'
  /** The automatic update of this start is still running. */
  updating: boolean
  /** Only when this start came after 7 days or more without the app. */
  idleDays?: number
}

export interface Component {
  name: string
  license: string
  version?: string
}

export interface AboutInfo {
  appVersion: string
  components: Component[]
}

export interface OpenResult {
  opened: 'file' | 'folder' | 'none'
}

/** Replaces all five progress fields of the task: one that is absent has no value now. */
export interface TaskProgress {
  id: string
  percent?: number
  doneBytes: number
  totalBytes?: number
  speedBps?: number
  etaSec?: number
}

// ---- Section 4: events

export type BackendEvent =
  | { type: 'tasksChanged'; tasks: QueueItem[] }
  | { type: 'tasksRemoved'; ids: string[] }
  | { type: 'taskProgress'; progress: TaskProgress }
  | { type: 'historyAdded'; entry: HistoryEntry }
  | { type: 'settingsChanged'; settings: Settings }
  | { type: 'appUpdateChanged'; status: AppUpdateStatus }
  | { type: 'closeRequested' }
