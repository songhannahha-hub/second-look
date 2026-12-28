import { useEffect, useRef, useState } from 'react'
import { clock, plain, weekday } from '../text'
import type { Bi, Row } from '../types'
import { Avatar, Btn, Icon, Menu, Wordmark, useX } from './kit'
import { useDesk } from './store'

const GROUPS: Record<Row['group'], Bi> = { reply: { en: 'Waiting for your reply', vi: 'Đang chờ bạn trả lời' }, check: { en: 'Yours to check', vi: 'Bạn cần kiểm tra' }, waiting: { en: 'Waiting for customer', vi: 'Chờ khách' }, done: { en: 'Done', vi: 'Xong' } }
const ORDER: Row['group'][] = ['reply', 'check', 'waiting', 'done']

/** Accent-insensitive highlight. Positions are mapped back through the original letters. */
function Hit({ text, q }: { text: string; q: string }) {
  const ch = Array.from(text.normalize('NFC')), folded: string[] = [], at: number[] = []
  ch.forEach((c, i) => { for (const f of plain(c)) { folded.push(f); at.push(i) } })
  const i = folded.join('').indexOf(q)
  if (i < 0) return <>{text}</>
  const a = at[i], b = at[i + q.length - 1] + 1, from = Math.max(0, a - 18)
  return <>{from > 0 && '…'}{ch.slice(from, a).join('')}<b className="hit">{ch.slice(a, b).join('')}</b>{ch.slice(b).join('')}</>
}

