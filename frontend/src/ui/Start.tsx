import { useMemo, useState } from 'react'
import { guessShop, parseChat } from '../paste'
import type { Lang } from '../types'
import { Btn, Sheet, useX } from './kit'
import { useDesk } from './store'

const voiceOf = (call: string) => (call === 'en' ? { customer: 'bạn', shop: 'shop', language: 'en' as Lang } : { customer: call, shop: 'em', language: 'vi' as Lang })

export function Start({ open, onClose, onDone }: { open: boolean; onClose: () => void; onDone: () => void }) {
  const { api, view, L } = useDesk(), x = useX()
  const [tab, setTab] = useState<'new' | 'paste'>('new'), [name, setName] = useState(''), [call, setCall] = useState<'anh' | 'chị' | 'en'>('chị'), [raw, setRaw] = useState(''), [me, setMe] = useState<string | null>(null), [busy, setBusy] = useState(false)
  const parsed = useMemo(() => parseChat(raw), [raw]), shop = me ?? guessShop(parsed.items, parsed.people), cust = parsed.people.find((p) => p !== shop)
  const holder = call === 'en' ? 'Alex' : call === 'anh' ? 'Anh Hải' : 'Chị Hoa'
  const go = async (body: Parameters<typeof api.create>[0]) => { setBusy(true); const ok = await api.create(body); setBusy(false); if (ok) { setName(''); setRaw(''); setMe(null); onDone() } }
  const load = () => {
    const vi = /[ăâđêôơưạảấầẩẫậắằẳẵặẹẻẽếềểễệỉịọỏốồổỗộớờởỡợụủứừửữựỳỵỷỹ]|\b(?:em|anh|chi|nha|cho)\b/iu.test(raw), nm = cust ?? x('Pasted customer', 'Khách đã dán')
    void go({ name: nm.slice(0, 80), voice: voiceOf(!vi ? 'en' : /^(chị|chi)\b/iu.test(nm) ? 'chị' : /^anh\b/iu.test(nm) ? 'anh' : 'bạn'), messages: parsed.items.slice(0, 60).map((i) => ({ author: i.who && i.who === shop ? 'merchant' : 'customer', text: i.text.slice(0, 2000) })) })
  }
  return (
    <Sheet open={open} onClose={onClose} title={x('New conversation', 'Hội thoại mới')}>
      <div className="tabs big" role="group"><button type="button" aria-pressed={tab === 'new'} onClick={() => setTab('new')}>{x('Make up a customer', 'Tạo khách hư cấu')}</button><button type="button" aria-pressed={tab === 'paste'} onClick={() => setTab('paste')}>{x('Paste a chat', 'Dán đoạn chat')}</button></div>
      {tab === 'new' ? <form className="form" onSubmit={(e) => { e.preventDefault(); void go({ name: name.trim() || holder, voice: voiceOf(call), messages: [] }) }}>
        <fieldset className="opts row-o"><legend>{x('They are', 'Khách là')}</legend>{([['chị', 'Chị (she)', 'Chị'], ['anh', 'Anh (he)', 'Anh'], ['en', 'English-speaking', 'Khách nói tiếng Anh']] as const).map(([k, en, vi]) => <label key={k}><input type="radio" name="call" checked={call === k} onChange={() => setCall(k)} /><span>{x(en, vi)}</span></label>)}</fieldset>
        <label>{x('Name', 'Tên')}<input value={name} maxLength={60} onChange={(e) => setName(e.target.value)} placeholder={holder} /></label>
        <p className="mute">{x(`The shop sells ${view.shop.products.map((p) => p.name.en.toLowerCase() + (p.name.en.endsWith('s') ? '' : 's')).join(', ')}. You’ll write the customer’s messages from the demo bar.`, `Shop bán ${view.shop.products.map((p) => L(p.name).toLowerCase()).join(', ')}. Bạn nhắn thay khách từ thanh demo.`)}</p>
        <div className="acts"><Btn type="submit" v="main" disabled={busy}>{x('Start', 'Bắt đầu')}</Btn></div>
      </form> : <form className="form" onSubmit={(e) => { e.preventDefault(); load() }}>
        <label>{x('Chat text', 'Nội dung chat')}<textarea rows={7} value={raw} onChange={(e) => setRaw(e.target.value)} placeholder={'Chị Hoa: Lấy chị 4 bộ đen size M nha\nShop: Dạ chị nhận hàng ở đâu ạ?\nChị Hoa: Giao Quận 3 nha em'} /></label>
        <p className="mute">{view.ai.mode === 'live' ? x('Use made-up chats only. Messages are saved by this local app and sent to the AI provider to be read.', 'Chỉ dùng đoạn chat hư cấu. Tin được lưu trong app này và gửi cho nhà cung cấp AI để đọc.') : x('Use made-up chats only. Messages are saved by this local app. One “Name: message” per line works best.', 'Chỉ dùng đoạn chat hư cấu. Tin được lưu trong app này. Mỗi dòng “Tên: tin nhắn” là dễ đọc nhất.')}</p>
        {parsed.people.length > 1 && <fieldset className="opts row-o"><legend>{x('Which one is you?', 'Bạn là ai trong đoạn chat?')}</legend>{parsed.people.slice(0, 4).map((p) => <label key={p}><input type="radio" name="me" checked={shop === p} onChange={() => setMe(p)} /><span>{p}</span></label>)}</fieldset>}
        {parsed.items.length > 0 && <p role="status">{parsed.people.length > 2 ? x('This looks like a group chat. Everyone except you will be read as one customer.', 'Có vẻ là chat nhóm. Mọi người trừ bạn sẽ được xem là một khách.') : x(`${parsed.items.length} messages${cust ? ` with ${cust}` : ', all read as the customer’s'}.`, `${parsed.items.length} tin nhắn${cust ? ` với ${cust}` : ', tất cả xem là của khách'}.`)}{parsed.items.length > 60 && x(' Only the first 60 will be opened.', ' Chỉ mở 60 tin đầu.')}</p>}
        <div className="acts"><Btn type="submit" v="main" disabled={busy || !parsed.items.length || (parsed.people.length > 1 && !shop)}>{x('Open this chat', 'Mở đoạn chat')}</Btn></div>
      </form>}
    </Sheet>
  )
}

