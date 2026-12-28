import { useState } from 'react'
import type { Sample } from '../types'
import { Btn, Icon, Sheet, useMedia, useX } from './kit'
import { useDesk } from './store'

/** Offered for any sample customer, in the customer's own words for "I". */
const ANYTIME = (a: string): Sample[] => {
  const A = a.charAt(0).toUpperCase() + a.slice(1), g = (en: string, vi: string, text: string): Sample => ({ label: { en, vi }, text })
  return [
    g('“Don’t cancel”', '“Đừng hủy”', `Đừng hủy đơn nha em, ${a} vẫn lấy`), g('Wants a refund', 'Đòi hoàn tiền', `${A} nhận hàng rồi mà không đúng, ${a} muốn hoàn tiền`),
    g('Loses patience', 'Mất kiên nhẫn', 'Trời ơi nhắn từ sáng tới giờ không ai trả lời hết vậy?'), g('Asks for a discount', 'Xin giảm giá', `Bớt chút cho ${a} được không em?`), g('Needs an invoice', 'Cần hóa đơn', `Shop xuất hóa đơn VAT cho ${a} được không?`),
    g('Something unusual', 'Câu hỏi lạ', 'Bên em có nhận thêu logo quán cà phê lên áo không?'), g('Earlier order', 'Hỏi đơn trước', `Đơn hôm bữa của ${a} tới đâu rồi em?`), g('Cancels', 'Hủy đơn', `Thôi em hủy đơn giúp ${a} nha`), g('Hard to read', 'Khó đọc', 'cái kia á em, như bữa mình nói đó, làm vậy luôn'),
  ]
}