export function Inbox({ onOpen, onNew, onAbout, rail, onExpand }: { onOpen: () => void; onNew: () => void; onAbout: () => void; rail?: boolean; onExpand?: () => void }) {
  const { view, sel, api, L, lang, drafts } = useDesk(), x = useX()
  const rows = view.inbox
  const [q, setQ] = useState(''), [tab, setTab] = useState<'all' | Row['group']>('all')
  const [hits, setHits] = useState<{ q: string; list: { id: string; name: boolean; message: number | null; text: string | null }[]; bad?: boolean } | null>(null), turn = useRef(0)
  const query = q.trim()
  useEffect(() => {
    if (!query) { setHits(null); return }
    const n = ++turn.current
    // Only the newest search may answer, however slowly earlier ones return.
    const t = setTimeout(() => api.search(query).then((r) => n === turn.current && setHits({ q: query, list: r.hits })).catch(() => n === turn.current && setHits({ q: query, list: [], bad: true })), 140)
    return () => clearTimeout(t)
  }, [query, view.version])
  const count = (g: Row['group']) => rows.filter((r) => r.group === g).length
  const day = (at: string) => (at.slice(0, 10) >= view.shop.today ? clock(at) : weekday(at, lang))
  const open = (r: Row, msg?: number | null) => { void api.select(r.id); onOpen(); if (msg !== undefined && msg !== null) setTimeout(() => api.trace([`m${msg}`]), 120) }
  const item = (r: Row, h?: { name: boolean; message: number | null; text: string | null }) => {
    const draft = drafts[r.id] ? !!drafts[r.id].text.trim() : r.draft
    return (
      <li key={r.id}>
        <button type="button" className={`row ${r.group} ${sel === r.id ? 'on' : ''} ${r.unread ? 'unread' : ''}`} aria-current={sel === r.id ? 'true' : undefined} title={rail ? r.name : undefined} onClick={() => open(r, h && !h.name ? h.message : undefined)}>
          <Avatar name={r.name} />
          {rail && <span className="sr">{r.name}, {L(r.status)}</span>}
          {rail && r.group === 'reply' && <i className="dot" />}
          {!rail && <span className="row-b">
            <span className="row-1"><span className="row-n">{h ? <Hit text={r.name} q={plain(query)} /> : r.name}</span>{r.pinned && <span className="row-pin" title={x('Pinned', 'Đã ghim')}><Icon n="pin" s={14} /><span className="sr">{x('Pinned', 'Đã ghim')}</span></span>}{r.at && <time>{day(r.at)}</time>}</span>
            <span className="row-2">{h?.text ? <Hit text={h.text} q={plain(query)} /> : r.preview ? <>{r.from === 'merchant' && x('You: ', 'Bạn: ')}{r.preview}</> : x('No messages yet', 'Chưa có tin nhắn')}</span>
            <span className="row-3">{draft && <span className="row-d">{x('Draft saved', 'Có bản nháp')}</span>}<span className={`row-s ${r.score >= 90 ? 'hot' : ''}`}>{L(r.status)}</span>{!!r.unread && <span className="count" aria-label={x(`${r.unread} unread`, `${r.unread} tin chưa đọc`)}>{r.unread}</span>}</span>
          </span>}
        </button>
      </li>
    )
  }
  if (rail) return (
    <nav className="inbox rail" aria-label={x('Conversations', 'Hội thoại')}>
      <Btn v="icon" aria-label={x('Search and all conversations', 'Tìm và xem tất cả')} title={x('Search', 'Tìm')} onClick={onExpand}><Icon n="search" /></Btn>
      <ul>{rows.map((r) => item(r))}</ul>
      <Btn v="icon" aria-label={x('New conversation', 'Hội thoại mới')} title={x('New conversation', 'Hội thoại mới')} onClick={onNew}><Icon n="plus" /></Btn>
    </nav>
  )
  return (
    <nav className="inbox" aria-label={x('Conversations', 'Hội thoại')}>
      <header className="inbox-h"><Wordmark /><span className="grow" />
        <button type="button" className="btn btn-text lang" onClick={() => api.setLang(lang === 'en' ? 'vi' : 'en')} lang={lang === 'en' ? 'vi' : 'en'}>{lang === 'en' ? 'Tiếng Việt' : 'English'}</button>
        <Menu label={x('More', 'Thêm')} icon="more" items={[{ label: x('What’s real here', 'Phần nào là thật'), run: onAbout }, { label: x('Restart the demo', 'Bắt đầu lại từ đầu'), sub: x('Starts a fresh fictional shop', 'Mở lại shop hư cấu mới'), run: () => void api.restart() }]} />
      </header>
      <div className="find"><Icon n="search" s={18} /><input type="search" value={q} onChange={(e) => setQ(e.target.value)} placeholder={x('Search names and messages', 'Tìm tên, tin nhắn')} aria-label={x('Search names and messages', 'Tìm tên, tin nhắn')} /></div>
      {!query && <div className="tabs" role="group" aria-label={x('Filter', 'Lọc')}>{(['all', ...ORDER] as const).map((g) => <button key={g} type="button" aria-pressed={tab === g} onClick={() => setTab(g)}>{{ all: x('All', 'Tất cả'), reply: x('Reply', 'Trả lời'), check: x('Check', 'Kiểm tra'), waiting: x('Waiting', 'Chờ'), done: x('Done', 'Xong') }[g]}{g !== 'all' && count(g) > 0 && <span>{count(g)}</span>}</button>)}</div>}
      <div className="rows" aria-live={query ? 'polite' : undefined}>
        {query ? !hits ? <p className="none">{x('Searching…', 'Đang tìm…')}</p>
          : hits.bad ? <p className="none" role="alert">{x('Search isn’t available right now.', 'Hiện chưa tìm được.')}</p>
            : hits.list.length ? <><h2>{x(`${hits.list.length} found`, `Tìm thấy ${hits.list.length}`)}</h2><ul>{rows.flatMap((r) => { const h = hits.list.find((k) => k.id === r.id); return h ? [item(r, h)] : [] })}</ul></>
              : <div className="none"><p>{x(`Nothing matches “${hits.q}”.`, `Không có gì khớp với “${hits.q}”.`)}</p><p>{x('You can search with or without accents, in Vietnamese or English.', 'Gõ có dấu hay không dấu đều được, tiếng Việt hoặc tiếng Anh.')}</p><Btn onClick={() => setQ('')}>{x('Clear search', 'Xóa tìm kiếm')}</Btn></div>
          : ORDER.filter((g) => tab === 'all' || tab === g).map((g) => { const l = rows.filter((r) => r.group === g); return l.length ? <section key={g}>{tab === 'all' && <h2>{L(GROUPS[g])}</h2>}<ul>{l.map((r) => item(r))}</ul></section> : tab === g ? <div className="none" key={g}><p>{g === 'done' ? x('Confirmed and cancelled orders appear here.', 'Đơn đã chốt hoặc đã hủy sẽ nằm ở đây.') : g === 'reply' ? x('Nobody is waiting for a reply.', 'Không có khách nào đang chờ trả lời.') : g === 'check' ? x('Nothing to check right now.', 'Hiện không có gì cần kiểm tra.') : x('You’re not waiting on anyone.', 'Bạn không chờ khách nào.')}</p></div> : null })}
      </div>
      <footer className="inbox-f"><Btn icon="plus" onClick={onNew}>{x('New conversation', 'Hội thoại mới')}</Btn></footer>
    </nav>
  )
}
