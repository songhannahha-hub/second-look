import { useEffect, useRef, useState } from 'react'
import { addDays, cap, colorName, dayLabel, money, num } from '../text'
import type { EditLine, Line, OrderView, Requirement } from '../types'
import { Btn, Delta, Icon, Quote, Swatch, useX } from './kit'
import { ReadStep } from './ReadStep'
import { useDesk } from './store'

export const areaName = (a: string | null, x: (en: string, vi: string) => string) => (a === 'city' ? x('in the city', 'nội thành') : a === 'province' ? x('outside the city', 'tỉnh') : a ?? '')

/** A number that only the customer's or the merchant's action can change. */
export function Order({ inSheet, onReply }: { inSheet?: boolean; onReply?: () => void }) {
  const { conv, view, api, job, focusMsg, L, lang: l } = useDesk(), x = useX(), o = conv.order
  const [open, setOpen] = useState<string | null>(null), [adding, setAdding] = useState(false), [all, setAll] = useState(false)
  useEffect(() => { setOpen(null); setAdding(false); setAll(false) }, [conv.id])
  useEffect(() => { setOpen(null) }, [conv.events.length])
  const isFirst = o.live.length > 0 && o.live.every((d) => d.from === null), n = o.lines.reduce((k, z) => k + z.quantity, 0)
  const left = o.requirements.filter((r) => !r.ok), okd = o.requirements.filter((r) => r.ok)
  const go = (ids: string[], line?: string) => { onReply?.(); setTimeout(() => api.trace(ids, line), onReply ? 90 : 0) }
  const pickLine = (k: Line) => { const on = open === k.id; setOpen(on ? null : k.id); setAdding(false); if (on) api.clearTrace(); else api.trace(k.sources.map((s) => `m${s}`), k.id) }
  const addBtn = o.status !== 'cancelled' && !adding && <Btn v="text" icon="plus" className="add" onClick={() => { setAdding(true); setOpen(null) }}>{x('Add item', 'Thêm món')}</Btn>
  const urgent = ['read', 'change', 'cancel', 'po', 'aftersales', 'cancelled'].includes(o.next)
  const fix = () => { const bad = o.missing[0]?.line ?? o.unsold[0] ?? (o.lines.length === 1 ? o.lines[0].id : null); if (bad) { setOpen(bad); setAdding(false) } else setAdding(true) }
  // A new decision starts at the top, even when the panel was scrolled down to the checklist.
  const panel = useRef<HTMLDivElement>(null), due = urgent ? `${conv.id} ${o.next} ${conv.pending?.message ?? ''}` : ''
  useEffect(() => { if (due) panel.current?.scrollTo({ top: 0 }) }, [due])
  const step = <Step key={`${conv.id}${o.next}${conv.pending?.message ?? ''}`} onReply={onReply} onEdit={fix} />
  const status = { cancelled: x('Cancelled', 'Đã hủy'), review: x('Needs review', 'Cần xem lại'), confirmed: x('Confirmed', 'Đã chốt'), draft: o.lines.length ? x('Draft', 'Nháp') : '' }[o.status]
  const units = new Set(o.lines.map((k) => k.unit)), word = units.size === 1 && o.lines[0]?.unit === 'bộ' ? x(n === 1 ? 'set' : 'sets', 'bộ') : x(n === 1 ? 'item' : 'items', 'món'), m = o.money
  return (
    <section className={`order ${job?.kind === 'reading' ? 'reading' : ''} ${o.status}`} aria-label={x('Order', 'Đơn hàng')} aria-busy={job?.kind === 'reading'}>
      <div className="order-s" ref={panel}>
        {!inSheet && <header className="order-h"><h2>{x('Order', 'Đơn hàng')}</h2>{status && <span className={`st ${o.status === 'review' ? 'warn' : o.status}`}>{o.status === 'confirmed' && <Icon n="check" s={16} />}{status}</span>}<span className="grow" />{addBtn}</header>}
        {inSheet && status && <p className={`st ${o.status === 'review' ? 'warn' : o.status}`}>{status}</p>}
        {urgent && step}
        {o.status === 'review' && o.agreed_total !== null && <p className="agreed">{x(`They agreed to ${money(o.agreed_total, 'en')} earlier. That yes no longer covers this order.`, `Trước đó khách đồng ý ${money(o.agreed_total, 'vi')}. Lời đồng ý đó không còn áp dụng cho đơn này.`)}</p>}
        {!o.lines.length && !adding ? <div className="none"><p>{o.support.length ? x('No new order here. This is about something already delivered.', 'Chưa có đơn mới. Khách đang nói về hàng đã nhận.') : x('Nothing ordered yet. Items appear here as the customer mentions them.', 'Chưa có món nào. Khách nhắc món gì, món đó hiện ở đây.')}</p>{conv.past?.map((p) => <p key={p.code}>{x('Earlier: ', 'Đơn trước: ')}{p.code}, {p[l]}.</p>)}</div>
          : <ul className="lines">
            {o.lines.map((k) => {
              const pr = view.shop.products.find((p) => p.id === k.product), c = m.lines[k.id], d = o.live.find((z) => z.line === k.id), short = o.short.find((z) => z.sku === `${k.product}-${k.color}-${k.size}`), ns = o.unsold.includes(k.id), miss = o.missing.find((z) => z.line === k.id)?.what ?? []
              const lit = focusMsg && (focusMsg.line === k.id || (!focusMsg.line && k.sources.some((z) => focusMsg.ids.includes(`m${z}`))))
              return (
                <li key={k.id} className={`line ${open === k.id ? 'open' : ''} ${lit ? 'lit' : ''}`} data-line={k.id}>
                  <button type="button" className="line-b" aria-expanded={open === k.id} onClick={() => pickLine(k)}>
                    <Swatch color={k.color} />
                    <span className="l-n"><b>{pr ? L(pr.name) : k.product ?? x('Unknown item', 'Chưa rõ món')}</b><span>{k.color ? cap(colorName(k.color, l)) : <em>{x('colour?', 'màu?')}</em>}, {k.size ? `size ${k.size}` : <em>{x('size?', 'size?')}</em>}</span></span>
                    <span className="l-q"><span className="l-c">{d && !isFirst && d.from !== d.to ? <Delta from={d.from} to={k.quantity} /> : <b>{num(k.quantity, l)}</b>} <span className="unit">{L(k.unit_label)}</span></span><small>{c ? money(c.sum, l) : '–'}</small></span>
                  </button>
                  {(short || ns || k.corrected) && <p className="l-w">{ns ? <span className="warn"><Icon n="alert" s={15} />{x('The shop doesn’t sell this', 'Shop không bán món này')}</span> : short?.ready ? <span className="mute">{x(`${short.have} on the shelf, ${short.short} ready ${short.ready.en}`, `Kho có ${short.have}, ${short.short} xong ${short.ready.vi}`)}</span> : short ? <span className="warn"><Icon n="alert" s={15} />{x(`${short.have} on the shelf, ${num(short.short, l)} short`, `Kho có ${short.have}, thiếu ${num(short.short, l)}`)}</span> : null}{k.corrected && <span className="mute">{x('Corrected by you', 'Bạn đã sửa')}</span>}</p>}
                  {open === k.id && <div className="l-x">
                    <div className="ev">{[...new Set(k.sources)].map((i) => { const e = conv.events.find((z) => z.id === `m${i}`); return e?.type === 'message' ? <button type="button" key={i} onClick={() => go([`m${i}`], k.id + '#')}><Quote>{e.text}</Quote><time>{e.at.slice(11, 16)}</time></button> : null })}
                      {k.corrected && <p className="mute">{x('Then corrected by you', 'Sau đó bạn sửa')}</p>}
                      {c && <p className="mute">{num(k.quantity, l)} × {money(c.unit, l)}{c.tier ? x(`, wholesale from ${c.from}`, `, giá sỉ từ ${c.from}`) : x(`, wholesale from ${c.from}`, `, giá lẻ, sỉ từ ${c.from}`)}</p>}</div>
                    <LineEditor line={k} missing={miss} onDone={() => { setOpen(null); api.clearTrace() }} onSave={(e) => void api.correct(conv.id, e)} />
                  </div>}
                </li>
              )
            })}
            {o.live.filter((d) => d.to === null).map((d) => <li key={d.line} className="line gone"><span className="l-n"><s>{L(d.label)}, {d.from}</s><span>{x('Removed', 'Đã bỏ')}</span></span></li>)}
          </ul>}
        {adding ? <div className="line open"><div className="l-x"><LineEditor onDone={() => setAdding(false)} onSave={(e) => void api.correct(conv.id, e)} /></div></div> : inSheet && addBtn}

        {o.lines.length > 0 && <dl className="sums">
          <div><dt>{num(n, l)} {word}</dt><dd>{m.goods === null ? <em>{x('not known', 'chưa rõ')}</em> : money(m.goods, l)}</dd></div>
          {m.discount > 0 && <div><dt>{x('Discount', 'Giảm giá')}</dt><dd>−{money(m.discount, l)}</dd></div>}
          <div><dt>{o.area ? x(`Shipping ${areaName(o.area, x)}`, `Ship ${areaName(o.area, x)}`) : x('Shipping', 'Phí ship')}{m.shipping !== null && (o.trips?.length ?? 1) > 1 && m.per_trip && m.shipping > m.per_trip ? x(`, ${o.trips!.length} trips`, `, ${o.trips!.length} chuyến`) : ''}</dt><dd>{m.shipping === 0 ? x('free', 'miễn phí') : m.shipping !== null ? money(m.shipping, l) : m.per_trip ? <em>{money(m.per_trip, l)} {x('per trip', 'mỗi chuyến')}</em> : <em>{x('needs an address', 'cần địa chỉ')}</em>}</dd></div>
          <div className="tot"><dt>{x('Total', 'Tổng')}</dt><dd>{m.total === null ? <em>{x('not final', 'chưa đủ')}</em> : money(m.total, l)}</dd></div>
        </dl>}
        {o.trips && o.lines.length > 0 && <div className="trips">{o.trips.map((t) => <p key={t.day}><b>{num(t.qty, l)}</b> <span>{x('on', 'giao')} {L(t.label)}</span>{t.late && <span className="warn">{x('after the date they asked for', 'trễ hơn ngày khách cần')}</span>}</p>)}</div>}

        {!urgent && step}

        {(o.lines.length > 0 || left.length > 0) && o.status !== 'cancelled' && <div className="checks" id="checks">
          {(o.status !== 'confirmed' || left.length > 0) && o.lines.length > 0 && <h3>{left.length ? x('Before you can confirm', 'Trước khi chốt đơn') : x('Everything is settled', 'Đã xong hết')}</h3>}
          <ul>{left.map((r, i) => <Check key={r.id + i} r={r} go={go} />)}{(all || (!left.length && o.status !== 'confirmed') ? okd : []).map((r, i) => <Check key={'ok' + r.id + i} r={r} go={go} />)}</ul>
          {o.permission && <p className={`mute perm ${o.permission.state}`}><Icon n={o.permission.state === 'granted' ? 'check' : 'alert'} s={15} /><span>{L(o.permission.label)}. {o.permission.msg !== null && <button type="button" className="u" onClick={() => go([`m${o.permission!.msg}`])}>{x('See where', 'Xem tin')}</button>}</span></p>}
          {o.released.map((r, i) => <p key={i} className="mute">{r.gone ? x('No longer applies, they removed the items: ', 'Không còn áp dụng, khách đã bỏ món: ') : x('They dropped a condition: ', 'Khách đã bỏ điều kiện: ')}{L(r.label)} <button type="button" className="u" onClick={() => go([`m${r.msg}`])}>{x('See where', 'Xem tin')}</button></p>)}
          {o.fallback && left.some((r) => ['by', 'before', 'no_extra_fee', 'free_shipping', 'single'].includes(r.id)) && <p className="warn note">{x('They said to cancel if this can’t be met.', 'Khách nói nếu không đáp ứng được thì hủy.')}</p>}
          {(left.length > 0 || o.status === 'confirmed') && okd.length > 0 && <button type="button" className="link u" aria-expanded={all} onClick={() => setAll(!all)}>{all ? x('Hide what’s settled', 'Ẩn mục đã xong') : x(`Show ${okd.length} settled`, `Xem ${okd.length} mục đã xong`)}</button>}
        </div>}
      </div>
    </section>
  )
}

