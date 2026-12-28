/** Small shared pieces. */
import { useEffect, useRef, useState, type ButtonHTMLAttributes, type ReactNode } from 'react'
import { COLORS } from '../text'
import type { Bi } from '../types'
import { useStore } from './store'

export const useX = () => { const { lang } = useStore(); return (en: string, vi: string) => (lang === 'vi' ? vi : en) }
export function useMedia(q: string) {
  const [on, set] = useState(() => matchMedia(q).matches)
  useEffect(() => { const m = matchMedia(q), f = () => set(m.matches); f(); m.addEventListener('change', f); return () => m.removeEventListener('change', f) }, [q])
  return on
}

const P: Record<string, ReactNode> = {
  lock: <><rect x="4.5" y="9" width="11" height="7.5" rx="1.5" /><path d="M7 9V6.5a3 3 0 0 1 6 0V9" /></>,
  search: <><circle cx="8.8" cy="8.8" r="5" /><path d="m12.6 12.6 3.9 3.9" /></>,
  plus: <path d="M10 4v12M4 10h12" />, minus: <path d="M4 10h12" />,
  back: <path d="M12 4.5 6.5 10l5.5 5.5" />, down: <path d="m5 7.5 5 5 5-5" />, close: <path d="m5 5 10 10M15 5 5 15" />,
  check: <path d="m4.5 10.5 3.6 3.6 7.4-8" />, alert: <><path d="M10 3.6 17 16H3z" /><path d="M10 8.2v3.6M10 13.9v.1" /></>,
  open: <circle cx="10" cy="10" r="5.6" strokeDasharray="3 2.4" />, clock: <><circle cx="10" cy="10" r="6.4" /><path d="M10 6.4V10l2.4 1.6" /></>,
  copy: <><rect x="7" y="7" width="9" height="9.5" rx="1.5" /><path d="M13 7V5a1.5 1.5 0 0 0-1.5-1.5h-6A1.5 1.5 0 0 0 4 5v6.5A1.5 1.5 0 0 0 5.5 13H7" /></>,
  edit: <path d="m4 16 .7-3.3L13 4.4l2.6 2.6-8.3 8.3zM11.4 6l2.6 2.6" />, more: <><circle cx="4.8" cy="10" r=".9" fill="currentColor" /><circle cx="10" cy="10" r=".9" fill="currentColor" /><circle cx="15.2" cy="10" r=".9" fill="currentColor" /></>,
  send: <path d="M10 16V4.5M5 9.2l5-4.9 5 4.9" />, undo: <path d="M7 4.5 3.8 7.7 7 11M4 7.7h7.6a4 4 0 0 1 0 8H8" />,
  pin: <path d="M7 3.5h6l-1 5 2.5 2.5h-9L8 8.5zM10 11v5.5" />, list: <path d="M4 5.5h12M4 10h12M4 14.5h12" />, play: <path d="M6.5 4.5v11l8.5-5.5z" />,
  doc: <><path d="M5 3.5h6.5L15 7v9.5H5z" /><path d="M7.5 10h5M7.5 13h5" /></>,
}
export const Icon = ({ n, s = 20 }: { n: keyof typeof P | string; s?: number }) => <svg className="ic" width={s} height={s} viewBox="0 0 20 20" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">{P[n]}</svg>

type BP = ButtonHTMLAttributes<HTMLButtonElement> & { v?: 'main' | 'soft' | 'text' | 'icon' | 'lining' | 'dark'; icon?: string }
export const Btn = ({ v = 'soft', icon, children, className = '', ...p }: BP) => <button type="button" className={`btn btn-${v} ${className}`} {...p}>{icon && <Icon n={icon} s={18} />}{children}</button>

/** The two o's are shirt buttons. */
export const Wordmark = () => (
  <span className="mark" role="img" aria-label="Second Look">
    <span aria-hidden="true">Second L</span>
    <svg viewBox="0 0 25 12" aria-hidden="true"><g fill="none" stroke="currentColor" strokeWidth="1.7"><circle cx="6" cy="6" r="4.9" /><circle cx="18.6" cy="6" r="4.9" /></g><g fill="currentColor"><circle cx="4.4" cy="6" r="1" /><circle cx="7.6" cy="6" r="1" /><circle cx="17" cy="6" r="1" /><circle cx="20.2" cy="6" r="1" /></g></svg>
    <span aria-hidden="true">k</span>
  </span>
)

