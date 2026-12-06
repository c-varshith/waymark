import type { JoinedRow } from '../state/live'

export type CareFilters = { gapsOnly: boolean; emergencyOnly: boolean; minimumIndex: number | null }
export const CARE_DISTANCE_MAX_KM = 5.3
export function careDistancePercent(distanceKm: number | null, scaleKm = CARE_DISTANCE_MAX_KM): number | null {
  return distanceKm == null || scaleKm <= 0 ? null : Math.max(0, Math.min(100, distanceKm / scaleKm * 100))
}

/** Priority order is stable for a snapshot: priority descending, then cell id. */
export function rankCareRows(rows: JoinedRow[], filters: CareFilters): JoinedRow[] {
  return rows
    .filter(row => !filters.gapsOnly || row.care?.care_gap === true)
    .filter(row => !filters.emergencyOnly || row.care?.hospital_emergency === 'yes')
    .filter(row => filters.minimumIndex == null || (row.risk_index != null && row.risk_index >= filters.minimumIndex))
    .slice()
    .sort((a, b) => {
      const ap = a.care?.priority
      const bp = b.care?.priority
      if (ap == null && bp != null) return 1
      if (ap != null && bp == null) return -1
      if (ap != null && bp != null && ap !== bp) return bp - ap
      return a.cell.localeCompare(b.cell)
    })
}