/** Outside the product on purpose: the dark strip is the stage, the app above it is what the merchant would see. */
export function Demo() {
  const { conv, view, api, job, L, saving } = useDesk(), x = useX(), [open, setOpen] = useState(false), [text, setText] = useState(''), phone = useMedia('(max-width: 767px)')
  const said = new Set(conv.events.flatMap((e) => (e.type === 'message' ? [e.text] : []))), o = conv.order, script = conv.script ?? []
  const next = script.find((s) => !said.has(s.text)), last = [...conv.events].reverse().find((e) => e.type === 'message'), mine = last?.type === 'message' && last.from === 'merchant'
  const lot = o.short.find((s) => s.batch && !s.ready), busy = !!job || saving
  const wk = o.next === 'workshop' && mine && lot && !!o.area, cr = o.next === 'courier' && mine
  const days = o.slots.length ? [...o.slots, '2027-01-04'] : ['2026-12-30', '2027-01-02']
  const play = (m: Sample) => { setOpen(false); void api.incoming(conv.id, m.text) }
  const row = (m: Sample) => <li key={m.text}><button type="button" disabled={busy} onClick={() => play(m)}><b>{L(m.label)}</b><span lang={conv.voice.language}>{m.text}</span></button></li>
  const mode = view.ai.mode === 'live' ? x('Live AI, fictional shop', 'AI trực tiếp, shop hư cấu') : view.ai.mode === 'replay' ? x('Demo, saved AI replies', 'Demo, phát lại AI đã lưu') : view.ai.mode === 'recorded_example' ? x('Demo, live AI off', 'Demo, AI đang tắt') : x('AI unavailable', 'AI không khả dụng')
  const extras = [...(conv.extras ?? []), ...(conv.voice.language === 'vi' && ['anh', 'chị'].includes(conv.voice.customer) ? ANYTIME(conv.voice.customer) : [])].filter((m) => !said.has(m.text))
  const white = view.shop.products.some((p) => p.id === 'cotton') && o.lines.some((k) => k.product === 'cotton' && k.color === 'white' && k.size === 'L')
  const early = !!next && !mine && !o.can_confirm && conv.events.length > 0
  return (
    <aside className="demo" aria-label={x('Demo controls', 'Điều khiển demo')}>
      <span className="demo-l">{phone ? 'Demo' : mode}</span>
      {wk ? <button type="button" className="demo-n" disabled={busy} onClick={() => void api.post(conv.id, 'workshop', { batch: lot.batch, ready: '2027-01-02', source: 'Workshop (demo)' })}><Icon n="play" s={16} /><span>{x(`The workshop calls back: ${lot.incoming} ${lot.label.en} ready Sat 2 Jan`, `Xưởng gọi lại: ${lot.incoming} ${lot.label.vi} xong thứ Bảy 2/1`)}</span></button>
        : cr ? <button type="button" className="demo-n" disabled={busy} onClick={() => void api.post(conv.id, 'courier', { area: o.area ?? 'city', days, source: 'Courier (demo)' })}><Icon n="play" s={16} /><span>{o.slots.length ? x('The courier answers: Mon 4 Jan works', 'Bên giao hàng trả lời: thứ Hai 4/1 được') : x('The courier answers: Wed 30 Dec and Sat 2 Jan', 'Bên giao hàng trả lời: thứ Tư 30/12 và thứ Bảy 2/1')}</span></button>
          : next ? <button type="button" className="demo-n" disabled={busy} onClick={() => play(next)}><Icon n="play" s={16} /><span>{early && !phone && <em>{x('Reply first, or skip ahead. ', 'Trả lời trước, hoặc bỏ qua. ')}</em>}{conv.name}: “{next.text}”</span></button>
            : <span className="demo-e">{x(`Write as ${conv.name}, or pick something unexpected.`, `Nhắn thay ${conv.name}, hoặc chọn tình huống bất ngờ.`)}</span>}
      <Btn v="dark" onClick={() => setOpen(true)}>{phone ? x('Play', 'Đóng vai') : x(`Play ${conv.name}`, `Đóng vai ${conv.name}`)}</Btn>
      <Sheet open={open} onClose={() => setOpen(false)} title={x(`Play ${conv.name}`, `Đóng vai ${conv.name}`)}>
        <div className="demo-s">
          <p className="mute">{view.ai.mode === 'live' ? x('You’re writing as the customer. Use made-up details. A live model will read it.', 'Bạn đang nhắn thay khách. Dùng thông tin hư cấu. Mô hình AI sẽ đọc tin này.') : x('You’re writing as the customer. Live AI is off, so the app reads the messages below and leaves anything else for you to read.', 'Bạn đang nhắn thay khách. AI đang tắt, app chỉ đọc được các tin bên dưới, tin khác bạn tự đọc.')}</p>
          {view.ai.budget && <p className="mute">{x(`AI budget left: $${(view.ai.budget.left / 1e6).toFixed(2)} of $${(view.ai.budget.limit / 1e6).toFixed(2)}. Restarting the demo doesn’t reset it.`, `Ngân sách AI còn: $${(view.ai.budget.left / 1e6).toFixed(2)} trên $${(view.ai.budget.limit / 1e6).toFixed(2)}. Bắt đầu lại không làm mới ngân sách.`)}</p>}
          <form onSubmit={(e) => { e.preventDefault(); if (text.trim()) { void api.incoming(conv.id, text.trim()); setText(''); setOpen(false) } }}><textarea rows={2} value={text} maxLength={2000} onChange={(e) => setText(e.target.value)} lang={conv.voice.language} aria-label={x('Message as the customer', 'Tin nhắn của khách')} placeholder={x('Type anything, in Vietnamese or English', 'Gõ gì cũng được, tiếng Việt hoặc tiếng Anh')} /><Btn type="submit" v="main" disabled={!text.trim()}>{x('Send as customer', 'Gửi thay khách')}</Btn></form>
          {!!next && <><h3>{x('The story', 'Câu chuyện')}</h3><ul>{script.filter((m) => !said.has(m.text)).map(row)}</ul></>}
          {extras.length > 0 && <><h3>{x('Something unexpected', 'Tình huống bất ngờ')}</h3><ul>{extras.map(row)}</ul></>}
          {white && <><h3>{x('Something goes wrong at the shop', 'Shop gặp sự cố')}</h3><ul><li><button type="button" disabled={busy} onClick={() => { setOpen(false); void api.post(conv.id, 'workshop', { batch: 'lot1', ready: '2027-01-04', source: 'Workshop (demo)' }) }}><b>{x('Workshop delay', 'Xưởng trễ')}</b><span>{x('The white L batch slips to Mon 4 Jan', 'Lô trắng L dời sang thứ Hai 4/1')}</span></button></li><li><button type="button" disabled={busy} onClick={() => { setOpen(false); void api.post(conv.id, 'stock', { sku: 'cotton-white-L', available: 3 }) }}><b>{x('Damaged stock', 'Hàng lỗi')}</b><span>{x('A stock check finds only 3 good white L', 'Kiểm kho chỉ còn 3 bộ trắng L tốt')}</span></button></li></ul></>}
        </div>
      </Sheet>
    </aside>
  )
}
