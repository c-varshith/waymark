import { useState } from 'react'
import { ACTION_CATEGORIES, ACTION_PRIORITIES, createAction } from '../api/actions'
import type { Action, ActionCategory, ActionPriority } from '../api/actions'
import { plainError } from '../api/client'
import type { JoinedRow } from '../state/live'
import { Button, Dialog } from '../ui/components'
import { LIMITS, areaLabelInvalid, humanize, suggestAreaLabel } from './actions'
import { SelectField, TextField } from './ActionParts'

type Props = { open: boolean; cell: string | null; row: JoinedRow | null; onClose: () => void; onCreated: (action: Action) => void }

/** Mounts the form only while open, so a closed dialog keeps no text and a reopened one starts from the new cell. */
export function CreateAction(props: Props) {
  return props.open && props.cell ? <CreateForm {...props} cell={props.cell} /> : null
}

type Errors = Partial<Record<'title' | 'area_label' | 'form', string>>

function CreateForm({ cell, row, onClose, onCreated }: Props & { cell: string }) {
  const suggested = suggestAreaLabel(row)
  const [title, setTitle] = useState('')
  const [category, setCategory] = useState<ActionCategory>(ACTION_CATEGORIES[0])
  const [priority, setPriority] = useState<ActionPriority>('medium')
  const [owner, setOwner] = useState('')
  const [dueDate, setDueDate] = useState('')
  const [areaLabel, setAreaLabel] = useState(suggested)
  const [description, setDescription] = useState('')
  const [errors, setErrors] = useState<Errors>({})
  const [busy, setBusy] = useState(false)
  const dirty = Boolean(title || owner || dueDate || description || areaLabel !== suggested)
  const close = () => { if (!busy && (!dirty || window.confirm('Discard this action? What you typed will be lost.'))) onClose() }

  const submit = async (event: React.FormEvent) => {
    event.preventDefault()
    if (busy) return
    const next: Errors = {}
    if (!title.trim()) next.title = 'Enter a title.'
    if (!areaLabel.trim()) next.area_label = 'Enter an area label. It is shown on the public ledger.'
    if (areaLabelInvalid(areaLabel)) next.area_label = 'Use an area name without cell identifiers or coordinates.'
    setErrors(next)
    if (next.title || next.area_label) return
    setBusy(true)
    try {
      onCreated(await createAction({
        cell, area_label: areaLabel.trim(), category, title: title.trim(), description: description.trim(), owner: owner.trim() || null,
        priority, due_date: dueDate || null, is_demo: false,
      }))
    } catch (cause) { const message = plainError(cause); setErrors(/^area label:/i.test(message) ? { area_label: message } : { form: message }); setBusy(false) }
  }

  return <Dialog open onClose={close} title="Create planning action" footer={<><Button variant="quiet" onClick={close} disabled={busy}>Cancel</Button><Button variant="primary" type="submit" form="create-action-form" loading={busy}>Save action</Button></>}>
    <form id="create-action-form" className="action-form" noValidate onSubmit={event => void submit(event)}>
      <dl className="action-context">
        <div><dt>Cell</dt><dd className="mono">{cell}</dd></div>
        <div><dt>Current relative index</dt><dd>{row?.risk_index != null ? <strong>{row.risk_index.toFixed(1)}</strong> : 'Unavailable'}</dd></div>
      </dl>
      <p className="field__hint">Read-only. The server saves the index from its own live snapshot when it creates the action. A repair never changes a score.</p>
      <TextField label="Title" value={title} onChange={setTitle} limit={LIMITS.title} error={errors.title} required autoFocus />
      <div className="action-form__pair">
        <SelectField label="Category" value={category} onChange={value => setCategory(value as ActionCategory)}>{ACTION_CATEGORIES.map(item => <option key={item} value={item}>{humanize(item)}</option>)}</SelectField>
        <SelectField label="Priority" value={priority} onChange={value => setPriority(value as ActionPriority)}>{ACTION_PRIORITIES.map(item => <option key={item} value={item}>{humanize(item)}</option>)}</SelectField>
      </div>
      <div className="action-form__pair">
        <TextField label="Owner" value={owner} onChange={setOwner} limit={LIMITS.owner} optional />
        <TextField label="Due date" value={dueDate} onChange={setDueDate} type="date" optional />
      </div>
      <TextField label="Area label" value={areaLabel} onChange={setAreaLabel} limit={LIMITS.area_label} error={errors.area_label} required hint="Public. Suggested from the nearest listed hospital; change it to the name people know." />
      <TextField label="Description" value={description} onChange={setDescription} limit={LIMITS.description} multiline optional hint="Private. The public ledger never shows it." />
      {errors.form && <p className="action-error" role="alert">{errors.form}</p>}
    </form>
  </Dialog>
}
