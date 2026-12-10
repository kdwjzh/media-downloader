import { Warning, X } from '@phosphor-icons/react'
import { useEffect, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { formatBytes, formatDuration } from '../format'
import { openLog } from '../stores/queue'
import { addPreview, choose, closePreview, editTags, heightsOf, resolve, retryPreview, usePreview } from '../stores/preview'
import { MP3_BITRATES, type MediaInfo, RETRYABLE, type Tags } from '../types'
import { Button } from './Button'
import { FormatSwitch } from './FormatSwitch'
import { useRowTitle } from './rowTitle'
import { TagsDialog } from './TagsDialog'
import { Thumb } from './Thumb'

// A long playlist or channel can take a minute (1,700 videos took 11 s): after this long a
// line with the real seconds shows it is still going, even with the skeleton held still.
export const SLOW_MS = 5000

function StillLooking({ started }: { started: number }) {
  const { t } = useTranslation()
  const [now, setNow] = useState(Date.now)
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), 1000)
    return () => clearInterval(timer)
  }, [])
  const ms = now - started
  if (ms < SLOW_MS) return null
  const text = t('preview.slow', { n: Math.floor(ms / 1000) })
  // Not in the status line: a live region would read out every second.
  return (
    <p className="truncate text-xs text-text-muted tabular-nums" title={text}>
      {text}
    </p>
  )
}

interface Props {
  /** The preview went away by the person's hand (added or closed): focus goes back to the URL box. */
  onDone: () => void
}

/** "Title — artist" as the MP3 will get them, and the way to change them. */
function TagLine({ info, tags, onEdit }: { info: MediaInfo; tags?: Tags; onEdit: () => void }) {
  const { t } = useTranslation()
  const id = useId()
  const now = tags ?? info.tags
  const text =
    Object.keys(now).length === 0
      ? t(tags ? 'tags.none' : 'tags.notFound')
      : `${now.title ?? t('tags.noTitle')} — ${now.artist ?? t('tags.noArtist')}`
  const { rowProps, titleLine } = useRowTitle(text, undefined, 'text-xs')
  return (
    <div className="flex min-w-0 flex-1 gap-3" {...rowProps}>
      <div id={id} className="min-w-0 flex-1 text-text">
        {titleLine}
      </div>
      {tags && <span className="shrink-0">{t('tags.edited')}</span>}
      {/* 24 high in a 16 line: most of the rest hangs into the panel's padding, away from "Add to queue". */}
      <button
        type="button"
        aria-describedby={id}
        // Focus comes back here when the dialog closes: a held Enter would open it again.
        onKeyDown={(e) => e.repeat && e.preventDefault()}
        onClick={onEdit}
        className="-mx-1 -mt-0.5 h-6 shrink-0 cursor-pointer rounded px-1 pt-0.5 pb-1.5 whitespace-nowrap text-accent transition-colors duration-150 hover:bg-accent-soft"
      >
        {t('tags.edit')}
      </button>
    </div>
  )
}

