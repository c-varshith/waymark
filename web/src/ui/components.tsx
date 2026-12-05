import { createContext, useCallback, useContext, useId, useMemo, useRef, useState } from 'react'
import type { ButtonHTMLAttributes, KeyboardEvent, ReactNode } from 'react'
import { Icon } from './icons'
import type { IconName } from './icons'
import { useFocusTrap } from './focus'
import type { ChipKind } from '../lib/status'

/* ---------- Button ---------- */
type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: 'primary' | 'secondary' | 'quiet' | 'danger'; small?: boolean; icon?: IconName; loading?: boolean }
export function Button({ variant = 'secondary', small, icon, loading, className = '', children, disabled, type = 'button', ...rest }: ButtonProps) {
  const cls = ['btn', variant !== 'secondary' && `btn--${variant}`, small && 'btn--small', !children && 'btn--icon', className].filter(Boolean).join(' ')
  return <button type={type} className={cls} disabled={disabled || loading} aria-busy={loading || undefined} {...rest}>{loading ? <Icon name="loader" spin /> : icon && <Icon name={icon} />}{children}</button>
}

/* ---------- Chip: always an icon and a word ---------- */
const chipIcon: Record<ChipKind, IconName> = { live: 'radio', replay: 'clock', scenario: 'flask', fixture: 'info', stale: 'hourglass', pass: 'check', flagged: 'flag', gap: 'hospital', neutral: 'dot' }
export function Chip({ kind, children, title }: { kind: ChipKind; children: ReactNode; title?: string }) {
  return <span className={`chip chip--${kind}`} title={title}><Icon name={chipIcon[kind]} />{children}</span>
}

/* ---------- Panel, Stat ---------- */
export function Panel({ title, actions, children, flush, className = '', id }: { title?: string; actions?: ReactNode; children: ReactNode; flush?: boolean; className?: string; id?: string }) {
  const uid = useId()
  return <section className={`panel${flush ? ' panel--flush' : ''} ${className}`} aria-labelledby={title ? `${uid}-t` : undefined} id={id}>
    {(title || actions) && <header className="panel__head">{title && <h2 className="panel__title" id={`${uid}-t`}>{title}</h2>}{actions}</header>}
    <div className="panel__body">{children}</div>
  </section>
}
export function Stat({ label, value, hint, tone = 'asphalt' }: { label: string; value: ReactNode; hint?: ReactNode; tone?: 'asphalt' | 'green' | 'yellow' | 'steel' | 'brick' | 'grey' }) {
  return <div className={`stat stat--${tone}`}><span className="stat__label">{label}</span><strong className="stat__value">{value}</strong>{hint && <span className="stat__hint">{hint}</span>}</div>
}

/* ---------- Banner ---------- */
export function Banner({ tone = 'info', title, children, action }: { tone?: 'info' | 'warning' | 'error'; title?: string; children?: ReactNode; action?: ReactNode }) {
  return <div className={`banner banner--${tone}`} role={tone === 'error' ? 'alert' : 'status'}>
    <span className="banner__icon"><Icon name={tone === 'info' ? 'info' : 'alert'} /></span>
    <div className="banner__body">{title && <span className="banner__title">{title}</span>}{children && <span>{children}</span>}</div>
    {action && <div className="banner__action">{action}</div>}
  </div>
}

/* ---------- Skeleton, EmptyState, ErrorState ---------- */
export function Skeleton({ lines = 3, block, label = 'Loading' }: { lines?: number; block?: boolean; label?: string }) {
  return <div role="status" aria-label={label}>{block ? <span className="skeleton skeleton--block" /> : Array.from({ length: lines }, (_, i) => <span key={i} className={`skeleton${i === lines - 1 ? ' skeleton--short' : ''}`} />)}<span className="sr-only">{label}…</span></div>
}
export function EmptyState({ title, children, icon = 'info', action }: { title: string; children?: ReactNode; icon?: IconName; action?: ReactNode }) {
  return <div className="state"><span className="state__icon"><Icon name={icon} size={26} /></span><p className="state__title">{title}</p>{children && <p className="state__text">{children}</p>}{action}</div>
}
export function ErrorState({ title = 'Could not load this', message, onRetry }: { title?: string; message: string; onRetry?: () => void }) {
  return <div className="state state--error" role="alert"><span className="state__icon"><Icon name="alert" size={26} /></span><p className="state__title">{title}</p><p className="state__text">{message}</p>{onRetry && <Button icon="refresh" onClick={onRetry}>Retry</Button>}</div>
}

