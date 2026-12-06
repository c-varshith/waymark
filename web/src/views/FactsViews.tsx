import { useEffect, useState } from 'react'
import type { ReactNode } from 'react'
import { plainError, request } from '../api/client'
import { formatHour, formatIndex, formatKm, formatNumber } from '../lib/format'
import { modeChip } from '../lib/status'
import type { Weather } from '../api/contracts'
import { Button, Chip, ErrorState, Skeleton } from '../ui/components'
import limits from '../api/limits.json'
import './facts.css'

type Card = {
  model_type: string; model_version: string; index_definition: string
  features: {group: string; label: string}[]
  test_results: {model_card_excerpt: string}
  limits: string[]; known_gaps: string[]; demo_role_notice: string
  data_sources: {id: string; source_url: string; license: string}[]
  care: {hospitals_used: number; hospital_table_rows: number; d75_km: number; maximum_distance_km: number; osm_snapshot_utc: string; close_pairs: {a_name: string; b_name: string; distance_m: number}[]}
  threshold: number; cell_count: number; replay_date_local: string; scenario_range: {start_utc: string; end_utc: string}
}
type Driver = {feature: string; label: string; contribution: number}
type Report = {
  title: string; cell: string
  snapshot: {mode: string; hour_utc: string; weather: Weather; replay_date_local: string | null}
  risk: {index: number|null; rank: number|null; of: number; threshold: number; flagged: boolean|null}
  care: {hospital_name: string|null; hospital_emergency: string|null; hospital_km: number|null; care_gap: boolean|null; d75_km: number|null}
  prompts: {text: string}[]; drivers: {top_positive: Driver[]; top_negative: Driver[]}; limits: string[]
}
function useFacts<T>(path: string, decode: (v: unknown) => T) {
  const [data,setData] = useState<T|null>(null)
  const [error,setError] = useState('')
  const [attempt,retry] = useState(0)
  useEffect(() => {
    const ctl = new AbortController()
    setData(null); setError('')
    request(path,null,ctl.signal).then(response => {
      if (response.status !== 'ok') throw Error('The server returned no facts.')
      if (!ctl.signal.aborted) setData(decode(response.data))
    }).catch(e => { if (!ctl.signal.aborted) setError(plainError(e)) })
    return () => ctl.abort()
  },[path,decode,attempt])
  return {data,error,retry: () => retry(n => n+1)}
}
function parseCard(raw: unknown) {
  const c = raw as Card
  if (!Array.isArray(c?.limits) || !Array.isArray(c?.features) || !Array.isArray(c?.known_gaps) || !Array.isArray(c?.data_sources) || !Array.isArray(c?.care?.close_pairs) || !c.scenario_range || typeof c.test_results?.model_card_excerpt !== 'string') throw Error('Model card incomplete.')
  return c
}
function parseReport(raw: unknown) {
  const r=raw as Report
  if (!r?.snapshot?.weather || !r.risk || !r.care || !Array.isArray(r.drivers?.top_positive) || !Array.isArray(r.drivers?.top_negative) || !Array.isArray(r.prompts) || !Array.isArray(r.limits)) throw Error('Cell report incomplete.')
  return r
}
function Section({title,children}:{title:string;children:ReactNode}) {return <section><h2>{title}</h2>{children}</section>}
function Limits({items}:{items:string[]}) {return <Section title="Limits"><ul className="fact-limits">{items.map(s=><li key={s}>{s}</li>)}</ul></Section>}
function Excerpt({value}:{value:string}) {
  return <>{value.trim().split(/\n\s*\n/).map((block,i)=>{
    if (block.startsWith('|')) {
      const rows=block.split('\n').filter(line=>!line.startsWith('|---')).map(line=>line.slice(1,-1).split('|').map(s=>s.trim()))
      return <div key={i} className="table-wrap"><table className="table"><thead><tr>{rows[0].map(h=><th scope="col" key={h}>{h}</th>)}</tr></thead><tbody>{rows.slice(1).map(row=><tr key={row[0]}>{row.map((v,j)=><td key={j}>{v}</td>)}</tr>)}</tbody></table></div>
    }
    return block.startsWith('### ') ? <h3 key={i}>{block.slice(4)}</h3> : <p key={i}>{block}</p>
  })}</>
}
export function AboutView() {
  const {data:c,error,retry}=useFacts('/api/model/card',parseCard)
  return <article className="facts"><h1>About WAYMARK</h1><p>Explore relative road risk and access to listed hospitals in Houston.</p>
    <Limits items={c?.limits ?? limits}/>
    {error ? <ErrorState title="Model card unavailable" message={error} onRetry={retry}/> : !c ? <Skeleton label="Loading model card"/> : <>
      <Section title="How the index works"><p>{c.model_type} uses {Array.from(new Set(c.features.map(f=>f.group))).map(group=>group+' ('+c.features.filter(f=>f.group===group).map(f=>f.label).join(', ')+')').join('; ')}. {c.index_definition}</p><p>{c.cell_count} cells · Threshold {c.threshold} · Model {c.model_version}</p></Section>
      <Section title="Hospital access"><p>{c.care.hospitals_used} hospitals used from {c.care.hospital_table_rows} entries. D75 {c.care.d75_km} km. Maximum distance {c.care.maximum_distance_km} km. OSM snapshot {c.care.osm_snapshot_utc}.</p>{c.known_gaps.map(s=><p key={s}>{s}</p>)}<ul>{c.care.close_pairs.map(p=><li key={p.a_name}>{p.a_name} and {p.b_name} · {p.distance_m} m</li>)}</ul></Section>
      <Section title="Data sources and licences"><ul>{c.data_sources.map(s=><li key={s.id}><a href={s.source_url}>{s.id.replaceAll('_',' ')}</a> · {s.license}</li>)}</ul></Section>
      <Section title="Demo settings"><p>{c.demo_role_notice} Saved Houston day {c.replay_date_local}, from {c.scenario_range.start_utc} to {c.scenario_range.end_utc}.</p></Section>
      <Section title="Measured results"><Excerpt value={c.test_results.model_card_excerpt}/></Section>
    </>}</article>
}
const flag=(value:boolean|null)=>value==null?'—':value?'Yes':'No'
export function ReportView({cell,at}:{cell:string;at:string|null}) {
  const path='/api/report/'+encodeURIComponent(cell)+'?'+(at ? 'at='+encodeURIComponent(at)+'&' : '')
  const {data:r,error,retry}=useFacts(path+'format=json',parseReport)
  if(error)return <ErrorState title="Report unavailable" message={error} onRetry={retry}/>
  if(!r)return <Skeleton label="Loading cell report"/>
  const chip=modeChip(r.snapshot.mode,r.snapshot.weather)
  return <main className="facts print-report"><nav aria-label="Report controls"><a className="btn" href={'#/map?cell='+encodeURIComponent(cell)+(at?'&at='+encodeURIComponent(at):'')}>Back to map</a><Button onClick={()=>window.print()}>Print</Button>{['md','json'].map(fmt=><a key={fmt} className="btn" href={path+'format='+fmt+'&download=1'}>Download {fmt==='md'?'Markdown':'JSON'}</a>)}</nav>
  <header><h1>{r.title}</h1><p>{cell} · {formatHour(r.snapshot.hour_utc)}</p><Chip kind={chip.kind}>{chip.label}</Chip> {r.snapshot.weather.stale && <Chip kind="stale">STALE</Chip>} {r.snapshot.replay_date_local && <span>Saved Houston day {r.snapshot.replay_date_local}</span>}</header>
  <Section title="Relative risk"><p>Index {formatIndex(r.risk.index)} · Rank {r.risk.rank??'—'} of {r.risk.of} · Threshold {r.risk.threshold} · Flagged {r.snapshot.weather.stale?'—':flag(r.risk.flagged)}</p></Section>
  <Section title="Hospital access"><p>{r.care.hospital_name??'—'} · {formatKm(r.care.hospital_km)} straight-line · Emergency tag {r.care.hospital_emergency??'—'} · Care gap {flag(r.care.care_gap)} · D75 {formatNumber(r.care.d75_km,3)} km</p></Section>
  <Section title="Model drivers"><ul>{[...r.drivers.top_positive,...r.drivers.top_negative].map(d=><li key={d.feature}>{d.label} · {d.contribution>0?'+':''}{formatNumber(d.contribution,4)}</li>)}</ul></Section>
  <Section title="Things to check">{r.prompts.length ? <ul>{r.prompts.map(p=><li key={p.text}>{p.text}</li>)}</ul> : <p>No site checks listed for this cell.</p>}</Section>
  <Limits items={r.limits}/></main>
}
