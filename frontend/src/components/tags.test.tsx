// @vitest-environment jsdom
// The preview's tag line and the edit dialog, with the real api/ and stores and a fake
// window.pywebview.api. What jsdom cannot show (focus going into the dialog and back, the
// line's width) was checked in the browser.

import { act, cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeAll, beforeEach, expect, test, vi } from 'vitest'
import type { MediaInfo, Tags } from '../types'

const py = Object.fromEntries(['ping', 'lookup', 'add_to_queue'].map((name) => [name, vi.fn()]))
window.pywebview = { api: py as never }

beforeAll(() => {
  HTMLDialogElement.prototype.showModal = function (this: HTMLDialogElement) {
    this.open = true
  }
  HTMLDialogElement.prototype.close = function (this: HTMLDialogElement) {
    this.open = false
    this.dispatchEvent(new Event('close'))
  }
})

const i18n = (await import('../i18n')).default
const { MainPage } = await import('../pages/MainPage')
const { lookUp, resetPreview } = await import('../stores/preview')

const video = (id: string, tags: Tags): MediaInfo => ({
  url: `https://youtu.be/${id}`,
  title: `Video ${id}`,
  durationSec: 241,
  platform: 'youtube',
  options: [
    { format: 'mp3', quality: 320 },
    { format: 'm4a', quality: 0 },
    { format: 'mp4', quality: 720 },
  ],
  tags,
})
const song = video('a', { title: 'Sunny Day', artist: 'Jay Chou', album: 'Yeh Hui-Mei', year: 2003 })

const settle = () => act(() => new Promise<void>((r) => setTimeout(r, 0)))

async function look(info: MediaInfo) {
  py.lookup.mockResolvedValueOnce({ ok: true, data: { kind: 'video', info } })
  await act(() => lookUp(info.url))
  await settle()
}

async function show(info: MediaInfo) {
  render(<MainPage />)
  await look(info)
}

const line = () => document.querySelector('[data-title]')?.textContent
const editButton = () => screen.getByRole('button', { name: 'Edit tags' })
const form = () => within(screen.getByRole('dialog'))
const field = (name: string) => form().getByLabelText(name) as HTMLInputElement
const type = (name: string, value: string) => fireEvent.change(field(name), { target: { value } })
const press = (name: string) => act(async () => fireEvent.click(form().getByRole('button', { name })))

async function add() {
  await act(async () => fireEvent.click(screen.getByRole('button', { name: 'Add to queue' })))
  await settle()
}

beforeEach(async () => {
  py.ping.mockReset().mockResolvedValue({ ok: true, data: 'pong' })
  py.lookup.mockReset()
  py.add_to_queue.mockReset().mockResolvedValue({ ok: true, data: { taskIds: ['t'] } })
  await i18n.changeLanguage('en')
  resetPreview()
})
afterEach(cleanup)

// ---- the line

test.each<[string, Tags, string]>([
  ['both', { title: 'Sunny Day', artist: 'Jay Chou' }, 'Sunny Day — Jay Chou'],
  ['no artist', { title: 'Sunny Day' }, 'Sunny Day — No artist'],
  ['no title', { artist: 'Jay Chou' }, 'No title — Jay Chou'],
  ['nothing', {}, "Couldn't work out tags"],
])('the suggested tags: %s', async (_name, tags, expected) => {
  await show(video('a', tags))
  expect(line()).toBe(expected)
  expect(screen.queryByText('Edited')).toBeNull()
})

test('a cut-off line shows in full while focus is on Edit tags only', async () => {
  const wide = vi.spyOn(HTMLElement.prototype, 'scrollWidth', 'get').mockReturnValue(500)
  const box = vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(160)
  try {
    await show(song)
    // Focus lands on "Add to queue" by itself: that must not put a box over the panel.
    expect(screen.getAllByText('Sunny Day — Jay Chou')).toHaveLength(1)
    fireEvent.focus(editButton())
    expect(screen.getAllByText('Sunny Day — Jay Chou')).toHaveLength(2)
    fireEvent.blur(editButton(), { relatedTarget: document.body })
    expect(screen.getAllByText('Sunny Day — Jay Chou')).toHaveLength(1)
  } finally {
    wide.mockRestore()
    box.mockRestore()
  }
})

