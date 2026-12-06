import { useCallback, useEffect, useMemo, useState } from 'react'
import { ApiError, plainError } from '../api/client'
import { ACTION_CATEGORIES, ACTION_PRIORITIES, ACTION_STATUSES, getAction, listActions, listPublicActions, updateAction } from '../api/actions'
import type { Action, ActionStatus, PublicAction } from '../api/actions'
import { useAutoRefresh } from '../state/autoRefresh'
import type { JoinedRow } from '../state/live'
import { Button, Drawer, Range, EmptyState, ErrorState, Panel, Table } from '../ui/components'
import { actionRef, buildTransition, filterActions, filtersActive, humanize, isOverdue, LIMITS, nextStatuses, noteRequiredMessage, NO_FILTERS, publicLedgerRows, sortActions, STATUS_LABEL, STATUS_ORDER } from './actions'
import { CreateAction } from './CreateAction'
import { SelectField, StageBadge, TextField } from './ActionParts'
import './actions.css'

type Props = { isAuthority: boolean; cell: string | null; rows: JoinedRow[] }
type LoadState = 'loading' | 'ready' | 'error'
type OperationError = { code: string | null; message: string }
const operationError = (cause: unknown): OperationError => ({ code: cause instanceof ApiError ? cause.code : null, message: plainError(cause) })

export function ActionsView({ isAuthority, cell, rows }: Props) {
  const [actions, setActions] = useState<Action[]>([])
  const [loadState, setLoadState] = useState<LoadState>(isAuthority ? 'loading' : 'ready')
  const [loadError, setLoadError] = useState('')
  const [operationFailure, setOperationFailure] = useState<OperationError | null>(null)
  const [selected, setSelected] = useState<Action | null>(null)
  const [createOpen, setCreateOpen] = useState(Boolean(cell))
  const [filters, setFilters] = useState({ ...NO_FILTERS })

  const load = useCallback(async (signal: AbortSignal) => {
    if (!isAuthority) return
    try {
      const result = await listActions(signal)
      if (signal.aborted) return
      setActions(sortActions(result)); setLoadState('ready'); setLoadError(''); setOperationFailure(null)
    } catch (cause) {
      if (signal.aborted) return
      setLoadState('error'); setLoadError(plainError(cause))
      if (cause instanceof ApiError) setOperationFailure(operationError(cause))
    }
  }, [isAuthority])
  const refresh = useAutoRefresh(load, isAuthority, 30_000)
  const visible = useMemo(() => filterActions(actions, filters), [actions, filters])

  const acceptAction = (updated: Action) => {
    setActions(current => sortActions([updated, ...current.filter(item => item.id !== updated.id)]))
    setSelected(updated)
    setOperationFailure(null)
  }
  const created = (action: Action) => { acceptAction(action); setCreateOpen(false) }

  if (!isAuthority) return <div className="page actions-page"><h1>Actions</h1><Panel title="Authority demo role"><p>Switch the demo role to Authority to view and manage actions. The role switch is for demonstration only, not authentication.</p></Panel></div>

  return <div className="page actions-page">
    <header className="actions-page__head"><div><h1>Actions</h1><p>Track planning work. Recording or completing an action does not change a score.</p></div><Button variant="primary" onClick={() => setCreateOpen(true)} disabled={!cell}>Create action</Button></header>
    <p className="actions-notice">Authority uses the demo role switch, not authentication.</p>
    {operationFailure?.code === 'authority_role_required' && <p className="action-error" role="alert">Switch the demo role to Authority to manage actions.</p>}
    <Panel title="Action register" actions={<Button small icon="refresh" onClick={refresh}>Refresh</Button>}>
      <div className="action-filters">
        <SelectField label="Status" value={filters.status} onChange={status => setFilters(value => ({ ...value, status }))}>
          <option value="all">All statuses</option>{ACTION_STATUSES.map(status => <option key={status} value={status}>{STATUS_LABEL[status]}</option>)}
        </SelectField>
        <SelectField label="Priority" value={filters.priority} onChange={priority => setFilters(value => ({ ...value, priority }))}>
          <option value="all">All priorities</option>{ACTION_PRIORITIES.map(priority => <option key={priority} value={priority}>{humanize(priority)}</option>)}
        </SelectField>
        <SelectField label="Category" value={filters.category} onChange={category => setFilters(value => ({ ...value, category }))}>
          <option value="all">All categories</option>{ACTION_CATEGORIES.map(category => <option key={category} value={category}>{humanize(category)}</option>)}
        </SelectField>
        <TextField label="Search" value={filters.search} onChange={search => setFilters(value => ({ ...value, search }))} hint="Search title, area, cell, category, owner or action ID." />
      </div>
      {filtersActive(filters) && <Button small variant="quiet" onClick={() => setFilters({ ...NO_FILTERS })}>Clear filters</Button>}
      {loadState === 'loading' && <p role="status">Loading actions…</p>}
      {loadState === 'error' && <ErrorState title="Actions unavailable" message={loadError} onRetry={refresh} />}
      {loadState === 'ready' && visible.length === 0 && <EmptyState title={actions.length ? 'No actions match these filters' : 'No actions yet'}>{actions.length ? 'Change or clear a filter.' : 'Select a cell on the map to create an action.'}</EmptyState>}
      {loadState === 'ready' && visible.length > 0 && <Table caption="Authority action register" rowKey={action => String(action.id)} rows={visible} columns={[
        { key: 'id', header: 'ID', render: action => <span className="mono">{actionRef(action.id)}</span> },
        { key: 'title', header: 'Action', render: action => <><strong>{action.title}</strong><small className="action-subline">{action.area_label}</small></> },
        { key: 'category', header: 'Category', render: action => humanize(action.category) },
        { key: 'status', header: 'Stage', render: action => <StageBadge status={action.status} /> },
        { key: 'priority', header: 'Priority', render: action => humanize(action.priority) },
        { key: 'due', header: 'Due', render: action => action.due_date ? <span className={isOverdue(action) ? 'action-overdue' : undefined}>{action.due_date}{isOverdue(action) ? ' · overdue' : ''}</span> : '—' },
        { key: 'progress', header: 'Progress', numeric: true, render: action => `${action.progress}%` },
        { key: 'open', header: 'Details', render: action => <Button small onClick={() => { setSelected(action); setOperationFailure(null) }}>Open</Button> },
      ]} />}
    </Panel>
    <CreateAction open={createOpen} cell={cell} row={cell ? rows.find(row => row.cell === cell) ?? null : null} onClose={() => setCreateOpen(false)} onCreated={created} />
    {selected && <ActionDetail key={selected.id} action={selected} onClose={() => setSelected(null)} onSaved={acceptAction} onFailure={setOperationFailure} />}
  </div>
}

