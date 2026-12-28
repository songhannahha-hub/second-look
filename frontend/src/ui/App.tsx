import { Component, useEffect, useState, type ReactNode } from 'react'
import { money, num } from '../text'
import { Assistant } from './Assistant'
import { Conversation } from './Conversation'
import { Demo } from './Demo'
import { Inbox } from './Inbox'
import { Btn, Icon, Sheet, useMedia, useX, Wordmark } from './kit'
import { ConfirmBar, Order } from './Order'
import { About, Start } from './Start'
import { useDesk, useStore } from './store'
import { Thread } from './Thread'

export function App() {
  const { view, conv, fatal, api } = useStore(), x = useX()
  if (fatal) return <main className="gate" role="alert"><Wordmark /><h1>{x('The desk isn’t reachable', 'Chưa mở được bàn làm việc')}</h1><p>{x('Your conversations are saved by the local service. Start it, then try again.', 'Hội thoại vẫn được lưu trong dịch vụ trên máy. Hãy bật dịch vụ rồi thử lại.')}</p><Btn v="main" onClick={() => void api.retry()}>{x('Try again', 'Thử lại')}</Btn></main>
  if (!view || !conv) return <main className="gate" role="status"><Wordmark /><p>{x('Opening your conversations…', 'Đang mở hội thoại…')}</p></main>
  return <Guard><Desk /></Guard>
}

/** A display fault must never look like lost work. Everything is already saved by the service. */
class Guard extends Component<{ children: ReactNode }, { broken: boolean }> {
  state = { broken: false }
  static getDerivedStateFromError() { return { broken: true } }
  render() {
    if (!this.state.broken) return this.props.children
    return <main className="gate" role="alert"><Wordmark /><h1>Something on this page failed to show</h1><p>Your conversations, order and drafts are saved. / Hội thoại, đơn và bản nháp vẫn được lưu.</p><Btn v="main" onClick={() => location.reload()}>Reload / Tải lại</Btn></main>
  }
}

function Desk() {
  const { seen, api, toast, L } = useDesk(), x = useX()
  const phone = useMedia('(max-width: 767px)'), rail = useMedia('(min-width: 1000px) and (max-width: 1199px)'), slim = useMedia('(min-width: 768px) and (max-width: 999px)')
  const [screen, setScreen] = useState<'inbox' | 'chat'>('chat'), [sheet, setSheet] = useState<null | 'order' | 'ask' | 'new' | 'about' | 'inbox'>(null)
  const close = () => setSheet(null)
  useEffect(() => { if (!toast) return; const t = setTimeout(() => api.toast(null), toast.act ? 7000 : 5000); return () => clearTimeout(t) }, [toast])
  useEffect(() => { const f = (e: KeyboardEvent) => { if (e.key === 'Escape') api.clearTrace() }; addEventListener('keydown', f); return () => removeEventListener('keydown', f) }, [])
  const inbox = (inSheet?: boolean) => <Inbox rail={rail && !inSheet} onOpen={() => { setScreen('chat'); close() }} onNew={() => setSheet('new')} onAbout={() => setSheet('about')} onExpand={() => setSheet('inbox')} />
  const showInbox = !slim && (!phone || screen === 'inbox'), showChat = !phone || screen === 'chat'
  return (
    <div className={`app ${phone ? 'phone' : ''} ${rail ? 'is-rail' : ''} ${slim ? 'slim' : ''}`}>
      {!seen && <aside className="hello" aria-label={x('About this demo', 'Về bản demo')}><p>{phone ? x('Fictional shop · Nothing is sent.', 'Shop hư cấu · Không gửi tin thật.') : x('You run Nhà Sợi, a fictional clothing shop, and Anh Tuấn just messaged. Nothing is really sent.', 'Bạn là chủ Nhà Sợi, một shop quần áo hư cấu, và Anh Tuấn vừa nhắn. Không có gì được gửi thật.')} <button type="button" onClick={() => setSheet('about')}>{x('What’s real here?', 'Phần nào là thật?')}</button></p><Btn v="icon" aria-label={x('Dismiss', 'Đóng')} onClick={api.seen}><Icon n="close" s={18} /></Btn></aside>}
      <div className="cols">
        {showInbox && (phone ? <main className="only"><h1 className="sr">{x('Conversations', 'Hội thoại')}</h1>{inbox()}</main> : inbox())}
        {showChat && <Conversation onBack={phone ? () => setScreen('inbox') : slim ? () => setSheet('inbox') : undefined} onAsk={phone ? () => setSheet('ask') : undefined} strip={phone ? <Strip onOpen={() => setSheet('order')} /> : undefined} />}
        {!phone && <div className="side"><Order /><ConfirmBar /><Assistant /></div>}
      </div>
      {showChat && <Demo />}
      {!phone && <Thread />}
      <Sheet open={phone && sheet === 'order'} onClose={close} title={x('Order', 'Đơn hàng')}><Order inSheet onReply={close} /><ConfirmBar /></Sheet>
      <Sheet open={phone && sheet === 'ask'} onClose={close} tone="lining" wide title={x('Private assistant', 'Trợ lý riêng')}><Assistant full onLeave={close} /></Sheet>
      <Sheet open={sheet === 'inbox'} onClose={close} title={x('Conversations', 'Hội thoại')}>{inbox(true)}</Sheet>
      <Start open={sheet === 'new'} onClose={close} onDone={() => { close(); setScreen('chat') }} />
      <About open={sheet === 'about'} onClose={close} />
      <div className="toasts" role="status">{toast && <div className={`toast ${toast.tone ?? ''}`}><p>{L(toast.text)}</p>{toast.act && <button type="button" onClick={() => { toast.act!.run(); api.toast(null) }}>{L(toast.act.label)}</button>}<button type="button" aria-label={x('Dismiss', 'Đóng')} onClick={() => api.toast(null)}><Icon n="close" s={16} /></button></div>}</div>
    </div>
  )
}