test('MP4 has no tag line and sends no tags; back on MP3 the edited ones are still there', async () => {
  await show(song)
  fireEvent.click(editButton())
  type('Title', 'My title')
  await press('Apply tags')
  fireEvent.click(screen.getByLabelText('Video'))
  expect(line()).toBeUndefined()
  expect(screen.queryByRole('button', { name: 'Edit tags' })).toBeNull()
  fireEvent.click(screen.getByLabelText('Audio'))
  expect(line()).toBe('My title — Jay Chou')
  fireEvent.click(screen.getByLabelText('Video'))
  await add()
  expect(py.add_to_queue).toHaveBeenCalledWith([song.url], 'mp4', 720)
})

test('M4A has the tag line too and sends the edited tags with quality 0', async () => {
  await show(song)
  fireEvent.change(screen.getByLabelText('Format and quality'), { target: { value: 'm4a:0' } })
  fireEvent.click(editButton())
  type('Title', 'My title')
  await press('Apply tags')
  expect(line()).toBe('My title — Jay Chou')
  await add()
  expect(py.add_to_queue).toHaveBeenCalledWith([song.url], 'm4a', 0, {
    title: 'My title', artist: 'Jay Chou', album: 'Yeh Hui-Mei', year: 2003,
  })
})

// ---- the dialog

test('edited tags show in the line and go with the download, tidied', async () => {
  await show(song)
  fireEvent.click(editButton())
  expect(['Title', 'Artist', 'Album', 'Year'].map((name) => field(name).value)).toEqual([
    'Sunny Day', 'Jay Chou', 'Yeh Hui-Mei', '2003',
  ])
  type('Title', '  晴天   (Live) ')
  type('Album', ' ')
  type('Year', '２００４年')
  await press('Apply tags')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(line()).toBe('晴天 (Live) — Jay Chou')
  expect(screen.getByText('Edited')).toBeTruthy()
  await add()
  expect(py.add_to_queue).toHaveBeenCalledWith([song.url], 'mp3', 320, {
    title: '晴天 (Live)', artist: 'Jay Chou', year: 2004,
  })
})

test('Enter in a field applies', async () => {
  await show(song)
  fireEvent.click(editButton())
  type('Artist', 'Someone')
  await act(async () => fireEvent.submit(field('Artist').form!))
  expect(line()).toBe('Sunny Day — Someone')
})

test('clearing the fields writes no tags at all', async () => {
  await show(song)
  fireEvent.click(editButton())
  await press('Clear fields')
  expect(screen.getByRole('dialog').textContent).toContain('no tags will be written')
  await press('Apply tags')
  expect(line()).toBe('No tags')
  await add()
  expect(py.add_to_queue).toHaveBeenCalledWith([song.url], 'mp3', 320, {})
})

test('using the suggested tags again sends none, as if never edited', async () => {
  await show(song)
  fireEvent.click(editButton())
  type('Title', 'My title')
  await press('Apply tags')
  fireEvent.click(editButton())
  expect(field('Title').value).toBe('My title')
  await press('Use suggested tags')
  expect(field('Title').value).toBe('Sunny Day')
  await press('Apply tags')
  expect(line()).toBe('Sunny Day — Jay Chou')
  expect(screen.queryByText('Edited')).toBeNull()
  await add()
  expect(py.add_to_queue).toHaveBeenCalledWith([song.url], 'mp3', 320)
})

test('cancelling keeps what was there, and the next time starts from it', async () => {
  await show(song)
  fireEvent.click(editButton())
  type('Title', 'Not this')
  await press('Cancel')
  expect(screen.queryByRole('dialog')).toBeNull()
  expect(line()).toBe('Sunny Day — Jay Chou')
  fireEvent.click(editButton())
  expect(field('Title').value).toBe('Sunny Day')
})