function ActionDetail({ action, onClose, onSaved, onFailure }: { action: Action; onClose: () => void; onSaved: (action: Action) => void; onFailure: (error: OperationError | null) => void }) {
  const [progress, setProgress] = useState(action.progress)
  const [notes, setNotes] = useState({ completion_note: '', exception_reason: '', reviewer_note: '', reopen_reason: '' })
  const [errors, setErrors] = useState<Partial<Record<'progress' | 'completion_note' | 'exception_reason' | 'reviewer_note' | 'reopen_reason' | 'form', string>>>({})
  const [busy, setBusy] = useState(false)
  const [history, setHistory] = useState<{at: string; label: string}[]>([])
  const [loading, setLoading] = useState(true)
  const [readError, setReadError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const [details, setDetails] = useState(action)
  useEffect(() => {
    const controller = new AbortController()
    setLoading(true)
    setReadError('')
    getAction(action.id, controller.signal).then(value => {
      if (!controller.signal.aborted) { setDetails(value); setProgress(value.progress) }
    }).catch(error => { if (!controller.signal.aborted) setReadError(plainError(error)) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [action.id, attempt])
  if (loading || readError) return <Drawer open onClose={onClose} title={actionRef(action.id)}>{loading ? 'Loading details…' : <ErrorState message={readError} onRetry={() => setAttempt(n => n + 1)} />}</Drawer>
  const selectedAction = details
  const statuses = STATUS_ORDER
  const currentIndex = statuses.indexOf(selectedAction.status)
  const next = nextStatuses(selectedAction.status)
  const perform = async (patch: Parameters<typeof updateAction>[1]) => {
    if (busy) return
    setBusy(true); setErrors({}); onFailure(null)
    try {
      const updated = await updateAction(selectedAction.id, patch)
      setDetails(updated)
      setHistory(items => [...items, {at: updated.updated_at, label: patch.status ? STATUS_LABEL[updated.status] : `Progress ${updated.progress}%`}])
      onSaved(updated); setProgress(updated.progress); setNotes({ completion_note: '', exception_reason: '', reviewer_note: '', reopen_reason: '' })
    } catch (cause) {
      const failure = operationError(cause); onFailure(failure)
      if (failure.code === 'note_required' && patch.status) setErrors({ [patch.status === 'verified' ? 'reviewer_note' : patch.status === 'completed' ? 'completion_note' : 'reopen_reason']: noteRequiredMessage(patch.status, selectedAction.status) })
      else setErrors({ form: failure.message })
    } finally { setBusy(false) }
  }
  const transition = (status: ActionStatus) => {
    const result = buildTransition(selectedAction.status, status, notes)
    if (!result.ok) {
      const field = status === 'completed' ? (notes.completion_note.trim() ? 'exception_reason' : 'completion_note')
        : status === 'verified' ? 'reviewer_note' : 'reopen_reason'
      setErrors({ [field]: result.message })
      return
    }
    void perform(result.patch)
  }
  const saveProgress = () => {
    if (!Number.isInteger(progress) || progress < 0 || progress > 100) { setErrors({ progress: 'Enter a value from 0 to 100.' }); return }
    void perform({ progress })
  }
  const updateNote = (key: keyof typeof notes, value: string) => setNotes(previous => ({ ...previous, [key]: value }))

  return <Drawer open onClose={onClose} title={`Action ${actionRef(selectedAction.id)}`}>
    <div className="action-detail">
      <div className="action-detail__head"><div><h3>{selectedAction.title}</h3><p>{selectedAction.area_label} · {humanize(selectedAction.category)}</p></div><StageBadge status={selectedAction.status} /></div>
      <dl className="action-facts">
        <div><dt>Cell</dt><dd className="mono">{selectedAction.cell}</dd></div>
        <div><dt>Priority</dt><dd>{humanize(selectedAction.priority)}</dd></div>
        <div><dt>Owner</dt><dd>{selectedAction.owner || 'Unassigned'}</dd></div>
        <div><dt>Due date</dt><dd>{selectedAction.due_date ?? 'Not set'}</dd></div>
        <div><dt>Index when created</dt><dd>{selectedAction.risk_index_at_creation == null ? 'Unavailable' : selectedAction.risk_index_at_creation.toFixed(1)}</dd></div>
        {selectedAction.description && <div className="action-facts__wide"><dt>Description</dt><dd>{selectedAction.description}</dd></div>}
      </dl>
      <ol className="action-stage-line" aria-label={`Action stage: ${STATUS_LABEL[selectedAction.status]}`}>
        {statuses.map((status, index) => <li key={status} className={index <= currentIndex ? 'is-done' : ''} aria-current={status === selectedAction.status ? 'step' : undefined}><span>{index < currentIndex ? '✓' : index + 1}</span>{STATUS_LABEL[status]}</li>)}
      </ol>
      <section className="action-progress"><h4>Progress</h4><Range label="Progress" min={0} max={100} value={progress} valueText={`${progress}%`} onChange={setProgress} disabled={busy} /><Button small onClick={saveProgress} loading={busy}>Save progress</Button></section>
      <section className="action-timestamps"><h4>Update timeline</h4><p>Created {dateLabel(selectedAction.created_at)} · Last updated {dateLabel(selectedAction.updated_at)}</p><p className="muted">Changes saved while this drawer is open appear below.</p><ol>{history.map((item,i) => <li key={i}>{item.label} · {dateLabel(item.at)}</li>)}</ol></section>
      {next.length > 0 && <section className="action-transition"><h4>Update stage</h4>
        {selectedAction.status === 'in_progress' && <>
          <TextField label="Completion note" value={notes.completion_note} onChange={value => updateNote('completion_note', value)} limit={LIMITS.note} error={errors.completion_note} />
          <TextField label="Exception reason (alternative)" value={notes.exception_reason} onChange={value => updateNote('exception_reason', value)} limit={LIMITS.note} error={errors.exception_reason} optional />
        </>}
        {selectedAction.status === 'completed' && <>
          <TextField label="Reviewer note" value={notes.reviewer_note} onChange={value => updateNote('reviewer_note', value)} limit={LIMITS.note} error={errors.reviewer_note} />
          <TextField label="Reopen reason" value={notes.reopen_reason} onChange={value => updateNote('reopen_reason', value)} limit={LIMITS.note} error={errors.reopen_reason} optional />
        </>}
        {selectedAction.status === 'verified' && <TextField label="Reopen reason" value={notes.reopen_reason} onChange={value => updateNote('reopen_reason', value)} limit={LIMITS.note} error={errors.reopen_reason} />}
        {errors.form && <p className="action-error" role="alert">{errors.form}</p>}
        <div className="action-transition__buttons">{next.map(status => <Button key={status} variant="primary" onClick={() => transition(status)} loading={busy}>Move to {STATUS_LABEL[status]}</Button>)}</div>
      </section>}
    </div>
  </Drawer>
}

function dateLabel(value: string) { const date = new Date(value); return Number.isNaN(date.valueOf()) ? 'Unavailable' : date.toLocaleString('en-US', { dateStyle: 'medium', timeStyle: 'short' }) }

export function PublicLedgerView() {
  const [rows, setRows] = useState<PublicAction[]>([])
  const [loadState, setLoadState] = useState<LoadState>('loading')
  const [loadError, setLoadError] = useState('')
  const load = useCallback(async (signal: AbortSignal) => {
    try { const result = await listPublicActions(signal); if (!signal.aborted) { setRows(result); setLoadState('ready'); setLoadError('') } }
    catch (cause) { if (!signal.aborted) { setLoadState('error'); setLoadError(plainError(cause)) } }
  }, [])
  const refresh = useAutoRefresh(load, true, 30_000)
  const safeRows = useMemo(() => publicLedgerRows(rows), [rows])
  return <div className="page actions-page">
    <header className="actions-page__head"><div><h1>Public action ledger</h1><p>Recorded actions do not alter the relative index.</p></div><Button icon="refresh" onClick={refresh}>Refresh</Button></header>
    <Panel title="Published actions"><p className="actions-notice">This ledger shows the area, category, stage, progress, and update date. Cell identifiers and descriptions are hidden to limit detail; owner details, notes, coordinates, and exact timestamps are not published.</p>
      {loadState === 'loading' && <p role="status">Loading public ledger…</p>}
      {loadState === 'error' && <ErrorState title="Ledger unavailable" message={loadError} onRetry={refresh} />}
      {loadState === 'ready' && safeRows.length === 0 && <EmptyState title="No public actions yet">Actions appear here after they are recorded.</EmptyState>}
      {loadState === 'ready' && safeRows.length > 0 && <Table caption="Public action ledger" rowKey={row => row.id} rows={safeRows} columns={[
        { key: 'id', header: 'ID', render: row => <span className="mono">{row.id}</span> },
        { key: 'area', header: 'Area', render: row => row.area_label },
        { key: 'category', header: 'Category', render: row => humanize(row.category) },
        { key: 'stage', header: 'Stage', render: row => row.stage },
        { key: 'progress', header: 'Progress', numeric: true, render: row => `${row.progress}%` },
        { key: 'updated', header: 'Last update', render: row => row.last_update },
        { key: 'demo', header: 'Data', render: row => row.is_demo ? <span className="demo-badge">Demo data</span> : 'Recorded' },
      ]} />}
    </Panel>
  </div>
}
