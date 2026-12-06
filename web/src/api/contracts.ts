export type Weather = { source: string | null; is_live: boolean | null; stale: boolean | null; age_seconds: number | null }
export type ScoreRow = { cell: string; risk_index: number | null; flagged: boolean | null }
export type CareRow = ScoreRow & { hospital_km: number | null; hospital_id: string | null; hospital_name: string | null; hospital_emergency: string | null; care_gap: boolean | null; priority: number | null }
export type Scores = { snapshot_id: number | null; mode: string; hour_utc: string | null; weather: Weather; threshold: number | null; flagged_count: number | null; scores: ScoreRow[] }
export type CareGaps = { snapshot_id: number | null; mode: string; hour_utc: string | null; weather: Weather; d75_km: number | null; threshold: number | null; care_gap_count: number | null; cells: CareRow[] }
export type Meta = { snapshot_id: number | null; hour_utc: string | null; state: string; weather: Weather; flagged_count: number | null; care_gap_count: number | null; next_score_utc: string | null }
export type ExplainContribution = { feature: string; label: string; value: number; contribution: number; direction: 'raises' | 'lowers' }
export type ExplainPrompt = { feature: string; text: string }
export type Explain = { cell: string; mode: string; model_version: string; weather: Weather; risk_index: number | null; flagged: boolean | null; unit: string; contributions: ExplainContribution[]; prompts: ExplainPrompt[]; caveat: string }
export type ChangeKind = 'newly_flagged' | 'cleared' | 'care_gap_opened' | 'care_gap_closed' | 'riser'
export type ChangeEvent = { id: number; snapshot_id: number; hour_utc: string; kind: ChangeKind; cell: string; risk_before: number | null; risk_after: number | null; delta: number | null; hospital_name: string | null; hospital_km: number | null }
export type ChangesSummary = { flagged_count: number | null; flagged_delta: number | null; care_gap_count: number | null; care_gap_delta: number | null; newly_flagged: number; cleared: number; event_ids: number[] }
export type Message = { type: 'snapshot'; snapshot_id: number | null; scores: Scores; care_gaps: CareGaps; changes_summary: ChangesSummary | null } | { type: 'status'; state: string; weather: Weather } | { type: 'heartbeat'; snapshot_id: number | null }

