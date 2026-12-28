import { useEffect, useRef, useState } from 'react'
import { cap, colorName, money } from '../text'
import type { Answer, Bi, Turn } from '../types'
import { Btn, Delta, Icon, Quote, useX } from './kit'
import { useDesk } from './store'

const WHY: Record<string, Bi> = {
  offline: { en: 'Open questions need live AI, which is off. The questions above and “Try a change” still work.', vi: 'Câu hỏi tự do cần AI trực tiếp, hiện đang tắt. Các câu gợi ý và “Thử thay đổi” vẫn dùng được.' },
  timeout: { en: 'The AI took too long. Try again, or use “Try a change”.', vi: 'AI phản hồi quá lâu. Thử lại, hoặc dùng “Thử thay đổi”.' },
  budget_exhausted: { en: 'The AI budget is used up. The questions above and “Try a change” still work.', vi: 'Đã hết ngân sách AI. Các câu gợi ý và “Thử thay đổi” vẫn dùng được.' },
  stale: { en: 'The order changed while this was being answered. Ask again.', vi: 'Đơn đổi trong lúc trả lời. Hỏi lại nhé.' },
}

/** Private to the merchant. Its own surface, its own colour, and no way to message the customer directly. */
export function Assistant({ full, onLeave }: { full?: boolean; onLeave?: () => void }) {
  const { conv, api, L, job, askError } = useDesk(), x = useX()
  const turns = conv.private, [q, setQ] = useState(''), [open, setOpen] = useState(false), [trying, setTrying] = useState(false), [asked, setAsked] = useState(''), box = useRef<HTMLDivElement>(null)
  const busy = job?.kind === 'asking'
  useEffect(() => { setOpen(false); setQ(''); setTrying(false) }, [conv.id])
  useEffect(() => { const el = box.current?.lastElementChild as HTMLElement | null; if (el && box.current) box.current.scrollTop = el.offsetTop - 8 }, [turns.length, open, busy, askError])
  const ask = async (t: string) => { if (!t.trim() || job) return; setAsked(t.trim()); setQ(''); setOpen(true); setTrying(false); if (!(await api.ask(conv.id, t.trim()))) setQ(t) }
  const show = full || (open && (turns.length > 0 || busy || !!askError)) || trying
  const starters = conv.starters.filter((s) => !turns.length || s.label.en !== turns[turns.length - 1].q.en).slice(0, full ? 3 : show ? 1 : 2)
  return (
    <section className={`asst ${full ? 'full' : ''} ${show ? 'show' : ''}`} aria-label={x('Private assistant', 'Trợ lý riêng')}>
      <header><Icon n="lock" s={16} />{!full && <h2>{x('Ask privately', 'Hỏi riêng')}</h2>}<span>{x('Only you can see this', 'Chỉ bạn thấy phần này')}</span>{!full && (turns.length > 0 || trying) && <Btn v="icon" aria-expanded={show} aria-label={show ? x('Hide answers', 'Thu gọn') : x('Show answers', 'Xem lại câu trả lời')} onClick={() => { setOpen(!show); setTrying(false) }}><span className={show ? '' : 'flip'}><Icon n="down" /></span></Btn>}</header>
      {trying ? <div className="talk"><Try onDone={() => { setTrying(false); setOpen(true) }} onCancel={() => setTrying(false)} /></div>
        : show && <div className="talk" ref={box} aria-live="polite">
          {turns.length === 0 && !busy && !askError && <p className="mute">{x('Ask about this order, your stock, or what would happen if something changed. Trying things here never changes the real order.', 'Hỏi về đơn này, tồn kho, hoặc thử xem nếu thay đổi thì sao. Hỏi thử ở đây không làm đổi đơn thật.')}</p>}
          {turns.map((t) => <div className="turn" key={t.key}><p className="q">{L(t.q)}</p>{t.old && <p className="mute">{x('Asked before the latest change', 'Hỏi trước thay đổi gần nhất')}</p>}<Reply t={t} onLeave={onLeave} /></div>)}
          {busy && <div className="turn" role="status"><p className="q">{asked}</p><span className="sk" /><span className="sk w60" /><button type="button" className="u" onClick={() => void api.stop(conv.id)}>{x('Stop', 'Dừng')}</button></div>}
          {askError && !busy && <div className="turn" role="alert"><p className="q">{asked}</p><p className="mute">{WHY[askError] ? L(WHY[askError]) : x('That couldn’t be answered safely from the shop’s records.', 'Chưa thể trả lời chắc chắn từ dữ liệu của shop.')}</p></div>}
        </div>}
      <div className="chips">{starters.map((s) => <button type="button" key={s.id} disabled={!!job} onClick={() => void ask(L(s.label))}>{L(s.label)}</button>)}{conv.order.lines.length > 0 && !trying && <button type="button" onClick={() => setTrying(true)}>{x('Try a change', 'Thử thay đổi')}</button>}</div>
      <form onSubmit={(e) => { e.preventDefault(); void ask(q) }}><input value={q} maxLength={1000} onChange={(e) => setQ(e.target.value)} placeholder={x('Ask about this order', 'Hỏi về đơn này')} aria-label={x('Ask your private assistant', 'Hỏi trợ lý riêng')} /><button type="submit" className="btn btn-lining round" disabled={!q.trim() || !!job} aria-label={x('Ask', 'Hỏi')}><Icon n="send" /></button></form>
    </section>
  )
}