test.each(['20', '0999', '20045'])('the year %s is refused until it is fixed', async (year) => {
  await show(song)
  fireEvent.click(editButton())
  type('Year', year)
  expect(field('Year').getAttribute('aria-invalid')).toBeNull() // not before Apply
  await press('Apply tags')
  const error = 'Year must be four digits from 1000 to 9999. Fix it or leave it empty.'
  expect(document.getElementById(field('Year').getAttribute('aria-describedby')!)?.textContent).toBe(error)
  expect(document.activeElement).toBe(field('Year'))
  expect(line()).toBe('Sunny Day — Jay Chou')
  type('Year', '2004')
  expect(form().queryByText(error)).toBeNull()
  await press('Apply tags')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('a text over 500 characters is refused, counted the way the backend does', async () => {
  await show(song)
  fireEvent.click(editButton())
  type('Artist', '😀'.repeat(501)) // 1,002 UTF-16 units, 501 characters in Python
  type('Album', 'x'.repeat(1234))
  await press('Apply tags')
  expect(form().getByText('Artist is too long (501 characters). Shorten it to 500 or fewer.')).toBeTruthy()
  expect(form().getByText('Album is too long (1,234 characters). Shorten it to 500 or fewer.')).toBeTruthy()
  expect(document.activeElement).toBe(field('Artist')) // the first one
  type('Artist', '😀'.repeat(500))
  type('Album', '')
  await press('Apply tags')
  expect(screen.queryByRole('dialog')).toBeNull()
})

test('the year field leaves an input method alone until it is done', async () => {
  await show(song)
  fireEvent.click(editButton())
  fireEvent.compositionStart(field('Year'))
  fireEvent.input(field('Year'), { target: { value: 'ㄉ' }, isComposing: true })
  expect(field('Year').value).toBe('ㄉ')
  fireEvent.compositionEnd(field('Year'))
  expect(field('Year').value).toBe('')
})

test('a held Enter neither reopens the dialog nor applies it', async () => {
  // Focus goes from the button into the first field and back: each would answer the repeats.
  await show(song)
  expect(fireEvent.keyDown(editButton(), { key: 'Enter' })).toBe(true)
  expect(fireEvent.keyDown(editButton(), { key: 'Enter', repeat: true })).toBe(false)
  fireEvent.click(editButton())
  expect(fireEvent.keyDown(field('Title'), { key: 'Enter', repeat: true })).toBe(false)
  expect(fireEvent.keyDown(field('Title'), { key: 'Enter' })).toBe(true)
  // Holding Backspace still deletes.
  expect(fireEvent.keyDown(field('Title'), { key: 'Backspace', repeat: true })).toBe(true)
})

// ---- the next video

test('pasting the next URL adds this one with its edited tags, and the next starts clean', async () => {
  await show(song)
  fireEvent.click(editButton())
  type('Title', 'My title')
  await press('Apply tags')
  await look(video('b', { title: 'Other', artist: 'Band' }))
  expect(py.add_to_queue).toHaveBeenCalledTimes(1)
  expect(py.add_to_queue).toHaveBeenCalledWith([song.url], 'mp3', 320, {
    title: 'My title', artist: 'Jay Chou', album: 'Yeh Hui-Mei', year: 2003,
  })
  expect(line()).toBe('Other — Band')
  await add()
  expect(py.add_to_queue).toHaveBeenLastCalledWith(['https://youtu.be/b'], 'mp3', 320)
})

test('closing the preview forgets the edited tags, also for the same video', async () => {
  await show(song)
  fireEvent.click(editButton())
  type('Title', 'My title')
  await press('Apply tags')
  fireEvent.click(screen.getByRole('button', { name: 'Close preview' }))
  await look(song)
  expect(line()).toBe('Sunny Day — Jay Chou')
  await add()
  expect(py.add_to_queue).toHaveBeenCalledWith([song.url], 'mp3', 320)
})
