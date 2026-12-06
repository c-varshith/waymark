import { useEffect, useMemo, useState } from 'react'
import type { JoinedRow } from '../state/live'
import { formatIndex, formatKm, formatNumber, shortCell } from '../lib/format'
import { Chip, EmptyState, Stat } from '../ui/components'
import { CellInspector } from './CellInspector'
import { careDistancePercent, rankCareRows } from './care'

type Props = {
  rows: JoinedRow[]
  selected: string | null
  snapshotId: number | null
  at?: string | null
  peakReplayAvailable?: boolean
  d75: number | null
  threshold: number | null
  hospitalCount: number | null
  stale: boolean
  isAuthority: boolean
  onSelect: (cell: string) => void
  onCreateAction: (cell: string) => void
  onFilteredCells: (cells: string[]) => void
  onPeakReplay: () => void
}

export function CarePlanner({ rows, selected, snapshotId, d75, threshold, hospitalCount, stale, isAuthority, at = null, peakReplayAvailable = true, onSelect, onCreateAction, onFilteredCells, onPeakReplay }: Props) {
  const [gapsOnly, setGapsOnly] = useState(false)
  const [emergencyOnly, setEmergencyOnly] = useState(false)
  const [minimumText, setMinimumText] = useState('')
  const [showAll, setShowAll] = useState(false)
  // Re-sort once per snapshot; filters are applied to that stable ranked input.
  const ranked = useMemo(() => rankCareRows(rows, { gapsOnly: false, emergencyOnly: false, minimumIndex: null }), [rows])
  const minimumIndex = minimumText.trim() === '' ? null : Number(minimumText)
  const filtered = useMemo(() => rankCareRows(ranked, { gapsOnly, emergencyOnly, minimumIndex: Number.isFinite(minimumIndex) ? minimumIndex : null }), [ranked, gapsOnly, emergencyOnly, minimumIndex])
  const visible = showAll ? filtered : filtered.slice(0, 50)
  useEffect(() => { onFilteredCells(filtered.map(row => row.cell)) }, [filtered, onFilteredCells])
  const gaps = rows.reduce((n, row) => n + (row.care?.care_gap === true ? 1 : 0), 0)
  const gapDataAvailable = rows.some(row => row.care?.care_gap != null)
  const gapValue = stale || !gapDataAvailable ? '—' : gaps
  const d75Mark = careDistancePercent(d75)

  return <section className="careplanner" aria-labelledby="care-title">
    <header className="careplanner__head"><p className="eyebrow">Houston planning view</p><h1 id="care-title">Hospital access</h1>
      <p>Planning view, not dispatch. Distances are straight-line. Cells are farther than most cells from a listed hospital when their distance exceeds D75.</p></header>
    <div className="careplanner__stats" aria-label="Care planning summary">
      <Stat label="Care-gap cells now" value={gapValue} hint={stale ? 'Unavailable while weather is stale' : 'Flagged and beyond D75'} tone="green" />
      <Stat label="D75" value={d75 == null ? '—' : `${formatNumber(d75, 3)} km`} hint="75th percentile of cell-to-hospital distances" />
      <Stat label="Flag threshold" value={formatNumber(threshold, 0)} hint="Relative index" tone="yellow" />
      <Stat label="Hospitals listed" value={formatNumber(hospitalCount, 0)} hint="OpenStreetMap hospital list" />
    </div>
    {gapDataAvailable && gaps === 0 && !stale && <div className="careplanner__zero" role="status">
      <strong>No care-gap cells in this hour.</strong> No cell is both flagged and farther than D75 at this hour.
      <button type="button" className="btn btn--secondary" disabled={!peakReplayAvailable} onClick={onPeakReplay}>Go to peak replay hour</button>
    </div>}
    {stale && <div className="careplanner__zero" role="status"><strong>Care-gap status is unavailable.</strong> The index remains visible, but stale weather hides flagged status.</div>}
    <div id="cell-list" tabIndex={-1} className="careplanner__filters" aria-label="Care list filters">
      <label><input type="checkbox" checked={gapsOnly} onChange={e => setGapsOnly(e.target.checked)} /> Care gaps only</label>
      <label><input type="checkbox" checked={emergencyOnly} onChange={e => setEmergencyOnly(e.target.checked)} /> Emergency-tagged only</label>
      <label className="careplanner__min">Minimum index <input type="number" min="0" max="100" step="1" value={minimumText} onChange={e => setMinimumText(e.target.value)} placeholder="Any" /></label>
      <button type="button" className="btn btn--quiet" aria-expanded={showAll} onClick={() => setShowAll(v => !v)}>{showAll ? 'Show top 50' : `Show all (${filtered.length})`}</button>
    </div>
    {filtered.length === 0 ? <EmptyState title="No cells match these filters">Try clearing one or more filters.</EmptyState> : <ol className="careplanner__list" aria-label="Cells ranked by priority">
      {visible.map((row, index) => {
        const care = row.care
        const distance = care?.hospital_km ?? null
        const width = careDistancePercent(distance)
        return <li key={row.cell}>
          <button type="button" className="care-row" aria-current={selected === row.cell || undefined} onClick={() => onSelect(row.cell)}>
            <span className="care-row__rank">{index + 1}</span>
            <span className="care-row__main"><span className="care-row__title"><span className="mono">{shortCell(row.cell)}</span>{care?.care_gap === true ? <Chip kind="gap">CARE GAP</Chip> : care?.care_gap === false ? <span className="care-row__no-gap">No care gap</span> : <span>No gap data</span>}</span>
              <span className="care-row__hospital">{care?.hospital_name ?? 'Hospital unavailable'} · {formatKm(distance)}</span>
              <span className="care-row__bar" role="img" aria-label={distance != null ? `${formatKm(distance)} compared with D75 ${formatKm(d75)}` : 'Hospital distance unavailable'}>
                <span className="care-row__bar-fill" style={{ width: `${width ?? 0}%` }} />{d75Mark != null && <span className="care-row__bar-mark" style={{ left: `${d75Mark}%` }} />}
              </span>
            </span>
            <span className="care-row__right"><span>Index <strong>{formatIndex(row.risk_index)}</strong></span><span>{care?.hospital_emergency === 'yes' ? <Chip kind="neutral">Emergency tag: yes</Chip> : <Chip kind="neutral">Emergency: {care?.hospital_emergency ?? 'unknown'}</Chip>}</span><span>Priority <strong>{formatNumber(care?.priority, 2)}</strong></span></span>
          </button>
        </li>
      })}
    </ol>}
    <CellInspector rows={rows} selected={selected} snapshotId={snapshotId} d75={d75} at={at} isAuthority={isAuthority} onSelect={onSelect} onCreateAction={onCreateAction} />
    <details className="careplanner__notes"><summary>Distance notes and data limits</summary>
      <p>Maximum cell-to-listed-hospital distance in this table: 5.3 km. Two hospital pairs are close together: 87.5 m and 86.6 m.</p>
      <p>Emergency capability tags are volunteer-tagged or manually set and unverified. Hospital locations represent the listed entries.</p>
    </details>
  </section>
}