/* ---------- Tabs (roving tabindex, arrow keys) ---------- */
export function Tabs({ tabs, value, onChange, label }: { tabs: { id: string; label: string }[]; value: string; onChange: (id: string) => void; label: string }) {
  const uid = useId()
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const onKey = (event: KeyboardEvent, index: number) => {
    const next = event.key === 'ArrowRight' ? index + 1 : event.key === 'ArrowLeft' ? index - 1 : event.key === 'Home' ? 0 : event.key === 'End' ? tabs.length - 1 : null
    if (next == null) return
    event.preventDefault()
    const target = (next + tabs.length) % tabs.length
    onChange(tabs[target].id); refs.current[target]?.focus()
  }
  return <div className="tabs" role="tablist" aria-label={label}>{tabs.map((tab, i) =>
    <button key={tab.id} ref={el => { refs.current[i] = el }} role="tab" className="tab" id={`${uid}-${tab.id}`} aria-selected={value === tab.id} aria-controls={`${uid}-p-${tab.id}`} tabIndex={value === tab.id ? 0 : -1} onClick={() => onChange(tab.id)} onKeyDown={e => onKey(e, i)}>{tab.label}</button>)}</div>
}
export const tabPanelProps = (uidBase: string, id: string) => ({ role: 'tabpanel', className: 'tabpanel', id: `${uidBase}-p-${id}`, 'aria-labelledby': `${uidBase}-${id}` })

/* ---------- Switch ---------- */
export function Switch({ checked, onChange, label, disabled }: { checked: boolean; onChange: (v: boolean) => void; label: string; disabled?: boolean }) {
  return <button type="button" role="switch" aria-checked={checked} className="switch" disabled={disabled} onClick={() => onChange(!checked)}><span className="switch__track" aria-hidden="true" />{label}</button>
}

/* ---------- Range slider ---------- */
export function Range({ label, value, min, max, step = 1, onChange, valueText, disabled }: { label: string; value: number; min: number; max: number; step?: number; onChange: (v: number) => void; valueText?: string; disabled?: boolean }) {
  const id = useId()
  return <div className="range"><div className="range__head"><label htmlFor={id}>{label}</label><span>{valueText ?? value}</span></div>
    <input id={id} type="range" min={min} max={max} step={step} value={value} disabled={disabled} aria-valuetext={valueText} onChange={e => onChange(Number(e.target.value))} /></div>
}

/* ---------- Table ---------- */
export type Column<T> = { key: string; header: string; render: (row: T) => ReactNode; numeric?: boolean }
export function Table<T>({ caption, columns, rows, rowKey }: { caption: string; columns: Column<T>[]; rows: T[]; rowKey: (row: T) => string }) {
  return <div className="table-wrap" tabIndex={0} role="region" aria-label={caption}><table className="table"><caption className="sr-only">{caption}</caption>
    <thead><tr>{columns.map(c => <th key={c.key} scope="col" className={c.numeric ? 'num' : undefined}>{c.header}</th>)}</tr></thead>
    <tbody>{rows.map(r => <tr key={rowKey(r)}>{columns.map(c => <td key={c.key} className={c.numeric ? 'num' : undefined}>{c.render(r)}</td>)}</tr>)}</tbody></table></div>
}

/* ---------- Dialog and Drawer (focus trap, Escape, focus return) ---------- */
type SheetProps = { open: boolean; onClose: () => void; title: string; children: ReactNode; footer?: ReactNode }
function Sheet({ open, onClose, title, children, footer, kind }: SheetProps & { kind: 'dialog' | 'drawer' }) {
  const ref = useFocusTrap<HTMLDivElement>(open, onClose)
  const uid = useId()
  if (!open) return null
  return <div className={`overlay overlay--${kind}`} onMouseDown={e => { if (e.target === e.currentTarget) onClose() }}>
    <div ref={ref} className={`sheet sheet--${kind}`} role="dialog" aria-modal="true" aria-labelledby={`${uid}-t`} tabIndex={-1}>
      <header className="sheet__head"><h2 id={`${uid}-t`}>{title}</h2><Button variant="quiet" icon="x" aria-label="Close" onClick={onClose} /></header>
      <div className="sheet__body">{children}</div>{footer && <footer className="sheet__foot">{footer}</footer>}
    </div></div>
}
export const Dialog = (p: SheetProps) => <Sheet {...p} kind="dialog" />
export const Drawer = (p: SheetProps) => <Sheet {...p} kind="drawer" />

/* ---------- Toast (aria-live region) ---------- */
type Toast = { id: number; text: string; tone: 'info' | 'error' }
const ToastContext = createContext<(text: string, tone?: 'info' | 'error') => void>(() => {})
export const useToast = () => useContext(ToastContext)
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<Toast[]>([])
  const next = useRef(1)
  const push = useCallback((text: string, tone: 'info' | 'error' = 'info') => {
    const id = next.current++
    setItems(list => [...list.slice(-2), { id, text, tone }])
    setTimeout(() => setItems(list => list.filter(t => t.id !== id)), 5000)
  }, [])
  const value = useMemo(() => push, [push])
  return <ToastContext.Provider value={value}>{children}
    <div className="toasts" aria-live="polite" aria-atomic="false">{items.map(t => <div key={t.id} className={`toast toast--${t.tone}`}><Icon name={t.tone === 'error' ? 'alert' : 'check'} /><span>{t.text}</span></div>)}</div></ToastContext.Provider>
}
