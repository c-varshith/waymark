import { useEffect, useId, useRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode } from 'react'

export function Button({ variant = 'secondary', loading = false, children, disabled, ...props }: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'quiet' | 'danger'; loading?: boolean }) {
  return <button className={`button button--${variant}`} disabled={disabled || loading} aria-busy={loading || undefined} {...props}>{loading ? 'Loading…' : children}</button>
}
export function Chip({ tone = 'stale', icon, children }: { tone?: 'live' | 'replay' | 'scenario' | 'stale' | 'error'; icon: string; children: ReactNode }) {
  return <span className={`chip chip--${tone}`}><span aria-hidden="true">{icon}</span> {children}</span>
}
export function Panel({ title, children, id }: { title: string; children: ReactNode; id?: string }) {
  return <section className="panel" aria-label={title} id={id}><h2>{title}</h2>{children}</section>
}
export function Stat({ label, value, detail }: { label: string; value: ReactNode; detail?: string }) {
  return <div className="stat"><span>{label}</span><strong>{value ?? '—'}</strong>{detail && <small>{detail}</small>}</div>
}
export function Banner({ tone = 'info', children }: { tone?: 'info' | 'warning' | 'error'; children: ReactNode }) {
  return <div className={`banner banner--${tone}`} role={tone === 'error' ? 'alert' : 'status'}>{children}</div>
}
export function Skeleton({ label = 'Loading data' }: { label?: string }) {
  return <div role="status" aria-label={label}><span className="skeleton"/><span className="skeleton skeleton--short"/></div>
}
export function EmptyState({ children }: { children: ReactNode }) { return <div className="state"><strong>Nothing to show</strong><p>{children}</p></div> }
export function ErrorState({ children, onRetry }: { children: ReactNode; onRetry: () => void }) { return <div className="state"><strong>Could not load data</strong><p>{children}</p><Button onClick={onRetry}>Retry</Button></div> }
export function Tabs({ tabs, selected, onSelect }: { tabs: string[]; selected: number; onSelect: (index: number) => void }) {
  const id = useId()
  return <><div role="tablist" aria-label="Example views" className="tabs">{tabs.map((tab, index) => <button key={tab} role="tab" id={`${id}-tab-${index}`} aria-controls={`${id}-panel-${index}`} aria-selected={selected === index} tabIndex={selected === index ? 0 : -1} onClick={() => onSelect(index)} onKeyDown={(event) => {
    let next = index
    if (event.key === 'ArrowRight') next = (index + 1) % tabs.length
    else if (event.key === 'ArrowLeft') next = (index + tabs.length - 1) % tabs.length
    else if (event.key === 'Home') next = 0
    else if (event.key === 'End') next = tabs.length - 1
    else return
    event.preventDefault(); onSelect(next); document.getElementById(`${id}-tab-${next}`)?.focus()
  }}>{tab}</button>)}</div>{tabs.map((tab, index) => <div key={tab} role="tabpanel" id={`${id}-panel-${index}`} aria-labelledby={`${id}-tab-${index}`} hidden={selected !== index} tabIndex={0}>{tab} panel</div>)}</>
}
export function Switch({ label, checked, onChange, disabled = false }: { label: string; checked: boolean; onChange: (value: boolean) => void; disabled?: boolean }) {
  return <label className="switch"><input type="checkbox" role="switch" checked={checked} disabled={disabled} onChange={event => onChange(event.target.checked)} /><span className="switch__track" aria-hidden="true"/><span>{label}: {checked ? 'On' : 'Off'}</span></label>
}
export function Range({ label, value, onChange, disabled = false }: { label: string; value: number; onChange: (value: number) => void; disabled?: boolean }) {
  return <label className="range">{label}: <output>{value}</output><input type="range" min="0" max="100" value={value} disabled={disabled} onChange={event => onChange(Number(event.target.value))} /></label>
}
export function Table({ headers, rows }: { headers: string[]; rows: ReactNode[][] }) {
  return <div className="table-wrap"><table><thead><tr>{headers.map(header => <th scope="col" key={header}>{header}</th>)}</tr></thead><tbody>{rows.map((row, i) => <tr key={i}>{row.map((cell, j) => <td key={j}>{cell ?? '—'}</td>)}</tr>)}</tbody></table></div>
}
export function Modal({ open, onClose, title, children, drawer = false }: { open: boolean; onClose: () => void; title: string; children: ReactNode; drawer?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null)
  const heading = useId()
  useEffect(() => {
    const dialog = ref.current
    if (!dialog) return
    if (open && !dialog.open) dialog.showModal()
    if (!open && dialog.open) dialog.close()
  }, [open])
  return <dialog ref={ref} className={drawer ? 'modal modal--drawer' : 'modal'} aria-labelledby={heading} onClose={onClose} onKeyDown={event => {
    if (event.key !== 'Tab') return
    const controls = Array.from(event.currentTarget.querySelectorAll<HTMLElement>('button:not(:disabled), input:not(:disabled), select:not(:disabled), textarea:not(:disabled), a[href], [tabindex]:not([tabindex="-1"])'))
    if (controls.length === 0) { event.preventDefault(); return }
    const first = controls[0], last = controls[controls.length - 1]
    if (event.shiftKey && document.activeElement === first) { event.preventDefault(); last.focus() }
    else if (!event.shiftKey && document.activeElement === last) { event.preventDefault(); first.focus() }
  }}><h2 id={heading}>{title}</h2>{children}<Button onClick={onClose}>Close</Button></dialog>
}
export function Toast({ message }: { message: string }) { return <div className="toast-region" role="status" aria-live="polite">{message && <div className="toast">✓ {message}</div>}</div> }
