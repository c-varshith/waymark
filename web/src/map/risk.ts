import type { JoinedRow } from '../state/live'

export const THRESHOLD = 95
export type RiskClass = { id: 1 | 2 | 3 | 4 | 5; name: string; range: string; min: number; color: string }
/** Five classes, lightness falling steadily so the ramp survives greyscale. */
export const RISK_CLASSES: RiskClass[] = [
  { id: 1, name: 'Lowest', range: '0 to 20', min: 0, color: '#E3EBCB' },
  { id: 2, name: 'Lower', range: '20 to 40', min: 20, color: '#F4DB8A' },
  { id: 3, name: 'Middle', range: '40 to 60', min: 40, color: '#F1A54B' },
  { id: 4, name: 'Higher', range: '60 to 80', min: 60, color: '#D4532E' },
  { id: 5, name: 'Highest', range: '80 to 100', min: 80, color: '#7E1B38' },
]
/** null (no data) is never class 1: missing stays missing. */
export function riskClass(index: number | null | undefined): RiskClass | null {
  if (index == null || !Number.isFinite(index)) return null
  for (let i = RISK_CLASSES.length - 1; i >= 0; i--) if (index >= RISK_CLASSES[i].min) return RISK_CLASSES[i]
  return RISK_CLASSES[0]
}

/** What the map draws for one cell. risk -1 means no data (never 0). */
export type CellPaint = { risk: number; flagged: boolean; gap: boolean }
export function paintOf(row: JoinedRow): CellPaint {
  return { risk: row.risk_index == null || !Number.isFinite(row.risk_index) ? -1 : row.risk_index, flagged: row.flagged === true, gap: row.care?.care_gap === true }
}
const same = (a: CellPaint, b: CellPaint) => a.risk === b.risk && a.flagged === b.flagged && a.gap === b.gap
/** Only cells whose paint changed since the last snapshot need a feature-state write. */
export function diffPaint(prev: Map<string, CellPaint>, rows: JoinedRow[]): { changed: [string, CellPaint][]; next: Map<string, CellPaint> } {
  const next = new Map<string, CellPaint>(); const changed: [string, CellPaint][] = []
  for (const row of rows) {
    const p = paintOf(row); next.set(row.cell, p)
    const before = prev.get(row.cell)
    if (!before || !same(before, p)) changed.push([row.cell, p])
  }
  return { changed, next }
}
export function summarize(rows: JoinedRow[]) {
  let flagged = 0, noData = 0, gaps = 0
  for (const r of rows) { if (r.flagged === true) flagged++; if (r.risk_index == null) noData++; if (r.care?.care_gap === true) gaps++ }
  return { total: rows.length, flagged, noData, gaps }
}
export const topCells = (rows: JoinedRow[], n = 10) => rows.filter(r => r.risk_index != null).sort((a, b) => (b.risk_index as number) - (a.risk_index as number) || a.cell.localeCompare(b.cell)).slice(0, n)
export function rankOf(rows: JoinedRow[], cell: string): number | null {
  const sorted = rows.filter(r => r.risk_index != null).sort((a, b) => (b.risk_index as number) - (a.risk_index as number) || a.cell.localeCompare(b.cell))
  const i = sorted.findIndex(r => r.cell === cell)
  return i < 0 ? null : i + 1
}