function Ready({ info, tags, onDone }: Props & { info: MediaInfo; tags?: Tags }) {
  const { t } = useTranslation()
  const id = useId()
  const [editing, setEditing] = useState(false)
  const choice = usePreview((s) => s.choice)
  const heights = heightsOf(info)
  const { format, quality } = resolve(info, choice)
  const isAudio = format === 'mp3'
  const size = info.options.find((o) => o.format === format && o.quality === quality)?.sizeBytes

  return (
    <>
      <Thumb format={format} src={info.thumb} size="preview" />
      <div className="flex min-w-0 flex-1 flex-col">
        <h2 className="line-clamp-2 pr-8 text-base font-medium" title={info.title}>
          {info.title}
        </h2>
        <p className="flex gap-3 text-xs text-text-muted tabular-nums">
          {info.channel && <span className="truncate">{info.channel}</span>}
          <span>{formatDuration(info.durationSec)}</span>
        </p>
        <div className="mt-auto flex items-end gap-3">
          <FormatSwitch value={format} onChange={(f) => choose({ format: f })} noVideo={heights.length === 0} />
          <div className="flex flex-col gap-1">
            <label htmlFor={`${id}-quality`} className="text-xs text-text-muted">
              {t(isAudio ? 'quality.audioLabel' : 'quality.videoLabel')}
            </label>
            <select
              id={`${id}-quality`}
              className="h-9 cursor-pointer rounded-lg border border-border bg-surface px-2"
              value={quality}
              onChange={(e) => choose(isAudio ? { mp3Bitrate: Number(e.target.value) } : { mp4Height: Number(e.target.value) })}
            >
              {(isAudio ? MP3_BITRATES : heights).map((n) => (
                <option key={n} value={n}>
                  {t(isAudio ? 'quality.kbps' : 'quality.exact', { n })}
                </option>
              ))}
            </select>
          </div>
          <Button variant="primary" className="ml-auto" autoFocus onClick={() => void addPreview().then((added) => added && onDone())}>
            {t('action.addToQueue')}
          </Button>
        </div>
        {/* Fixed-height line: the tags (MP3) or the 4K note (MP4) appear here without resizing the panel. */}
        <div className="mt-1 flex h-4 gap-3 text-xs text-text-muted tabular-nums">
          <span className="shrink-0 whitespace-nowrap">{size === undefined ? t('size.unknown') : t('size.approx', { size: formatBytes(size) })}</span>
          {isAudio && <TagLine info={info} tags={tags} onEdit={() => setEditing(true)} />}
          {!isAudio && quality === 2160 && (
            <span className="truncate" title={t('preview.note4k')}>
              {t('preview.note4k')}
            </span>
          )}
        </div>
      </div>
      {/* Not in the tag line: the dialog would inherit its small type, and focus in the dialog
          would count as focus in the row. */}
      {editing && (
        <TagsDialog tags={tags ?? info.tags} suggested={info.tags} onApply={editTags} onClose={() => setEditing(false)} />
      )}
    </>
  )
}

export function PreviewPanel({ onDone }: Props) {
  const { t } = useTranslation()
  const preview = usePreview((s) => s.preview)
  const format = usePreview((s) => s.choice.format)
  if (!preview || preview.kind === 'playlist') return null // MainPage shows the tick list instead
  const isError = preview.kind === 'error'
  return (
    // Same height in every state, so the queue below moves only once.
    <section
      aria-label={t('preview.title')}
      aria-busy={preview.kind === 'loading'}
      className={`relative flex h-43 shrink-0 gap-4 rounded-[10px] p-4 ${isError ? 'bg-danger-soft' : 'bg-surface'}`}
    >
      {preview.kind === 'loading' && (
        <>
          <Thumb format={format} size="preview" loading />
          <div className="flex min-w-0 flex-1 flex-col gap-2">
            <div className="h-5 w-3/5 animate-skeleton rounded bg-divider motion-reduce:animate-none" />
            <div className="h-4 w-1/4 animate-skeleton rounded bg-divider motion-reduce:animate-none" />
            <p role="status" className="mt-auto">
              {t('preview.loading')}
            </p>
            <StillLooking started={preview.started} />
            <p className="line-clamp-2 text-xs wrap-anywhere text-text-muted">{preview.url}</p>
          </div>
        </>
      )}
      {preview.kind === 'ready' && <Ready info={preview.info} tags={preview.tags} onDone={onDone} />}
      {preview.kind === 'error' && (
        <div role="alert" className="flex min-w-0 flex-1 gap-3">
          <Warning size={20} aria-hidden="true" className="shrink-0 text-danger" />
          <div className="flex min-w-0 flex-1 flex-col gap-1">
            <h2 className="pr-8 font-medium text-danger">{t(`error.${preview.code}.title`)}</h2>
            <p>{t(`error.${preview.code}.hint`)}</p>
            <p className="line-clamp-2 text-xs wrap-anywhere text-text-muted">{preview.url}</p>
            <div className="mt-auto flex justify-end gap-2">
              {preview.code === 'unknown' && <Button onClick={() => void openLog()}>{t('action.openLog')}</Button>}
              {RETRYABLE.has(preview.code) && (
                <Button onClick={() => void retryPreview()}>{t('action.retry')}</Button>
              )}
            </div>
          </div>
        </div>
      )}
      <Button
        variant="icon"
        className="absolute top-2 right-2"
        aria-label={t('preview.close')}
        title={t('preview.close')}
        onClick={() => {
          closePreview()
          onDone()
        }}
      >
        <X size={16} aria-hidden="true" />
      </Button>
    </section>
  )
}
