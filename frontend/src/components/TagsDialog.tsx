import { type ComponentProps, useEffect, useId, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { useTranslation } from 'react-i18next'
import type { Tags } from '../types'
import { Button } from './Button'

const MAX_TEXT = 500 // contract 2.16; the backend refuses more

const FIELDS = ['title', 'artist', 'album', 'year'] as const
type Field = (typeof FIELDS)[number]
type Values = Record<Field, string>

const toValues = (tags: Tags): Values => ({
  title: tags.title ?? '',
  artist: tags.artist ?? '',
  album: tags.album ?? '',
  year: tags.year === undefined ? '' : String(tags.year),
})

const oneLine = (text: string) => text.replace(/\s+/g, ' ').trim()
// Characters, not UTF-16 units: Python counts an emoji as one.
const lengthOf = (text: string) => [...oneLine(text)].length
const digits = (text: string) => text.normalize('NFKC').replace(/\D/g, '')

function toTags(values: Values): Tags {
  const tags: Tags = {}
  for (const name of ['title', 'artist', 'album'] as const) {
    const text = oneLine(values[name])
    if (text) tags[name] = text
  }
  if (values.year) tags.year = Number(values.year)
  return tags
}

const isWrong = (name: Field, value: string) =>
  name === 'year' ? value !== '' && !/^[1-9]\d{3}$/.test(value) : lengthOf(value) > MAX_TEXT

interface Props {
  tags: Tags
  suggested: Tags
  onApply: (tags: Tags) => void
  onClose: () => void
}

/** The four tags of the MP3 in the preview. Mounted only while it is open, so it always
 *  starts from the tags as they are. What the fields hold is what gets written: all empty
 *  means no tags. Nothing changes before Apply. */
export function TagsDialog({ tags, suggested, onApply, onClose }: Props) {
  const { t } = useTranslation()
  const id = useId()
  const ref = useRef<HTMLDialogElement>(null)
  const [values, setValues] = useState(() => toValues(tags))
  // Errors wait for the first Apply, then follow the typing.
  const [checked, setChecked] = useState(false)
  const wrong = checked ? FIELDS.filter((name) => isWrong(name, values[name])) : []
  const empty = FIELDS.every((name) => oneLine(values[name]) === '')

  useEffect(() => {
    // Focuses the first field; close() gives focus back to the button that opened it.
    if (!ref.current?.open) ref.current?.showModal()
  }, [])

  function apply() {
    if (FIELDS.some((name) => isWrong(name, values[name]))) {
      // The messages must be there when focus arrives: that is when they are read out.
      flushSync(() => setChecked(true))
      ref.current?.querySelector<HTMLElement>('[aria-invalid]')?.focus()
      return
    }
    // The line behind must hold the new text when focus goes back to its button, which
    // measures whether the text is cut off.
    flushSync(() => onApply(toTags(values)))
    ref.current?.close()
  }

  const set = (name: Field, value: string) => setValues((v) => ({ ...v, [name]: value }))

  const field = (name: Field, className = '', input: ComponentProps<'input'> = {}) => (
    <div className={`flex flex-col gap-1 ${className}`}>
      <label htmlFor={`${id}-${name}`} className="text-xs text-text-muted">
        {t(`tags.${name}`)}
      </label>
      <input
        id={`${id}-${name}`}
        autoComplete="off"
        spellCheck={false}
        value={values[name]}
        onChange={(e) => set(name, e.target.value)}
        aria-invalid={wrong.includes(name) || undefined}
        aria-describedby={wrong.includes(name) ? `${id}-${name}-error` : undefined}
        className="h-9 w-full rounded-lg border border-border bg-surface px-3 aria-invalid:border-danger"
        {...input}
      />
    </div>
  )

  const error = (name: Field) =>
    wrong.includes(name) && (
      <p id={`${id}-${name}-error`} className="mt-1 text-xs text-danger">
        {name === 'year'
          ? t('tags.badYear')
          : t('tags.tooLong', { field: t(`tags.${name}`), n: lengthOf(values[name]), max: MAX_TEXT })}
      </p>
    )

  return (
    <dialog
      ref={ref}
      aria-labelledby={`${id}-heading`}
      aria-describedby={`${id}-hint`}
      onClose={onClose}
      className="m-auto w-[min(520px,calc(100vw-48px))] animate-fade-in rounded-[10px] bg-surface p-6 text-text backdrop:bg-scrim motion-reduce:animate-none"
    >
      <form
        noValidate
        onSubmit={(e) => {
          e.preventDefault()
          apply()
        }}
        // The Enter that opened the dialog may still be held down, now in the first field.
        onKeyDown={(e) => e.key === 'Enter' && e.repeat && e.preventDefault()}
      >
        <h2 id={`${id}-heading`} className="text-base font-medium">
          {t('tags.edit')}
        </h2>
        <p id={`${id}-hint`} aria-live="polite" className="mt-2 text-text-muted">
          {t(empty ? 'tags.hintEmpty' : 'tags.hint')}
        </p>
        <div className="mt-4 flex flex-col gap-3">
          <div>
            {field('title')}
            {error('title')}
          </div>
          <div>
            {field('artist')}
            {error('artist')}
          </div>
          <div>
            <div className="flex gap-3">
              {field('album', 'flex-1')}
              {field('year', 'w-24', {
                inputMode: 'numeric',
                // Changing the text under an input method breaks what it is composing.
                onChange: (e) =>
                  set('year', (e.nativeEvent as InputEvent).isComposing ? e.target.value : digits(e.target.value)),
                onCompositionEnd: (e) => set('year', digits(e.currentTarget.value)),
              })}
            </div>
            {error('album')}
            {error('year')}
          </div>
        </div>
        <div className="mt-6 flex items-center gap-2">
          <Button variant="text" className="-ml-2" onClick={() => setValues(toValues(suggested))}>
            {t('tags.useSuggested')}
          </Button>
          <Button variant="text" className="mr-auto" onClick={() => setValues(toValues({}))}>
            {t('tags.clear')}
          </Button>
          <Button onClick={() => ref.current?.close()}>{t('action.cancel')}</Button>
          <Button type="submit" variant="primary">
            {t('tags.apply')}
          </Button>
        </div>
      </form>
    </dialog>
  )
}
