export type CellGeo = { id: string; center: [number, number]; bounds: [number, number, number, number] }
type Feature = { geometry?: { coordinates?: unknown }; properties?: { cell?: unknown; lat?: unknown; lon?: unknown } }
function walk(c: unknown, f: (x: number, y: number) => void) { if (Array.isArray(c) && typeof c[0] === 'number') f(c[0] as number, c[1] as number); else if (Array.isArray(c)) c.forEach(i => walk(i, f)) }
export function cellGeo(features: unknown[]): Map<string, CellGeo> {
  const out = new Map<string, CellGeo>()
  for (const raw of features) {
    const f = raw as Feature; const id = f.properties?.cell
    if (typeof id !== 'string') continue
    let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity
    walk(f.geometry?.coordinates, (x, y) => { w = Math.min(w, x); e = Math.max(e, x); s = Math.min(s, y); n = Math.max(n, y) })
    if (Number.isFinite(w)) {
      const lat = f.properties?.lat
      const lon = f.properties?.lon
      const center = typeof lon === 'number' && Number.isFinite(lon) && typeof lat === 'number' && Number.isFinite(lat) ? [lon, lat] as [number, number] : [(w + e) / 2, (s + n) / 2] as [number, number]
      out.set(id, { id, center, bounds: [w, s, e, n] })
    }
  }
  return out
}
export function allBounds(geo: Map<string, CellGeo>): [number, number, number, number] | null {
  let w = Infinity, s = Infinity, e = -Infinity, n = -Infinity
  for (const g of geo.values()) { w = Math.min(w, g.bounds[0]); s = Math.min(s, g.bounds[1]); e = Math.max(e, g.bounds[2]); n = Math.max(n, g.bounds[3]) }
  return Number.isFinite(w) ? [w, s, e, n] : null
}
