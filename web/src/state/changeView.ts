import type { ChangeEvent } from '../api/contracts'

export type ChangeFilter = 'all' | 'flags' | 'care'
const groups = { newly_flagged: 'flags', cleared: 'flags', care_gap_opened: 'care', care_gap_closed: 'care', riser: 'other' } as const

export function visibleChanges(events: ChangeEvent[], filter: ChangeFilter) {
  return filter === 'all' ? events : events.filter(event => groups[event.kind] === filter)
}