export function About({ open, onClose }: { open: boolean; onClose: () => void }) {
  const x = useX(), { view } = useDesk(), live = view.ai.mode === 'live'
  return <Sheet open={open} onClose={onClose} title={x('What’s real here', 'Phần nào là thật')}><div className="form about">
    <p>{x('Second Look keeps a chat order right while the customer keeps changing it. You’re looking at it as the owner of Nhà Sợi, a clothing shop that doesn’t exist.', 'Second Look giữ đơn hàng luôn đúng khi khách nhắn đổi liên tục. Bạn đang xem với vai chủ Nhà Sợi, một shop quần áo không có thật.')}</p>
    <h3>{x('AI', 'AI')}</h3><p>{live ? x('Live. A Claude model reads each message, picks reply sentences and answers private questions. Its output is checked before anything is shown.', 'Đang bật. Mô hình Claude đọc tin, chọn câu trả lời và trả lời câu hỏi riêng. Kết quả được kiểm tra trước khi hiện.') : x('Live AI is off. The sample customers’ messages use prepared readings written by hand. Any other message is left for you to read, and replies use standard wording.', 'AI trực tiếp đang tắt. Tin của khách mẫu dùng cách đọc soạn sẵn. Tin khác để bạn tự đọc, câu trả lời dùng câu mẫu.')}</p>
    <h3>{x('Working for real', 'Chạy thật')}</h3><p>{x('A server works out every change, price, total, stock check, delivery plan and condition, and decides when an order can be confirmed. Neither AI nor this page can.', 'Máy chủ tính mọi thay đổi, giá, tổng tiền, tồn kho, lịch giao, điều kiện, và quyết định khi nào được chốt. AI và trang này không quyết được.')}</p>
    <h3>{x('Made up', 'Hư cấu')}</h3><p>{x('Customers, prices, stock and dates. No message is sent to anyone.', 'Khách, giá, tồn kho và ngày giao. Không tin nào được gửi đi.')}</p>
  </div></Sheet>
}