const given = (name: string) => { const w = name.trim().split(/\s+/); return /^(anh|chị|chi|cô|chú|em|bạn|bác|dì)$/iu.test(w[0]) && w[1] ? w[1] : w[0] }
export const Avatar = ({ name, s = 38 }: { name: string; s?: number }) => <span className="avatar" style={{ width: s, height: s }} aria-hidden="true">{[...given(name).normalize('NFC')].slice(0, 2).join('')}</span>

/** A fabric swatch with a pinked edge. The colour name is always written beside it. */
export const Swatch = ({ color }: { color: string | null }) => <span className={`swatch ${!color || !COLORS[color] ? 'none' : ''}`} aria-hidden="true"><i style={color && COLORS[color] ? { background: COLORS[color].hex } : undefined} /></span>

/** Old number struck through, new number marked. Screen readers hear "from 5 to 7". */
export function Delta({ from, to }: { from: number | null; to: number | null }) {
  const x = useX()
  return <span className="delta">{from !== null && <><span className="sr">{x('from', 'từ')} {from} {x('to', 'thành')} {to ?? 0}</span><s aria-hidden="true">{from}</s></>}<mark aria-hidden={from !== null}>{to ?? 0}</mark></span>
}

export function Sheet({ open, onClose, title, children, tone, wide }: { open: boolean; onClose: () => void; title: ReactNode; children: ReactNode; tone?: 'lining'; wide?: boolean }) {
  const ref = useRef<HTMLDialogElement>(null), x = useX()
  useEffect(() => { const d = ref.current!; if (open && !d.open) d.showModal(); if (!open && d.open) d.close() }, [open])
  return (
    <dialog ref={ref} className={`sheet ${tone ?? ''} ${wide ? 'wide' : ''}`} onClose={onClose} onClick={(e) => { if (e.target === ref.current) onClose() }}>
      {open && <div className="sheet-in"><header className="sheet-head"><h2>{title}</h2><Btn v="icon" aria-label={x('Close', 'Đóng')} onClick={onClose}><Icon n="close" /></Btn></header>{children}</div>}
    </dialog>
  )
}

/** Popover menu. Arrow keys, Escape and click-away all work. */
export function Menu({ label, icon, text, items, up, v = 'icon' }: { label: string; icon: string; text?: string; up?: boolean; v?: BP['v']; items: ({ label: string; sub?: string; run: () => void; off?: boolean } | 'line')[] }) {
  const [open, set] = useState(false), box = useRef<HTMLDivElement>(null), btn = useRef<HTMLButtonElement>(null)
  const list = () => [...(box.current?.querySelectorAll<HTMLButtonElement>('[role=menuitem]:not(:disabled)') ?? [])]
  useEffect(() => {
    if (!open) return
    list()[0]?.focus()
    const out = (e: Event) => { if (!box.current?.contains(e.target as Node)) set(false) }
    document.addEventListener('pointerdown', out); return () => document.removeEventListener('pointerdown', out)
  }, [open])
  const key = (e: React.KeyboardEvent) => {
    if (!open) return
    const l = list(), i = l.indexOf(document.activeElement as HTMLButtonElement)
    if (e.key === 'Escape') { e.stopPropagation(); set(false); btn.current?.focus() }
    if (e.key === 'ArrowDown') { e.preventDefault(); l[(i + 1) % l.length]?.focus() }
    if (e.key === 'ArrowUp') { e.preventDefault(); l[(i - 1 + l.length) % l.length]?.focus() }
    if (e.key === 'Tab') set(false)
  }
  return (
    <div className="menu" ref={box} onKeyDown={key}>
      <button ref={btn} type="button" className={`btn btn-${v}`} aria-haspopup="menu" aria-expanded={open} aria-label={text ? undefined : label} title={text ? undefined : label} onClick={() => set(!open)}>{text}<Icon n={icon} s={text ? 16 : 20} /></button>
      {open && <div className={`menu-list ${up ? 'up' : ''}`} role="menu" aria-label={label}>{items.map((it, i) => it === 'line' ? <hr key={i} /> : <button key={i} type="button" role="menuitem" disabled={it.off} onClick={() => { set(false); btn.current?.focus(); it.run() }}>{it.label}{it.sub && <small>{it.sub}</small>}</button>)}</div>}
    </div>
  )
}
export const Quote = ({ children }: { children: ReactNode }) => <q className="quote">{children}</q>
export type { Bi }
