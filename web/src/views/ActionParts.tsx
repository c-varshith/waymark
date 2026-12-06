import { useId } from 'react'
import type { ReactNode } from 'react'
import type { ActionStatus } from '../api/actions'
import { Icon } from '../ui/icons'
import type { IconName } from '../ui/icons'
import { STATUS_LABEL } from './actions'

const STAGE_ICON: Record<ActionStatus, IconName> = { open: 'dot', in_progress: 'clock', completed: 'check', verified: 'flag' }
/** Stage as an icon plus a word, never colour alone. */
export function StageBadge({ status }: { status: ActionStatus }) {
  return <span className={`stage-badge stage-badge--${status}`}><Icon name={STAGE_ICON[status]} />{STATUS_LABEL[status]}</span>
}

type FieldProps = {
  label: string; value: string; onChange: (value: string) => void; limit?: number; hint?: string; error?: string | null
  multiline?: boolean; rows?: number; type?: 'text' | 'date'; required?: boolean; autoFocus?: boolean; autoComplete?: string; optional?: boolean
}
/** Label, optional hint, control with its character limit and counter, and a sentence beside the field when it is wrong. */
export function TextField({ label, value, onChange, limit, hint, error, multiline, rows = 3, type = 'text', required, autoFocus, autoComplete = 'off', optional }: FieldProps) {
  const id = useId()
  const describedBy = [hint ? `${id}-hint` : null, error ? `${id}-err` : null].filter(Boolean).join(' ') || undefined
  const common = { id, value, maxLength: limit, required, autoComplete, 'aria-invalid': error ? true : undefined, 'aria-describedby': describedBy, 'data-autofocus': autoFocus ? '' : undefined }
  return <div className={`field${error ? ' field--error' : ''}`}>
    <div className="field__head"><label htmlFor={id}>{label}{optional && <span className="field__optional"> (optional)</span>}</label>{limit != null && <span className="field__count" aria-hidden="true">{value.length}/{limit}</span>}</div>
    {hint && <p className="field__hint" id={`${id}-hint`}>{hint}</p>}
    {multiline ? <textarea {...common} rows={rows} onChange={event => onChange(event.target.value)} /> : <input {...common} type={type} onChange={event => onChange(event.target.value)} />}
    {limit != null && <span className="sr-only">{limit} characters at most</span>}
    {error && <p className="field__error" id={`${id}-err`} role="alert">{error}</p>}
  </div>
}

export function SelectField({ label, value, onChange, children }: { label: string; value: string; onChange: (value: string) => void; children: ReactNode }) {
  const id = useId()
  return <div className="field"><div className="field__head"><label htmlFor={id}>{label}</label></div><select id={id} value={value} onChange={event => onChange(event.target.value)}>{children}</select></div>
}
