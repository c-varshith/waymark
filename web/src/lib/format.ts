const DASH = '—'
const ok = (v: number | null | undefined): v is number => v != null && Number.isFinite(v)
const zone = (timeZone: string, opts: Intl.DateTimeFormatOptions, d: Date) => new Intl.DateTimeFormat('en-US', { timeZone, ...opts }).format(d)
const parse = (v: string | null | undefined) => { if (!v) return null; const d = new Date(v); return Number.isNaN(d.getTime()) ? null : d }

export const formatNumber = (value: number | null | undefined, digits = 1) => ok(value) ? value.toFixed(digits) : DASH
export const formatIndex = (value: number | null | undefined) => formatNumber(value, 1)
export const formatKm = (value: number | null | undefined) => ok(value) ? `${value.toFixed(1)} km` : DASH
export const formatInt = (value: number | null | undefined) => ok(value) ? String(Math.round(value)) : DASH

/** "1:00 PM Houston / 7:00 PM UTC" */
export function formatHour(value: string | null | undefined) {
  const d = parse(value)
  if (!d) return DASH
  const o: Intl.DateTimeFormatOptions = { dateStyle: 'medium', timeStyle: 'short' }
  return `${zone('America/Chicago', o, d)} Houston / ${zone('UTC', o, d)} UTC`
}
/** Short clock pair for the status bar: "1:00 PM" and "19:00 UTC" */
export function hourParts(value: string | null | undefined): { local: string; utc: string } | null {
  const d = parse(value)
  if (!d) return null
  return { local: zone('America/Chicago', { hour: 'numeric', minute: '2-digit' }, d), utc: `${zone('UTC', { hour: '2-digit', minute: '2-digit', hour12: false }, d)} UTC` }
}
export function formatAge(seconds: number | null | undefined) {
  if (!ok(seconds)) return DASH
  if (seconds < 90) return `${Math.round(seconds)} s`
  if (seconds < 5400) return `${Math.round(seconds / 60)} min`
  return `${(seconds / 3600).toFixed(1)} h`
}
/** Countdown to a UTC timestamp; dash if unknown, "due" once passed. */
export function formatCountdown(until: string | null | undefined, now = Date.now()) {
  const d = parse(until)
  if (!d) return DASH
  const s = Math.floor((d.getTime() - now) / 1000)
  if (s <= 0) return 'due'
  return s < 3600 ? `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}` : `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min`
}
export function relativeTime(value: string | null | undefined, now = Date.now()) {
  const d = parse(value)
  if (!d) return DASH
  const s = Math.max(0, Math.round((now - d.getTime()) / 1000))
  return s < 10 ? 'just now' : s < 60 ? `${s} s ago` : s < 3600 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`
}
/** Compact but distinguishable cell id; keeping eleven leading characters separates adjacent Houston cells. */
export const shortCell = (id: string) => id.length > 14 ? `${id.slice(0, 11)}…${id.slice(-3)}` : id
