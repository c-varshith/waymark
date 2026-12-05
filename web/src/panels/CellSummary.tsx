import type { JoinedRow } from '../state/live'
import { riskClass, THRESHOLD, rankOf } from '../map/risk'
import { formatIndex, formatKm, formatInt } from '../lib/format'
import { Button, Chip, EmptyState } from '../ui/components'
import { Icon } from '../ui/icons'
import { useToast } from '../ui/components'

/** Compact facts for the selected cell. The contributor chart arrives with F5. */
export function CellSummary({ row, rows, onClear }: { row: JoinedRow | null; rows: JoinedRow[]; onClear: () => void }) {
  const toast = useToast()
  if (!row) return <EmptyState title="No cell selected" icon="map">Click a cell on the map, or pick one from the list below.</EmptyState>
  const cls = riskClass(row.risk_index)
  const pct = row.risk_index == null ? 0 : Math.max(0, Math.min(100, row.risk_index))
  const rank = rankOf(rows, row.cell)
  const copy = () => navigator.clipboard?.writeText(row.cell).then(() => toast('Cell id copied.'), () => toast('Could not copy.', 'error'))
  return <div className="cellsum">
    <div className="cellsum__head"><span className="mono cellsum__id">{row.cell}</span>
      <Button small variant="quiet" aria-label="Copy cell id" onClick={copy}><Icon name="copy" /></Button>
      <Button small variant="quiet" onClick={onClear}>Clear</Button></div>
    <p className="cellsum__hosp"><Icon name="hospital" /> {row.care?.hospital_name ?? 'Nearest hospital unknown'}</p>
    <div className="cellsum__idx"><strong>{formatIndex(row.risk_index)}</strong><span>relative index 0 to 100, {cls ? `class ${cls.name}` : 'no data'}</span></div>
    <div className="meter" role="img" aria-label={`Index ${formatIndex(row.risk_index)} of 100, flag threshold ${THRESHOLD}`}>
      <span className="meter__fill" style={{ width: `${pct}%` }} /><span className="meter__mark" style={{ left: `${THRESHOLD}%` }} /></div>
    <p className="cellsum__note">Flag threshold {THRESHOLD}. Rank {formatInt(rank)} of {rows.length}.</p>
    <div className="cluster">{row.flagged === true && <Chip kind="flagged">FLAGGED</Chip>}{row.care?.care_gap === true && <Chip kind="gap">CARE GAP</Chip>}
      {row.care?.hospital_emergency && <Chip kind="neutral">ER {row.care.hospital_emergency}</Chip>}
      <span className="cellsum__km">{formatKm(row.care?.hospital_km)} straight-line</span></div>
  </div>
}