export function ConfirmBar() {
  const { conv, api, saving } = useDesk(), x = useX(), o = conv.order
  if (!o.lines.length || o.status === 'cancelled' || o.status === 'confirmed') return null
  return <div className="cbar">{o.can_confirm ? <Btn v="main" icon="check" className="wide" disabled={saving} onClick={() => void api.act(conv.id, 'confirm')}>{x(`Confirm order, ${money(o.money.total ?? 0, 'en')}`, `Chốt đơn, ${money(o.money.total ?? 0, 'vi')}`)}</Btn> : <button type="button" className="left" onClick={() => document.getElementById('checks')?.scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' })}>{x(`${o.left} ${o.left === 1 ? 'thing' : 'things'} left before you can confirm`, `Còn ${o.left} mục trước khi chốt đơn`)}</button>}</div>
}

function Check({ r, go }: { r: Requirement; go: (ids: string[]) => void }) {
  const { conv, api, L } = useDesk(), x = useX()
  const e = r.msg === null ? undefined : conv.events.find((k) => k.id === `m${r.msg}`)
  const quote = e?.type === 'message' ? e.text : null, q = r.id === 'question', answered = q && conv.events.some((k) => k.type === 'message' && k.from === 'merchant' && k.index > r.msg!)
  const maybe = q && conv.likely_answered.includes(r.index!)
  const settle = async (ok: boolean): Promise<void> => {
    const v = await api.settle(conv.id, r.msg!, ok)
    if (v === 'cue') api.toast({ tone: 'warn', text: { en: 'That message seems to set a condition. Mark it settled only if you’ve dealt with it.', vi: 'Tin đó có vẻ có điều kiện. Chỉ đánh dấu xong nếu bạn đã xử lý.' }, act: { label: { en: 'It’s dealt with', vi: 'Đã xử lý' }, run: () => void settle(true) } })
  }
  return <li className={`ck ${r.ok ? 'ok' : ''}`}><Icon n={r.ok ? 'check' : 'open'} s={18} /><div>
    <p><span className="sr">{r.ok ? x('Settled: ', 'Xong: ') : x('Open: ', 'Còn mở: ')}</span>{q ? x('They asked: ', 'Khách hỏi: ') : ''}{L(r.label)}</p>
    {r.detail && <p className="mute">{L(r.detail)}</p>}
    {quote && !r.ok && r.id !== 'read' && <button type="button" className="link" onClick={() => go([`m${r.msg}`])}><Quote>{quote}</Quote></button>}
    {answered && <button type="button" className="link u" onClick={() => void api.post(conv.id, 'answered', { question: r.index })}>{maybe ? x('Your last message seems to answer this. Mark it answered', 'Tin vừa rồi có vẻ đã trả lời. Đánh dấu xong') : x('I already answered this', 'Đã trả lời rồi')}</button>}
    {r.id === 'unresolved' && <button type="button" className="link u" onClick={() => void settle(false)}>{x('This is settled', 'Phần này đã xong')}</button>}
  </div></li>
}

export function LineEditor({ line, missing = [], onDone, onSave, plain }: { line?: EditLine; missing?: string[]; onDone: () => void; onSave: (e: EditLine) => void; plain?: boolean }) {
  const { view, L, lang } = useDesk(), x = useX(), list = view.shop.products
  const [pid, setPid] = useState(line?.product && list.some((p) => p.id === line.product) ? line.product : list[0].id), p = list.find((k) => k.id === pid)!
  const [color, setColor] = useState(line?.color && p.colors.includes(line.color) ? line.color : ''), [size, setSize] = useState(line?.size ?? ''), [qty, setQty] = useState(line?.quantity ?? 1)
  const make = (n: number): EditLine => ({ id: line?.id ?? null, product: pid, color: color || null, size: size || null, quantity: n })
  const same = !!line && line.product === pid && (line.color ?? '') === color && (line.size ?? '') === size && line.quantity === qty
  const save = () => { onSave(make(qty)); onDone() }
  const body = <>
      <label className="f2">{x('Item', 'Món')}<select value={pid} onChange={(e) => { const k = list.find((z) => z.id === e.target.value)!; setPid(k.id); if (!k.colors.includes(color)) setColor(''); if (!k.sizes.includes(size)) setSize('') }}>{list.map((k) => <option key={k.id} value={k.id}>{L(k.name)}</option>)}</select></label>
      <label className={missing.includes('color') ? 'need' : ''}>{x('Colour', 'Màu')}<select value={color} onChange={(e) => setColor(e.target.value)}><option value="">{x('Not known', 'Chưa rõ')}</option>{p.colors.map((c) => <option key={c} value={c}>{cap(colorName(c, lang))}</option>)}</select></label>
      <label className={missing.includes('size') ? 'need' : ''}>{x('Size', 'Size')}<select value={size} onChange={(e) => setSize(e.target.value)}><option value="">{x('Not known', 'Chưa rõ')}</option>{p.sizes.map((c) => <option key={c}>{c}</option>)}</select></label>
      <div className="step" role="group" aria-label={x('Quantity', 'Số lượng')}><button type="button" aria-label={x('One fewer', 'Bớt một')} disabled={qty <= 1} onClick={() => setQty(qty - 1)}><Icon n="minus" s={16} /></button><input inputMode="numeric" aria-label={x('Quantity', 'Số lượng')} value={qty || ''} onChange={(e) => setQty(Math.min(99999, +e.target.value.replace(/\D/g, '') || 0))} /><button type="button" aria-label={x('One more', 'Thêm một')} onClick={() => setQty(qty + 1)}><Icon n="plus" s={16} /></button></div>
      <div className="led-a"><Btn type={plain ? 'button' : 'submit'} v={plain ? 'soft' : 'main'} disabled={same || qty < 1} onClick={plain ? save : undefined}>{!line ? x('Add', 'Thêm') : plain ? x('Use this', 'Dùng') : x('Save correction', 'Lưu sửa')}</Btn>{line ? <Btn v="text" className="dng" onClick={() => { onSave({ ...line, id: line.id, quantity: 0 }); onDone() }}>{x('Remove', 'Bỏ món')}</Btn> : <Btn v="text" onClick={onDone}>{x('Cancel', 'Thôi')}</Btn>}</div>
      {!plain && <p className="mute f2">{x('Saved as your correction, not as something the customer said. They still have to agree to the final terms.', 'Ghi là bạn sửa, không phải lời khách nói. Khách vẫn cần đồng ý điều khoản cuối.')}</p>}
  </>
  // Inside the hand-reading form this is only a group of fields. Forms can't be nested.
  return plain ? <div className="led" role="group" aria-label={x('Item', 'Món')}>{body}</div> : <form className="led" onSubmit={(e) => { e.preventDefault(); save() }}>{body}</form>
}

/** One thing to do next, and only the controls that thing needs. */
function Step({ onReply, onEdit }: { onReply?: () => void; onEdit: () => void }) {
  const { conv, api, L, saving, picked, lang } = useDesk(), x = useX(), o = conv.order, id = conv.id, who = conv.voice.customer
  const him = who === 'anh' ? 'him' : who === 'chị' ? 'her' : 'them', he = who === 'anh' ? 'he' : who === 'chị' ? 'she' : 'they'
  const box = (title: string, body?: React.ReactNode, acts?: React.ReactNode, note?: string) => <section className="step-c" aria-label={x('Next step', 'Việc tiếp theo')}><h3>{title}</h3>{body}{note && <p className="mute">{note}</p>}{acts && <div className="acts">{acts}</div>}</section>
  const toReply = onReply && <Btn v="main" onClick={onReply}>{x('See the reply', 'Xem câu trả lời')}</Btn>
  const say = (en: string, vi: string) => box(x(en, vi), undefined, toReply || undefined, onReply ? undefined : x('The suggested reply does this.', 'Câu trả lời gợi ý đã có phần này.'))
  const pay = (v: 'all' | 'extra' | 'none') => void api.post(id, 'grant', { pay: v })
  const plans = o.options.filter((p) => !p.refused), choice = picked ?? plans[0]?.key
  const chooser = plans.length > 1 && <fieldset className="opts one"><legend>{x('Ways to deliver', 'Cách giao')}</legend>{plans.map((p) => <label key={p.key}><input type="radio" name="plan" checked={choice === p.key} onChange={() => api.choose(id, p.key)} /><span>{p.drops.map((d) => `${d.qty} ${d.label[lang]}`).join(', ')}<small>{money(p.shipping, lang)} {x('shipping', 'ship')}{p.agreed ? x(', they agreed to these dates', ', khách đã đồng ý ngày') : p.unmet.length ? x(', misses a condition', ', chưa đạt điều kiện') : ''}</small></span></label>)}</fieldset>
  switch (o.next) {
    case 'read': return <ReadStep onEdit={onEdit} />
    case 'change': return box(x('They want to change a confirmed order', 'Khách muốn đổi đơn đã chốt'), <ul className="dl">{o.pending_change.map((d) => <li key={d.line}>{L(d.label)} {d.from === d.to ? <mark>{d.note ? L(d.note) : ''}</mark> : <Delta from={d.from} to={d.to} />}</li>)}</ul>, <><Btn v="main" disabled={saving} onClick={() => void api.act(id, 'accept_change')}>{x('Accept the change', 'Nhận thay đổi')}</Btn><Btn disabled={saving} onClick={() => void api.act(id, 'reject_change')}>{x('Keep it as confirmed', 'Giữ như đã chốt')}</Btn></>, x('Accepting doesn’t confirm it. The terms they agreed to no longer apply, so they’ll need to agree again.', 'Nhận thay đổi chưa phải là chốt. Điều khoản cũ không còn đúng nên khách cần đồng ý lại.'))
    case 'cancel': return box(x('They asked to cancel', 'Khách muốn hủy đơn'), undefined, <><Btn v="main" className="bad" disabled={saving} onClick={() => void api.post(id, 'cancel', { accept: true })}>{x('Cancel the order', 'Hủy đơn')}</Btn><Btn disabled={saving} onClick={() => void api.post(id, 'cancel', { accept: false })}>{x('Keep it open', 'Giữ đơn')}</Btn></>, x('If you keep it open, it can’t be confirmed until they agree to new terms.', 'Nếu giữ đơn, chưa thể chốt cho đến khi khách đồng ý lại.'))
    case 'cancelled': return box(x('This order is cancelled', 'Đơn này đã hủy'), undefined, <Btn disabled={saving} onClick={() => void api.act(id, 'reopen')}>{x('Reopen it', 'Mở lại đơn')}</Btn>, x('No stock is held for it.', 'Không còn giữ hàng cho đơn này.'))
    case 'aftersales': return box(x('This is about an order they already received', 'Khách nói về đơn đã nhận'), <p>{o.support.map((s) => ({ exchange: x('They want an exchange', 'Khách muốn đổi hàng'), refund: x('They want a refund', 'Khách muốn hoàn tiền'), shortage: x('Something was missing', 'Khách báo thiếu hàng') })[s.kind] ?? s.kind).join(', ')}{o.support[0]?.quantity ? x(`, ${o.support[0].quantity} item`, `, ${o.support[0].quantity} món`) : ''}.</p>, <Btn disabled={saving} onClick={() => void api.post(id, 'support', { text: 'Handled by the merchant' })}>{x('I’ve handled this', 'Đã xử lý xong')}</Btn>, x('It’s kept apart from the current order. Refunds and exchanges are arranged by you, outside this app.', 'Phần này tách riêng với đơn hiện tại. Hoàn tiền, đổi hàng do bạn xử lý ngoài app.'))
    case 'not_sold': return say('Offer something you do sell', 'Mời khách chọn món shop có')
    case 'missing': { const w = [...new Set(o.missing.flatMap((k) => k.what))]; return say(`Ask for the ${w.map((k) => (k === 'color' ? 'colour' : k === 'product' ? 'item' : k)).join(' and ') || 'details'}`, `Hỏi khách ${w.map((k) => ({ color: 'màu', size: 'size', product: 'mẫu' })[k]).join(' và ') || 'chi tiết'}`) }
    case 'po': return box(x('This goes against the signed order', 'Trái với đơn đã ký'), <p>{x(`The signed order says one delivery. A chat message can’t change that, so ask ${him} for a revised order.`, 'Đơn đã ký ghi giao một lần. Tin nhắn không thay được đơn ký, nên xin khách bản sửa.')}</p>, <Btn disabled={saving} onClick={() => void api.post(id, 'document', { text: 'Đã nhận đơn đặt hàng sửa, cho phép giao 2 lần. Revised order received, two deliveries allowed.' })}>{x('I received a revised order', 'Đã nhận bản sửa')}</Btn>)
    case 'grant': return box(x('They’ll only buy with free shipping', 'Khách chỉ lấy nếu miễn phí ship'), undefined, <><Btn v="main" disabled={saving} onClick={() => pay('all')}>{x('Give free shipping', 'Miễn phí ship')}</Btn>{toReply}</>, x(`Or keep the fee and tell ${him}. Only ${he} can drop this condition, so the order stays open until then.`, 'Hoặc giữ phí ship và báo khách. Chỉ khách mới bỏ được điều kiện này, nên đơn vẫn để mở.'))
    case 'vouch': { const c = o.conditions.find((k) => k.kind === 'other' && o.requirements.some((r) => r.id === 'other' && !r.ok && r.label.en === k.label.en)); return box(x('Can you meet this?', 'Bạn làm được điều này không?'), c && <button type="button" className="link" onClick={() => c.msg !== null && api.trace([`m${c.msg}`])}><Quote>{c.text}</Quote></button>, <><Btn v="main" disabled={saving || !c} onClick={() => void api.post(id, 'vouch', { text: c!.text! })}>{x('Yes, I can', 'Làm được')}</Btn>{toReply}</>, x(`The app can’t check this one. If you can, it’s written into the offer. If you can’t, tell ${him}: only ${he} can drop it.`, 'App không tự kiểm tra được. Nếu làm được, yêu cầu sẽ ghi vào lời đề nghị. Nếu không, hãy báo khách, chỉ khách mới bỏ được.')) }
    case 'workshop': return <Workshop />
    case 'courier': return <Courier />
    case 'area': return say('Ask where to deliver', 'Hỏi địa chỉ giao hàng')
    case 'offer': return box(x(`Offer these dates to ${conv.name}`, `Báo ngày giao cho ${conv.name}`), chooser, toReply || undefined, x(`Only ${he} can accept dates that miss what ${he} asked for. The exact offer is in the suggested reply.`, 'Lịch chưa đúng yêu cầu thì chỉ khách mới đồng ý được. Câu gợi ý đã ghi rõ ngày và số lượng.'))
    case 'alternative': return box(x('Offer an alternative', 'Đề nghị phương án khác'), chooser, toReply || undefined, o.short.length ? x(`${o.short[0].short} ${o.short[0].label.en} can’t be supplied. Ask about another colour, size or quantity.`, `Không đủ ${o.short[0].short} ${o.short[0].label.vi}. Hỏi khách màu, size hoặc số lượng khác.`) : x('They said no to these terms. Change something before you offer again.', 'Khách không đồng ý. Cần đổi phương án trước khi báo lại.'))
    case 'fee': { const barred = o.conditions.some((c) => c.kind === 'no_extra_fee'); return box(x('Who pays for the extra trip?', 'Ai trả phí chuyến thêm?'), undefined, <><Btn v="main" disabled={saving} onClick={() => pay('extra')}>{x('I’ll pay', 'Shop trả')}</Btn>{!barred && <Btn disabled={saving} onClick={() => pay('none')}>{x('The customer pays', 'Khách trả')}</Btn>}</>, barred ? x('They said no extra fee. Only you can cover it, or they can drop that condition.', 'Khách nói không thêm phí. Chỉ shop trả được, hoặc khách tự bỏ điều kiện này.') : x('Agreeing to two deliveries didn’t settle this.', 'Khách đồng ý giao 2 lần, nhưng chưa nói phí này.')) }
    case 'recap': return box(x('Send the final total', 'Gửi tổng tiền cuối'), chooser, toReply || undefined, onReply ? undefined : conv.reply.first.length && conv.reply.kind !== 'offer' ? x('Answer their question first. A later message would replace the offer.', 'Trả lời câu hỏi trước. Tin gửi sau sẽ thay thế lời đề nghị.') : x('The suggested reply has the exact terms.', 'Câu trả lời gợi ý đã có điều khoản chính xác.'))
    case 'wait': return box(x(`Waiting for ${conv.name} to agree`, `Chờ ${conv.name} đồng ý`), undefined, undefined, x('Only a yes to these exact terms counts. Sending another message replaces the offer.', 'Chỉ lời đồng ý với đúng điều khoản này mới tính. Gửi tin khác sẽ thay lời đề nghị.'))
    case 'done': return <div className="step-c calm"><h3>{x('Order confirmed', 'Đã chốt đơn')}</h3><p className="mute">{x('Stock is held for this order. If anything it depends on changes, it opens for review again.', 'Hàng đã giữ cho đơn này. Nếu có gì ảnh hưởng đến đơn, đơn sẽ mở lại để xem.')}</p></div>
    default: return null
  }
}

function Workshop() {
  const { conv, view, api, L, saving } = useDesk(), x = useX(), o: OrderView = conv.order
  const k = o.short.find((z) => z.batch && !z.ready), [day, setDay] = useState(''), [other, setOther] = useState(false), [by, setBy] = useState('')
  if (!k) return null
  const days = [3, 5, 7].map((n) => addDays(view.shop.today, n)), lab = L(k.label)
  return <form className="step-c" aria-label={x('Next step', 'Việc tiếp theo')} onSubmit={(e) => { e.preventDefault(); void api.post(conv.id, 'workshop', { batch: k.batch, ready: day === 'none' ? null : day, source: by.trim() || 'Workshop' }) }}>
    <h3>{x(`Ask the workshop about ${k.short} ${lab}`, `Hỏi xưởng về ${k.short} ${lab}`)}</h3>
    <p className="mute">{x(`${k.incoming} are being made. If they’re ready in time, there’s nothing to ask ${conv.name}.`, `Xưởng đang làm ${k.incoming}. Nếu kịp thì không cần hỏi ${conv.name} gì thêm.`)}</p>
    <fieldset className="opts"><legend>{x('When will they be ready?', 'Khi nào xong?')}</legend>{days.map((d) => <label key={d}><input type="radio" name="ready" checked={!other && day === d} onChange={() => { setOther(false); setDay(d) }} /><span>{cap(x(dayLabel(d, 'en'), dayLabel(d, 'vi')))}</span></label>)}<label><input type="radio" name="ready" checked={other} onChange={() => { setOther(true); setDay('') }} /><span>{x('Another day', 'Ngày khác')}</span></label><label><input type="radio" name="ready" checked={!other && day === 'none'} onChange={() => { setOther(false); setDay('none') }} /><span>{x('No date yet', 'Chưa có ngày')}</span></label></fieldset>
    {other && <label className="by">{x('Which day?', 'Ngày nào?')}<input type="date" min={view.shop.today} value={day} onChange={(e) => setDay(e.target.value)} /></label>}
    {day && day !== 'none' && <label className="by">{x('Who told you? (optional)', 'Ai báo? (không bắt buộc)')}<input value={by} maxLength={80} onChange={(e) => setBy(e.target.value)} placeholder={x('Workshop', 'Xưởng')} /></label>}
    <div className="acts"><Btn type="submit" v="main" disabled={!day || saving}>{x('Record their answer', 'Ghi câu trả lời')}</Btn></div>
  </form>
}

function Courier() {
  const { conv, view, api, saving } = useDesk(), x = useX(), o = conv.order, area = o.area ?? view.shop.areas[0], [on, set] = useState<string[]>([])
  const again = o.slots.length > 0, list = [2, 3, 5, 7, 8].map((n) => addDays(view.shop.today, n)).filter((d) => !o.slots.includes(d))
  return <form className="step-c" aria-label={x('Next step', 'Việc tiếp theo')} onSubmit={(e) => { e.preventDefault(); void api.post(conv.id, 'courier', { area, days: [...o.slots, ...on], source: 'Courier' }) }}>
    <h3>{again ? x('The days you have don’t work. Ask the courier again', 'Các ngày hiện có không kịp. Hỏi lại bên giao hàng') : x('Ask the courier which days they can deliver', 'Hỏi bên giao hàng giao được ngày nào')}</h3>
    <fieldset className="opts"><legend>{cap(x(`Deliveries ${areaName(area, x)}`, `Giao ${areaName(area, x)}`))}</legend>{list.map((d) => <label key={d}><input type="checkbox" checked={on.includes(d)} onChange={() => set((k) => (k.includes(d) ? k.filter((z) => z !== d) : [...k, d]))} /><span>{cap(x(dayLabel(d, 'en'), dayLabel(d, 'vi')))}</span></label>)}</fieldset>
    <div className="acts"><Btn type="submit" v="main" disabled={!on.length || saving}>{x('Record these days', 'Ghi các ngày này')}</Btn></div>
  </form>
}
