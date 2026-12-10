import { ArrowsClockwise, CheckCircle, Warning, X } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import { goToEngineUpdate } from '../stores/page'
import { closeReminder, engineFailed, useUpdates } from '../stores/updates'
import { Button } from './Button'

/** After a week or more away: how the automatic yt-dlp update of this start is going (1.2b D9-D12).
 *  A strip at the bottom of the main screen, never a dialog. */
export function EngineReminder() {
  const { t } = useTranslation()
  const auto = useUpdates((s) => s.engineAuto)
  const closed = useUpdates((s) => s.reminderClosed)
  const failed = useUpdates(engineFailed)
  if (auto?.idleDays === undefined || closed) return null
  const [Icon, text, tone] = auto.updating
    ? [ArrowsClockwise, t('reminder.updating', { count: auto.idleDays }), 'text-accent']
    : failed
      ? [Warning, t('reminder.failed'), 'text-danger']
      : [CheckCircle, t('reminder.done'), 'text-accent']
  return (
    <div className="flex items-center gap-2 rounded-[10px] border-l-4 border-accent bg-accent-soft py-2 pr-2 pl-3">
      <Icon size={20} aria-hidden="true" className={`shrink-0 ${tone}`} />
      <p role="status" className={`mr-auto ${failed ? 'font-medium text-danger' : ''}`}>
        {text}
      </p>
      {failed && <Button onClick={goToEngineUpdate}>{t('reminder.toSettings')}</Button>}
      <Button variant="icon" aria-label={t('reminder.close')} title={t('reminder.close')} onClick={closeReminder}>
        <X size={16} aria-hidden="true" />
      </Button>
    </div>
  )
}
