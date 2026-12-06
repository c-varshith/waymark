export type LocationState = { view: string; cell: string | null; at?: string | null }
export const VIEWS = ['map', 'care', 'actions', 'ledger', 'about'] as const
export function parseHash(hash: string): LocationState {
  const [path, query = ''] = hash.replace(/^#\/?/, '').split('?')
  const params = new URLSearchParams(query)
  return { view: path || 'map', cell: params.get('cell'), at: params.get('at') }
}
export function makeHash(value: LocationState): string {
  const params = new URLSearchParams()
  if (value.cell) params.set('cell', value.cell)
  if (value.at) params.set('at', value.at)
  const query = params.toString()
  return `#/${encodeURIComponent(value.view)}${query ? `?${query}` : ''}`
}