type ObjectValue = Record<string, unknown>
function object(value: unknown, path: string): ObjectValue { if (!value || typeof value !== 'object' || Array.isArray(value)) throw new Error(`Invalid ${path}: expected object`); return value as ObjectValue }
function field<T>(o: ObjectValue, key: string, type: 'string' | 'number' | 'boolean', nullable = false): T { const v = o[key]; if ((v === null && nullable) || (typeof v === type && (type !== 'number' || Number.isFinite(v)))) return v as T; throw new Error(`Invalid ${key}: expected ${type}${nullable ? ' or null' : ''}`) }
function optional<T>(o: ObjectValue, key: string, type: 'string' | 'number' | 'boolean'): T | null { return o[key] === undefined ? null : field<T>(o, key, type, true) }
function rows(o: ObjectValue, key: string): unknown[] { if (!Array.isArray(o[key])) throw new Error(`Invalid ${key}: expected array`); return o[key] }
export function parseWeather(v: unknown): Weather { const o = object(v, 'weather'); return { source: field(o, 'source', 'string', true), is_live: field(o, 'is_live', 'boolean', true), stale: field(o, 'stale', 'boolean', true), age_seconds: field(o, 'age_seconds', 'number', true) } }
function parseScore(v: unknown): ScoreRow { const o = object(v, 'score row'); return { cell: field(o, 'cell', 'string'), risk_index: field(o, 'risk_index', 'number', true), flagged: field(o, 'flagged', 'boolean', true) } }
function parseCare(v: unknown): CareRow { const o = object(v, 'care row'); return { ...parseScore(v), hospital_km: field(o, 'hospital_km', 'number', true), hospital_id: field(o, 'hospital_id', 'string', true), hospital_name: field(o, 'hospital_name', 'string', true), hospital_emergency: field(o, 'hospital_emergency', 'string', true), care_gap: field(o, 'care_gap', 'boolean', true), priority: field(o, 'priority', 'number', true) } }
function snapshot(v: unknown) { const o = object(v, 'snapshot'); return { o, snapshot_id: field<number | null>(o, 'snapshot_id', 'number', true), mode: field<string>(o, 'mode', 'string'), hour_utc: field<string | null>(o, 'hour_utc', 'string', true), weather: parseWeather(o.weather) } }
export function parseScores(v: unknown): Scores { const { o, ...base } = snapshot(v); return { ...base, threshold: optional(o, 'threshold', 'number'), flagged_count: optional(o, 'flagged_count', 'number'), scores: rows(o, 'scores').map(parseScore) } }
export function parseCareGaps(v: unknown): CareGaps { const { o, ...base } = snapshot(v); return { ...base, d75_km: optional(o, 'd75_km', 'number'), threshold: optional(o, 'threshold', 'number'), care_gap_count: optional(o, 'care_gap_count', 'number'), cells: rows(o, 'cells').map(parseCare) } }
export function parseMeta(v: unknown): Meta { const o = object(v, 'meta'); return { snapshot_id: field(o, 'snapshot_id', 'number', true), hour_utc: field(o, 'hour_utc', 'string', true), state: field(o, 'state', 'string'), weather: parseWeather(o.weather), flagged_count: field(o, 'flagged_count', 'number', true), care_gap_count: field(o, 'care_gap_count', 'number', true), next_score_utc: optional(o, 'next_score_utc', 'string') } }
export function parseExplain(v: unknown): Explain {
  const o = object(v, 'explain')
  const contributions = rows(o, 'contributions').map(item => {
    const row = object(item, 'contribution')
    const direction = field<'raises' | 'lowers'>(row, 'direction', 'string')
    if (direction !== 'raises' && direction !== 'lowers') throw new Error('Invalid direction')
    return { feature: field<string>(row, 'feature', 'string'), label: field<string>(row, 'label', 'string'), value: field<number>(row, 'value', 'number'), contribution: field<number>(row, 'contribution', 'number'), direction }
  })
  if (contributions.length !== 13 || new Set(contributions.map(row => row.feature)).size !== 13) throw new Error('Invalid contributions: expected 13 unique features')
  const prompts = rows(o, 'prompts').map(item => { const row = object(item, 'prompt'); return { feature: field<string>(row, 'feature', 'string'), text: field<string>(row, 'text', 'string') } })
  return { cell: field<string>(o, 'cell', 'string'), mode: field<string>(o, 'mode', 'string'), model_version: field<string>(o, 'model_version', 'string'), weather: parseWeather(o.weather), risk_index: field<number | null>(o, 'risk_index', 'number', true), flagged: field<boolean | null>(o, 'flagged', 'boolean', true), unit: field<string>(o, 'unit', 'string'), contributions, prompts, caveat: field<string>(o, 'caveat', 'string') }
}
export function parseChange(v: unknown): ChangeEvent {
  const o = object(v, 'change')
  const kind = field<string>(o, 'kind', 'string')
  if (!['newly_flagged', 'cleared', 'care_gap_opened', 'care_gap_closed', 'riser'].includes(kind)) throw new Error(`Invalid change kind: ${kind}`)
  return { id: field(o, 'id', 'number'), snapshot_id: field(o, 'snapshot_id', 'number'), hour_utc: field(o, 'hour_utc', 'string'), kind: kind as ChangeKind, cell: field(o, 'cell', 'string'), risk_before: field(o, 'risk_before', 'number', true), risk_after: field(o, 'risk_after', 'number', true), delta: field(o, 'delta', 'number', true), hospital_name: field(o, 'hospital_name', 'string', true), hospital_km: field(o, 'hospital_km', 'number', true) }
}
export function parseChanges(v: unknown): ChangeEvent[] { const o = object(v, 'changes'); return rows(o, 'events').map(parseChange) }
export function parseChangesSummary(v: unknown): ChangesSummary {
  const o = object(v, 'changes summary')
  return { flagged_count: field(o, 'flagged_count', 'number', true), flagged_delta: field(o, 'flagged_delta', 'number', true), care_gap_count: field(o, 'care_gap_count', 'number', true), care_gap_delta: field(o, 'care_gap_delta', 'number', true), newly_flagged: field(o, 'newly_flagged', 'number'), cleared: field(o, 'cleared', 'number'), event_ids: rows(o, 'event_ids').map(id => { if (typeof id !== 'number' || !Number.isInteger(id)) throw new Error('Invalid event id'); return id }) }
}
export function parseHealth(v: unknown) { const o = object(v, 'health'); return { status: field<string>(o, 'status', 'string'), mode: field<string>(o, 'mode', 'string'), weather: parseWeather(o.weather) } }
export function parseCells(v: unknown) { const o = object(v, 'cells'); if (field<string>(o, 'type', 'string') !== 'FeatureCollection') throw new Error('Invalid cells type'); return rows(o, 'features').map(item => { const f = object(item, 'feature'); const p = object(f.properties, 'properties'); field<string>(p, 'cell', 'string'); object(f.geometry, 'geometry'); return f }) }
export function parseHospitals(v: unknown) { const o = object(v, 'hospitals'); return rows(o, 'hospitals').map(item => { const h = object(item, 'hospital'); field<string>(h, 'id', 'string'); field<string | null>(h, 'name', 'string', true); field<number>(h, 'lat', 'number'); field<number>(h, 'lon', 'number'); return h }) }
export function parseMessage(v: unknown): Message { const o = object(v, 'message'); const type = field<string>(o, 'type', 'string'); field<number>(o, 'schema', 'number'); if (type === 'snapshot') return { type, snapshot_id: field(o, 'snapshot_id', 'number', true), scores: parseScores(o.scores), care_gaps: parseCareGaps(o.care_gaps), changes_summary: o.changes_summary == null ? null : parseChangesSummary(o.changes_summary) }; if (type === 'status') return { type, state: field(o, 'state', 'string'), weather: parseWeather(o.weather) }; if (type === 'heartbeat') return { type, snapshot_id: field(o, 'snapshot_id', 'number', true) }; throw new Error(`Unknown message type: ${type}`) }

export type Hospital = { id: string; name: string | null; lat: number; lon: number; emergency: string | null }
export function toHospitals(v: unknown): Hospital[] { return parseHospitals(v).map(h => ({ id: h.id as string, name: h.name as string | null, lat: h.lat as number, lon: h.lon as number, emergency: typeof h.emergency === 'string' ? h.emergency : null })) }
