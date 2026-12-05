import { describe, expect, it } from 'vitest'
import health from './fixtures/health.json'
import snapshot from './fixtures/ws_snapshot.json'

describe('saved smoke contracts', () => {
  it('contains health status and weather provenance', () => {
    expect(health.status).toBe('ok')
    expect(typeof health.weather.source).toBe('string')
    expect(typeof health.weather.is_live).toBe('boolean')
  })
  it('identifies a snapshot WebSocket message', () => {
    expect(snapshot.type).toBe('snapshot')
  })
})
