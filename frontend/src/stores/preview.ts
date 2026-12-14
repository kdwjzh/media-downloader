// The preview under the URL box: what was looked up, and the format and quality chosen
// for it. Kept here, not in the component, because pasting the next URL adds this one
// with whatever is chosen right now (decisions/0006).

import { create } from 'zustand'
import * as api from '../api'
import { type Choice, type Format, M4A_QUALITY, type MediaInfo, type Preview, type ReadyPreview, type Settings, type Tags } from '../types'
import { announce } from './notices'
import { useSettings } from './settings'

interface PreviewState {
  preview: Preview | null
  choice: Choice
  /** The person changed format, quality or tags on this preview: settingsChanged leaves it alone. */
  touched: boolean
}

// Contract Q7, until getSettings() answers.
const DEFAULT_CHOICE: Choice = { format: 'mp3', audio: 'mp3', mp3Bitrate: 320, mp4Height: 1080 }

export const usePreview = create<PreviewState>(() => ({ preview: null, choice: DEFAULT_CHOICE, touched: false }))

function remembered(settings = useSettings.getState().settings): Choice {
  if (!settings) return DEFAULT_CHOICE
  const { format, mp3Bitrate, mp4Height } = settings
  return { format, audio: format === 'm4a' ? 'm4a' : 'mp3', mp3Bitrate, mp4Height }
}

// Every lookup gets a number; a reply whose number is no longer current is thrown away.
let current = 0

export function resetPreview(): void {
  current++
  usePreview.setState({ preview: null, choice: DEFAULT_CHOICE, touched: false })
}

/** Heights this video has, best first. Empty: no picture at all, audio only. */
export function heightsOf(info: MediaInfo): number[] {
  return info.options.filter((o) => o.format === 'mp4').map((o) => o.quality).sort((a, b) => b - a)
}

/** What "Add to queue" would send for this video with this choice. */
export function resolve(info: MediaInfo, choice: Choice): { format: Format; quality: number } {
  const heights = heightsOf(info)
  if (choice.format === 'mp4' && heights.length > 0)
    return { format: 'mp4', quality: heights.find((h) => h <= choice.mp4Height) ?? heights.at(-1)! }
  const format = choice.format === 'mp4' ? choice.audio : choice.format
  return { format, quality: qualityOf(format, choice) }
}

/** The quality the choice holds for a format; for MP4 the ceiling. M4A's is 0, never "none". */
export function qualityOf(format: Format, choice: Choice): number {
  return format === 'mp3' ? choice.mp3Bitrate : format === 'm4a' ? M4A_QUALITY : choice.mp4Height
}

type AddArgs = Parameters<typeof api.addToQueue>

/** The whole add for a found video. Only MP3 and M4A get tags, and only edited ones are sent:
 *  without them the backend works out the same ones it suggested. */
function addArgs({ info, tags }: ReadyPreview, choice: Choice): AddArgs {
  const { format, quality } = resolve(info, choice)
  return format !== 'mp4' && tags ? [[info.url], format, quality, tags] : [[info.url], format, quality]
}

/** Looks a URL up. Whatever the old preview was, it is dealt with first (decisions/0006). */
export async function lookUp(text: string): Promise<void> {
  const url = text.trim()
  if (url === '') return
  const { preview, choice } = usePreview.getState()
  if (preview?.kind === 'ready') void addAuto(...addArgs(preview, choice))
  if (preview?.kind === 'loading') {
    // Its options are unknown yet: the remembered height is a valid ceiling for any video.
    void addAuto([preview.url], choice.format, qualityOf(choice.format, choice))
  }
  const mine = ++current
  usePreview.setState({ preview: { kind: 'loading', url, started: Date.now() }, choice: remembered(), touched: false })
  const reply = await api.lookup(url)
  if (mine !== current) return
  usePreview.setState({
    preview: !reply.ok
      ? { kind: 'error', url, code: reply.error }
      : reply.data.kind === 'video'
        ? { kind: 'ready', info: reply.data.info }
        : { kind: 'playlist', playlist: reply.data.playlist },
    // Settings may have changed while it was looking (the auto-add above remembers its format).
    choice: remembered(),
  })
}

async function addAuto(...args: AddArgs): Promise<void> {
  if ((await api.addToQueue(...args)).ok) announce('queue.autoAdded')
}

/** The preview's own button. True when added; a failure turns the preview into its error. */
export async function addPreview(): Promise<boolean> {
  const { preview, choice, touched } = usePreview.getState()
  if (preview?.kind !== 'ready') return false
  const mine = ++current
  const reply = await api.addToQueue(...addArgs(preview, choice))
  if (mine !== current) return false
  if (!reply.ok) {
    const back = { preview, choice, touched }
    usePreview.setState({ preview: { kind: 'error', url: preview.info.url, code: reply.error, back } })
    return false
  }
  usePreview.setState({ preview: null })
  announce('live.added', { title: preview.info.title })
  return true
}

/** The playlist screen's button: every ticked entry, in the list's order, with one format.
 *  The list has no heights per video, so MP4 sends the ceiling and each video gets its best
 *  height at or under it. True when added. */
export async function addPlaylist(urls: string[]): Promise<boolean> {
  const { preview, choice } = usePreview.getState()
  if (preview?.kind !== 'playlist' || urls.length === 0) return false
  const quality = qualityOf(choice.format, choice)
  const mine = ++current
  const reply = await api.addToQueue(urls, choice.format, quality)
  if (mine !== current) return false
  if (!reply.ok) {
    usePreview.setState({ preview: { kind: 'error', url: preview.playlist.url, code: reply.error } })
    return false
  }
  usePreview.setState({ preview: null })
  announce('live.addedMany', { count: urls.length })
  return true
}

/** The error's Retry: an add that failed gets its preview back as it was, tags, format and
 *  quality included; a lookup that failed is looked up again. */
export async function retryPreview(): Promise<void> {
  const { preview } = usePreview.getState()
  if (preview?.kind !== 'error') return
  if (!preview.back) return lookUp(preview.url)
  current++
  const { preview: ready, choice, touched } = preview.back
  usePreview.setState({ preview: ready, choice, touched })
}

/** Closing a preview still looking makes its late answer go nowhere. */
export function closePreview(): void {
  current++
  usePreview.setState({ preview: null })
}

export function choose(change: Partial<Choice>): void {
  usePreview.setState((s) => ({ choice: { ...s.choice, ...change }, touched: true }))
}

/** The type switch: video is MP4; audio goes back to the audio format last chosen here. */
export function chooseType(type: 'audio' | 'video'): void {
  choose({ format: type === 'video' ? 'mp4' : usePreview.getState().choice.audio })
}

/** One entry of the format-and-quality list. */
export function chooseOption(format: Format, quality: number): void {
  if (format === 'mp4') choose({ format, mp4Height: quality })
  else if (format === 'mp3') choose({ format, audio: format, mp3Bitrate: quality })
  else choose({ format, audio: format })
}

/** What the tags dialog applied. The same as suggested counts as not edited. */
export function editTags(tags: Tags): void {
  const { preview, touched } = usePreview.getState()
  if (preview?.kind !== 'ready') return
  const suggested = preview.info.tags
  const edited = (['title', 'artist', 'album', 'year'] as const).some((name) => tags[name] !== suggested[name])
  usePreview.setState({ preview: { ...preview, tags: edited ? tags : undefined }, touched: touched || edited })
}

export function previewSettingsChanged(settings: Settings): void {
  if (!usePreview.getState().touched) usePreview.setState({ choice: remembered(settings) })
}
