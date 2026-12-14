import { useId } from 'react'
import { useTranslation } from 'react-i18next'
import { chooseOption, chooseType } from '../stores/preview'
import { type Format, M4A_QUALITY, MP3_BITRATES } from '../types'
import { Segmented } from './Segmented'

interface Props {
  /** What will be sent: the format and its quality (for MP4 a height or a ceiling). */
  format: Format
  quality: number
  /** Heights to offer for video, best first. */
  heights: readonly number[]
  /** The playlist: heights are ceilings ("Up to 1080p"), since each video's are unknown. */
  ceiling?: boolean
  /** No picture, no video (contract 2.3). */
  noVideo?: boolean
  /** Labels sit beside the controls instead of above them. */
  inline?: boolean
}

/** Type (audio | video), then one list of format and quality (pages/main.md, 1.2e). Two
 *  items, so they share the gap of the row they sit in. */
export function FormatSwitch({ format, quality, heights, ceiling = false, noVideo = false, inline = false }: Props) {
  const { t } = useTranslation()
  const id = useId()
  const isVideo = format === 'mp4'
  const option = (f: Format, q: number, text: string) => ({ value: `${f}:${q}`, label: t('format.option', { format: t(`format.${f}`), quality: text }) })
  const options = isVideo
    ? heights.map((n) => option('mp4', n, t(ceiling ? 'quality.upTo' : 'quality.exact', { n })))
    : [
        ...[...MP3_BITRATES].reverse().map((n) => option('mp3', n, t('quality.kbps', { n }))),
        option('m4a', M4A_QUALITY, t('quality.original')),
      ]
  const group = `flex gap-1 ${inline ? 'items-center gap-2' : 'flex-col'}`
  return (
    <>
      <div className={group}>
        <span id={id} className="text-xs whitespace-nowrap text-text-muted">
          {t('format.type')}
        </span>
        <Segmented
          labelledBy={id}
          options={[
            { value: 'audio', label: t('format.audio') },
            { value: 'video', label: t('format.video'), disabled: noVideo },
          ]}
          value={isVideo ? 'video' : 'audio'}
          onChange={chooseType}
        />
      </div>
      <div className={group}>
        <label htmlFor={`${id}-pick`} className="text-xs whitespace-nowrap text-text-muted">
          {t(isVideo ? 'format.videoPick' : 'format.audioPick')}
        </label>
        <select
          id={`${id}-pick`}
          className="h-9 cursor-pointer rounded-lg border border-border bg-surface px-2"
          value={`${format}:${quality}`}
          onChange={(e) => {
            const [f, q] = e.target.value.split(':')
            chooseOption(f as Format, Number(q))
          }}
        >
          {options.map((o) => (
            <option key={o.value} value={o.value}>
              {o.label}
            </option>
          ))}
        </select>
      </div>
    </>
  )
}
