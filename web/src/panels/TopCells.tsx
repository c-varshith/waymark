import { useMemo } from 'react'
import type { JoinedRow } from '../state/live'
import { riskClass, topCells } from '../map/risk'
import { formatIndex, formatKm, shortCell } from '../lib/format'
import { Chip, EmptyState } from '../ui/components'

/** Ten highest indices. Re-sorted once per snapshot id, and the keyboard route to a cell. */
export function TopCells({ rows, snapshotId, selected, onSelect }: { rows: JoinedRow[]; snapshotId: number | string | null; selected: string | null; onSelect: (cell: string) => void }) {
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const top = useMemo(() => topCells(rows, 10), [snapshotId, rows.length])
  const live = new Map(rows.map(r => [r.cell, r]))
  if (!top.length) return <EmptyState title="No scored cells yet">Cells appear here as soon as the first snapshot arrives.</EmptyState>
  return <ol className="topcells" id="cell-list" tabIndex={-1} aria-label="Top ten cells by relative index">
    {top.map((t, i) => { const r = live.get(t.cell) ?? t; const c = riskClass(r.risk_index); return (
      <li key={t.cell}><button type="button" className="topcell" aria-current={selected === t.cell || undefined} onClick={() => onSelect(t.cell)}>
        <span className="topcell__rank">{i + 1}</span>
        <span className="topcell__main"><span className="topcell__idrow"><span className="mono">{shortCell(t.cell)}</span>{r.flagged === true && <Chip kind="flagged">FLAGGED</Chip>}</span><span className="topcell__sub">{`${r.care?.hospital_name ?? 'Hospital unknown'}, ${formatKm(r.care?.hospital_km)}`}</span></span>
        <span className="topcell__idx"><strong>{formatIndex(r.risk_index)}</strong><span>{c?.name}</span></span>
      </button></li>) })}
  </ol>
}