/** A private calculator for "what if N of these became something else". No AI involved. */
function Try({ onDone, onCancel }: { onDone: () => void; onCancel: () => void }) {
  const { conv, view, api, L, lang, saving } = useDesk(), x = useX(), lines = conv.order.lines
  const [id, setId] = useState((lines.find((l) => conv.order.short.some((s) => s.sku === `${l.product}-${l.color}-${l.size}`)) ?? lines[0]).id), l = lines.find((k) => k.id === id) ?? lines[0]
  const p = view.shop.products.find((k) => k.id === l.product), short = conv.order.short.find((s) => s.sku === `${l.product}-${l.color}-${l.size}`)
  const [n, setN] = useState(short?.short ?? 1), [color, setColor] = useState(''), [size, setSize] = useState('')
  const ok = n >= 1 && n <= l.quantity && ((color && color !== l.color) || (size && size !== l.size))
  return <form className="try" onSubmit={async (e) => { e.preventDefault(); e.stopPropagation(); if (await api.trial(conv.id, { line: l.id, quantity: n, color: color || null, size: size || null })) onDone() }}>
    <h3>{x('What if some of these changed?', 'Nếu đổi một phần thì sao?')}</h3>
    <label className="f2">{x('Take', 'Lấy từ')}<select value={l.id} onChange={(e) => { setId(e.target.value); setColor(''); setSize('') }}>{lines.map((k) => <option key={k.id} value={k.id}>{L(k.label)}, {k.quantity}</option>)}</select></label>
    <label>{x('How many', 'Số lượng')}<input inputMode="numeric" value={n || ''} onChange={(e) => setN(Math.min(99999, +e.target.value.replace(/\D/g, '') || 0))} /></label>
    <label>{x('Make them', 'Đổi thành màu')}<select value={color} onChange={(e) => setColor(e.target.value)}><option value="">{x('Same colour', 'Giữ màu')}</option>{p?.colors.filter((c) => c !== l.color).map((c) => <option key={c} value={c}>{cap(colorName(c, lang))}</option>)}</select></label>
    <label className="f2">{x('Size', 'Size')}<select value={size} onChange={(e) => setSize(e.target.value)}><option value="">{x('Same size', 'Giữ size')}</option>{p?.sizes.filter((s) => s !== l.size).map((s) => <option key={s}>{s}</option>)}</select></label>
    {n > l.quantity && <p className="warn f2">{x(`There are only ${l.quantity}.`, `Chỉ có ${l.quantity}.`)}</p>}
    <div className="acts f2"><Btn type="submit" v="lining" disabled={!ok || saving}>{x('Work it out', 'Tính thử')}</Btn><Btn v="text" onClick={onCancel}>{x('Cancel', 'Thôi')}</Btn></div>
    <p className="mute f2">{x('The real order stays as it is.', 'Đơn thật vẫn giữ nguyên.')}</p>
  </form>
}

function Reply({ t: turn, onLeave }: { t: Turn; onLeave?: () => void }) {
  const { conv, api, L, lang: l, draft: now } = useDesk(), x = useX(), a: Answer = turn.a, t = a.trial
  const draft = (s: string) => { api.draft(conv.id, now ? `${now.trimEnd()}\n${s}` : s); api.toast({ text: { en: 'Added to your draft. Nothing was sent.', vi: 'Đã thêm vào nháp. Chưa gửi gì.' }, act: { label: { en: 'Undo', vi: 'Hoàn tác' }, run: () => api.draft(conv.id, now) } }); onLeave?.() }
  return (
    <div className="a">
      <p>{L(a.text)}</p>
      {t && <div className="trial"><h3>{x('Trying it out', 'Thử xem')}</h3>
        <ul>{t.diffs.map((d) => <li key={d.line}><span>{L(d.label)}</span>{d.from === d.to ? <mark>{d.note ? L(d.note) : ''}</mark> : <Delta from={d.from} to={d.to} />}</li>)}
          <li><span>{x('Goods', 'Tiền hàng')}</span><span>{t.goods_after === null ? x('not known', 'chưa rõ') : t.goods_after === t.goods_before ? x(`${money(t.goods_after, 'en')}, no change`, `${money(t.goods_after, 'vi')}, không đổi`) : money(t.goods_after, l)}</span></li><li><span>{x('Delivery', 'Giao hàng')}</span><span>{L(t.delivery)}</span></li></ul>
        <p className="mute">{x('The real order hasn’t changed. The customer has to agree first.', 'Đơn thật chưa đổi. Khách phải đồng ý trước.')}</p>
        {t.ask && !turn.old && <Btn v="lining" onClick={() => draft(t.ask![conv.voice.language])}>{x('Draft the question', 'Soạn câu hỏi cho khách')}</Btn>}</div>}
      {a.basis.length > 0 && <dl>{a.basis.map((b, i) => <div key={i}><dt>{L(b.label)}</dt><dd>{b.value ? L(b.value) : ''}{b.msg !== null && <button type="button" className="link" onClick={() => { onLeave?.(); setTimeout(() => api.trace([`m${b.msg}`]), onLeave ? 90 : 0) }}>{(() => { const e = conv.events.find((k) => k.id === `m${b.msg}`); return e?.type === 'message' ? <Quote>{e.text}</Quote> : null })()}</button>}</dd></div>)}</dl>}
      {a.unknown && <p className="unk"><Icon n="open" s={16} />{L(a.unknown)}</p>}
    </div>
  )
}
