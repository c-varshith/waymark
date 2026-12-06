import type { ChangeEvent } from '../api/contracts'

/** Merge by event id, keep the newest first, and bound the client history. */
export function mergeChanges(existing: ChangeEvent[], incoming: ChangeEvent[], limit = 200): { events: ChangeEvent[]; added: ChangeEvent[] } {
  const ids = new Set(existing.map(event => event.id))
  const added = incoming.filter(event => !ids.has(event.id))
  const byId = new Map<number, ChangeEvent>()
  for (const event of [...existing, ...added]) byId.set(event.id, event)
  const events = [...byId.values()].sort((a, b) => b.id - a.id).slice(0, limit)
  const retained = new Set(events.map(event => event.id))
  return { events, added: added.filter(event => retained.has(event.id)) }
}
