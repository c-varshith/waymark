import { useEffect, useMemo, useRef, useState } from 'react'
import { ApiError, plainError, request } from '../api/client'
import { parseExplain } from '../api/contracts'
import type { Explain, ExplainContribution } from '../api/contracts'
import { formatIndex, formatKm, formatNumber } from '../lib/format'
import { rankOf, riskClass, THRESHOLD } from '../map/risk'
import type { JoinedRow } from '../state/live'
import { useReducedMotion } from '../state/instance'
import { Button, Chip, ErrorState, Panel, Skeleton } from '../ui/components'
import { TopCells } from '../panels/TopCells'
import { contributionWidth, explanationChanged, visibleContributions } from './explain'

type Result = { data: Explain; snapshotId: number | null; at: string | null; updatedAt: number }
type Failure = { cell: string; message: string }
const EMPTY_CONTRIBUTIONS: ExplainContribution[] = []

type Props = {
  rows: JoinedRow[]
  selected: string | null
  snapshotId: number | null
  d75: number | null
  at?: string | null
  isAuthority: boolean
  onSelect: (cell: string) => void
  onCreateAction: (cell: string) => void
}

function signed(value: number) { return `${value > 0 ? '+' : ''}${value.toFixed(4)}` }

export function CellInspector({ rows, selected, snapshotId, d75, at = null, isAuthority, onSelect, onCreateAction }: Props) {
  const [result, setResult] = useState<Result | null>(null)
  const [failure, setFailure] = useState<Failure | null>(null)
  const [retry, setRetry] = useState(0)
  const [showAll, setShowAll] = useState(false)
  const [flash, setFlash] = useState(false)
  const [copyFeedback, setCopyFeedback] = useState('')
  const reducedMotion = useReducedMotion()
  const priorResult = useRef<Result | null>(null)
  const flashTimer = useRef<number | null>(null)
  const cell = selected

  useEffect(() => {
    if (!cell) return
    const controller = new AbortController()
    const timer = window.setTimeout(() => {
      const scenarioQuery = at ? `?at=${encodeURIComponent(at)}` : ''
      void request(`/api/explain/${encodeURIComponent(cell)}${scenarioQuery}`, null, controller.signal).then(response => {
        if (response.status !== 'ok') return
        const data = parseExplain(response.data)
        if (controller.signal.aborted) return
        const before = priorResult.current
        const changed = before?.data.cell === cell && (before.snapshotId !== snapshotId || before.at !== at) && (before.data.risk_index !== data.risk_index || explanationChanged(before.data.contributions, data.contributions))
        const next = { data, snapshotId, at, updatedAt: Date.now() }
        priorResult.current = next
        setResult(next)
        setFailure(null)
        if (flashTimer.current != null) clearTimeout(flashTimer.current)
        setFlash(!reducedMotion && changed)
        if (!reducedMotion && changed) flashTimer.current = window.setTimeout(() => setFlash(false), 1400)
      }).catch(error => {
        if (controller.signal.aborted) return
        const message = error instanceof ApiError && error.code === 'cell_not_found' ? 'This cell is not in the current Houston map.' : plainError(error)
        setFailure({ cell, message })
      })
    }, 300)
    return () => { clearTimeout(timer); controller.abort() }
  }, [cell, snapshotId, at, retry, reducedMotion])

  const row = cell ? rows.find(item => item.cell === cell) ?? null : null
  const current = result?.data.cell === cell && result.at === at ? result : null
  const currentFailure = failure?.cell === cell ? failure : null
  const loading = Boolean(cell && !current && !currentFailure)
  const threshold = THRESHOLD
  const index = row?.risk_index ?? null
  const rank = cell ? rankOf(rows, cell) : null
  const klass = riskClass(index)
  const className = index == null ? 'No data' : klass?.name ?? 'No data'
  const displayRows = current?.data.contributions ?? EMPTY_CONTRIBUTIONS
  const shown = useMemo(() => visibleContributions(displayRows, showAll), [displayRows, showAll])
  const maxContribution = Math.max(0, ...shown.map(item => Math.abs(item.contribution)))
  const care = row?.care ?? null
  const careScaleKm = 5.3
  const careWidth = care?.hospital_km == null ? null : Math.min(100, care.hospital_km / careScaleKm * 100)
  const d75Mark = d75 == null ? null : Math.min(100, d75 / careScaleKm * 100)

  if (!cell) return <Panel title="Top cells now"><TopCells rows={rows} snapshotId={snapshotId ?? at} selected={selected} onSelect={onSelect} /></Panel>

  const copyCell = async () => {
    try { await navigator.clipboard.writeText(cell); setCopyFeedback('Cell id copied.') }
    catch { setCopyFeedback('Copy is unavailable in this browser.') }
  }
  const reportPath = `/api/report/${encodeURIComponent(cell)}?${at ? `at=${encodeURIComponent(at)}&` : ''}format=md`

  return <Panel title="Cell inspector" className="inspector">
    {loading && <Skeleton lines={5} label="Loading cell explanation" />}
    {currentFailure && <ErrorState title={currentFailure.message.includes('not in the current') ? 'Cell not found' : 'Cell details unavailable'} message={currentFailure.message} onRetry={() => setRetry(value => value + 1)} />}
    {row && <>
      <header className="inspector__header">
        <div><h3 className="mono inspector__cell">{cell}</h3><p>{care?.hospital_name ?? 'Nearest hospital unavailable'}</p></div>
        <Button small icon="copy" aria-label="Copy cell id" onClick={() => void copyCell()} />
      </header>
      {copyFeedback && <p className="inspector__feedback" role="status">{copyFeedback}</p>}
      <section className="inspector__index" aria-label="Relative index summary">
        <div className="inspector__index-head"><strong className={flash ? 'inspector__flash' : undefined}>{formatIndex(index)}</strong><span>relative index 0 to 100</span></div>
        <div className="inspector__class"><span>{className}</span>{row.flagged === true && <Chip kind="flagged">FLAGGED · 95+</Chip>}{row.flagged == null && <span>Flag status unavailable</span>}<span>Rank {rank == null ? '—' : `${rank} of ${rows.length}`}</span></div>
        <div className="inspector__index-meter" role="img" aria-label={index == null ? 'Relative index unavailable; flag threshold 95' : `Relative index ${formatIndex(index)}; flag threshold 95`}>
          {index != null && <span style={{ width: `${Math.max(0, Math.min(100, index))}%` }} />}
          <i style={{ left: `${threshold}%` }} />
        </div>
      </section>
      {current && <>
        <section className="inspector__section" aria-labelledby="contribution-title">
          <header className="inspector__section-head"><h3 id="contribution-title">Model contributions</h3><span>{current.data.unit}</span></header>
          <p className="inspector__stamp" role="status">Updated {new Date(current.updatedAt).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' })} · snapshot {current.snapshotId ?? '—'}</p>
          <div className="contrib-list">
            {shown.map(item => <Contribution key={item.feature} item={item} maximum={maxContribution} flash={flash} />)}
          </div>
          {!showAll && <Button small variant="quiet" onClick={() => setShowAll(true)}>Show all 13</Button>}
          {showAll && <Button small variant="quiet" onClick={() => setShowAll(false)}>Show top contributions</Button>}
          <section className="inspector__prompts"><h3>Things to check on site</h3>{current.data.prompts.length > 0 ? <ul>{current.data.prompts.map(prompt => <li key={prompt.feature}>{prompt.text}</li>)}</ul> : <p>No inspection prompts are available for this cell.</p>}</section>
          <p className="inspector__caveat">{current.data.caveat}</p>
        </section>
      </>}
      <section className="inspector__section" aria-labelledby="access-title">
        <h3 id="access-title">Hospital access</h3>
        <p>{care?.hospital_name ?? 'Nearest hospital unavailable'} · Emergency tag: {care?.hospital_emergency ?? 'unknown'}</p>
        <p>{formatKm(care?.hospital_km)} straight-line distance · D75 {formatKm(d75)}</p>
        <div className="inspector__care-meter" role="img" aria-label={care?.hospital_km == null ? 'Hospital distance unavailable' : `${formatKm(care.hospital_km)} against D75 ${formatKm(d75)}`}>
          {careWidth != null && <span style={{ width: `${careWidth}%` }} />}{d75Mark != null && <i style={{ left: `${d75Mark}%` }} />}
        </div>
        {care?.care_gap === true ? <Chip kind="gap">CARE GAP</Chip> : care?.care_gap === false ? <span>No care gap</span> : <span>Care-gap status unavailable</span>}
      </section>
      <nav className="inspector__actions" aria-label="Cell report and action links">
        <a className="btn" href={'#/report/'+encodeURIComponent(cell)+(at?'?at='+encodeURIComponent(at):'')}>Open report</a>
        <a className="btn" href={`${reportPath}&download=1`}>Download report as Markdown</a>
        {isAuthority && <Button variant="primary" onClick={() => onCreateAction(cell)}>Create action</Button>}
      </nav>
    </>}
  </Panel>
}

function Contribution({ item, maximum, flash }: { item: ExplainContribution; maximum: number; flash: boolean }) {
  const width = contributionWidth(item.contribution, maximum)
  return <div className={`contrib${flash ? ' contrib--flash' : ''}`}>
    <div className="contrib__label"><span>{item.label}</span><span className="mono">{signed(item.contribution)}</span></div>
    <div className="contrib__track" aria-hidden="true"><span className="contrib__center" /><span className={`contrib__bar contrib__bar--${item.contribution >= 0 ? 'up' : 'down'}`} style={{ width: `${width / 2}%`, [item.contribution >= 0 ? 'left' : 'right']: '50%' }} /></div>
    <span className="contrib__input">{item.feature}: {formatNumber(item.value, 3)}</span>
  </div>
}