/** Phone only: the order in one line, always in reach. */
function Strip({ onOpen }: { onOpen: () => void }) {
  const { conv, lang: l } = useDesk(), x = useX(), o = conv.order, n = o.lines.reduce((k, z) => k + z.quantity, 0)
  const need: Record<string, string> = { workshop: x('Ask the workshop', 'Hỏi xưởng'), courier: x('Check courier days', 'Hỏi lịch giao'), fee: x('Decide who pays', 'Chọn ai trả phí'), grant: x('Your decision', 'Cần quyết định'), vouch: x('Their requirement', 'Yêu cầu của khách'), change: x('Change request', 'Khách muốn đổi'), cancel: x('Wants to cancel', 'Khách muốn hủy'), confirm: x('Ready to confirm', 'Có thể chốt'), offer: x('Offer the dates', 'Báo ngày giao'), recap: x('Send the total', 'Gửi tổng tiền'), alternative: x('Offer a swap', 'Đề nghị đổi'), read: x('Check a message', 'Có tin cần xem'), po: x('Conflicts with signed order', 'Trái đơn đã ký'), aftersales: x('Your decision', 'Cần quyết định') }
  if (!o.lines.length && !need[o.next]) return null
  const sets = o.lines.every((k) => k.unit === 'bộ')
  return <button type="button" className="strip" onClick={onOpen}><span className="strip-n"><b>{o.lines.length ? `${num(n, l)} ${sets ? x(n === 1 ? 'set' : 'sets', 'bộ') : x(n === 1 ? 'item' : 'items', 'món')}` : x('Order', 'Đơn hàng')}</b>{o.lines.length > 0 && <span>{o.money.total !== null ? money(o.money.total, l) : o.money.goods !== null ? x(`${money(o.money.goods, 'en')} before shipping`, `${money(o.money.goods, 'vi')} chưa ship`) : x('price not known yet', 'chưa rõ giá')}</span>}</span><span className={`strip-s ${need[o.next] ? 'on' : ''}`}>{o.status === 'confirmed' ? x('Confirmed', 'Đã chốt') : need[o.next] ?? (o.left ? x(`${o.left} open`, `Còn ${o.left} mục`) : '')}</span><Icon n="down" s={18} /></button>
}
