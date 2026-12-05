export type LocationState = { view: string; cell: string | null }
export const VIEWS = ['map', 'care', 'actions', 'ledger', 'about'] as const
export function parseHash(hash: string): LocationState {
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?')
  return { view: path || 'map', cell: new URLSearchParams(query).get('cell') }
}
export function makeHash(value: LocationState): string {
  const params = new URLSearchParams()
  if (value.cell) params.set('cell', value.cell)
  const query = params.toString()
  return `#/${encodeURIComponent(value.view)}${query ? `?${query}` : ''}`
}
