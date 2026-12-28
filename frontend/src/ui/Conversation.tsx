import { Fragment, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { clock, money, weekday } from '../text'
import type { Bi, Diff, Event, Message, Note, Style } from '../types'
import { Avatar, Btn, Delta, Icon, Menu, useX } from './kit'
import { useDesk } from './store'

const calm = () => matchMedia('(prefers-reduced-motion: reduce)').matches

export function Conversation({ onBack, strip, onAsk }: { onBack?: () => void; strip?: React.ReactNode; onAsk?: () => void }) {
  const { conv, api, focusMsg, job, lang, tr, view } = useDesk(), x = useX()
  const foreign = conv.voice.language !== lang, showTr = foreign && tr
  const box = useRef<HTMLDivElement>(null), stick = useRef(true), top = useRef(0), navigating = useRef(false), [below, setBelow] = useState(false)
  const n = conv.events.length
  const toEnd = (smooth = true) => box.current?.scrollTo({ top: box.current.scrollHeight, behavior: smooth && !calm() ? 'smooth' : 'auto' })
  useLayoutEffect(() => { stick.current = true; setBelow(false); toEnd(false) }, [conv.id])
  useLayoutEffect(() => { navigating.current = false; const last = conv.events[n - 1]; if (stick.current || (last?.type === 'message' && last.from === 'merchant')) toEnd(); else setBelow(true) }, [n])
  useEffect(() => { const el = box.current; if (!el) return; const ro = new ResizeObserver(() => { if (stick.current) toEnd(false) }); ro.observe(el); if (el.firstElementChild) ro.observe(el.firstElementChild); return () => ro.disconnect() }, [conv.id])
  useEffect(() => {
    if (!focusMsg?.ids.length || focusMsg.auto) return
    const el = box.current?.querySelector<HTMLElement>(`[data-msg="${CSS.escape(focusMsg.ids[focusMsg.ids.length - 1])}"]`)
    if (el && box.current) { const b = box.current.getBoundingClientRect(), r = el.getBoundingClientRect(); if (r.top < b.top + 8 || r.bottom > b.bottom - 8) { stick.current = false; box.current.scrollTo({ top: box.current.scrollTop + r.top - b.top - b.height / 3, behavior: calm() ? 'auto' : 'smooth' }) } }
  }, [focusMsg?.n])
  let lastDay = '', prev = ''
  return (
    <main className="chat" aria-label={x(`Conversation with ${conv.name}`, `Hội thoại với ${conv.name}`)}>
      <header className="chat-h">
        {onBack && <Btn v="icon" aria-label={x('All conversations', 'Tất cả hội thoại')} onClick={onBack}><Icon n="back" /></Btn>}
        <Avatar name={conv.name} s={36} />
        <div className="chat-t"><h1 title={conv.name}>{conv.name}</h1>{(conv.note || conv.origin !== 'sample') && <p>{conv.note ? conv.note[lang] : conv.origin === 'pasted' ? x('Pasted by you', 'Bạn đã dán') : x('Fictional customer', 'Khách hư cấu')}</p>}</div>
        <span className="grow" />
        {foreign && <button type="button" className="btn btn-text tr" aria-pressed={tr} onClick={api.toggleTr}>{tr ? x('Hide English', 'Ẩn tiếng Việt') : x('Show English', 'Hiện tiếng Việt')}</button>}
        {onAsk && <Btn v="lining" icon="lock" className="ask-b" onClick={onAsk}>{x('Ask', 'Hỏi')}<span className="sr"> {x('your private assistant', 'trợ lý riêng')}</span></Btn>}
      </header>
      {strip}
      <div className="msgs-w">
        <div className="msgs" ref={box} tabIndex={0} role="log" aria-label={x('Messages', 'Tin nhắn')} onWheel={() => { navigating.current = true }} onTouchMove={() => { navigating.current = true }}
          onPointerDown={() => { navigating.current = true }} onKeyDown={() => { navigating.current = true }}
          onScroll={(e) => { const t = e.currentTarget, end = t.scrollHeight - t.scrollTop - t.clientHeight < 60; if (end) { stick.current = true; navigating.current = false; setBelow(false) } else if (navigating.current && t.scrollTop < top.current - 2) stick.current = false; top.current = t.scrollTop }}>
          <div className="msgs-in">
            {!n && <div className="none"><p>{x(`${conv.name} hasn’t written yet.`, `${conv.name} chưa nhắn gì.`)}</p><p>{x('Use the demo bar at the bottom of the screen to write as this customer.', 'Dùng thanh demo ở cuối màn hình để nhắn thay khách.')}</p></div>}
            {conv.events.map((e) => {
              const d = e.type === 'message' ? (e.at.slice(0, 10) >= view.shop.today ? 'today' : e.at.slice(0, 10)) : '', sep = !!d && d !== lastDay
              if (sep) { lastDay = d; prev = '' }
              const who = e.type === 'message' ? e.from : 'note', first = who !== prev; prev = who
              return <Fragment key={e.id}>{sep && <div className="day"><span>{d === 'today' ? x('Today', 'Hôm nay') : x({ Sat: 'Saturday', Sun: 'Sunday' }[weekday(d, 'en')] ?? weekday(d, 'en'), weekday(d, 'vi'))}</span></div>}<Item e={e} first={first} showTr={showTr} /></Fragment>
            })}
            {job?.kind === 'reading' && <p className="busy" role="status">{x('Reading the message…', 'Đang đọc tin nhắn…')} <button type="button" className="u" onClick={() => void api.stop(conv.id)}>{x('Stop', 'Dừng')}</button></p>}
          </div>
        </div>
        {below && <Btn className="jump" icon="down" onClick={() => { stick.current = true; setBelow(false); toEnd() }}>{x('New message', 'Tin mới')}</Btn>}
      </div>
      <ReplyDock key={conv.id} showTr={showTr} />
    </main>
  )
}

/** The exact words an interpretation rests on, underlined while the thread is showing. */
function Words({ m, lit }: { m: Message; lit: boolean }) {
  if (!lit || !m.spans.length) return <>{m.text}</>
  const ch = Array.from(m.text), out: React.ReactNode[] = []
  let at = 0
  for (const [a, b] of [...m.spans].sort((p, q) => p[0] - q[0])) { if (a < at) continue; out.push(ch.slice(at, a).join(''), <u key={a} className="cite">{ch.slice(a, b).join('')}</u>); at = b }
  return <>{out}{ch.slice(at).join('')}</>
}

function Diffs({ d }: { d: Diff[] }) {
  const { L } = useDesk()
  return <>{d.map((k) => <span key={k.line}>{L(k.label)} {k.from === k.to ? <mark>{k.note ? L(k.note) : ''}</mark> : <Delta from={k.from} to={k.to} />}</span>)}</>
}

function Item({ e, first, showTr }: { e: Event; first: boolean; showTr: boolean }) {
  const { conv, api, focusMsg, lang, job, trouble } = useDesk(), x = useX()
  if (e.type === 'note') return <NoteItem e={e} />
  const lit = !!focusMsg?.ids.includes(e.id)
  if (e.from === 'signed_po') return <div className={`doc ${lit ? 'lit' : ''}`} data-msg={e.id}><Icon n="doc" /><div><p lang="vi">{lang === 'en' && e.tr ? e.tr : e.text}</p></div></div>
  // The first request is the order itself. Everything after it is shown as a change.
  const moved = e.changes.length > 0 && conv.events.some((k) => k.changes.length > 0 && k.id !== e.id && conv.events.indexOf(k) < conv.events.indexOf(e)), waiting = e.pending && conv.pending?.message === e.index
  const state = e.unresolved ? x('Unclear, waiting for them to explain', 'Chưa rõ, chờ khách nói thêm') : !e.pending ? null : waiting && job?.kind === 'reading' ? null : waiting && conv.pending!.held && conv.pending!.held.kind !== 'unclear' ? x('Needs your check', 'Cần bạn kiểm tra') : waiting && (trouble || conv.pending!.held || conv.pending!.rejected) ? x('Not understood, please read it', 'Chưa hiểu, bạn đọc giúp nhé') : x('Not read yet', 'Chưa đọc')
  return (
    <div className={`m ${e.from === 'merchant' ? 'shop' : 'customer'} ${first ? 'first' : ''}`}>
      <div className={`b ${lit ? 'lit' : ''}`} data-msg={e.id}>
        <span className="sr">{e.from === 'customer' ? conv.name : x('You', 'Bạn')}: </span>
        <p lang={conv.voice.language}><Words m={e} lit={lit} /></p>
        {showTr && e.tr && <p className="t" lang={lang}>{e.tr}</p>}
      </div>
      <div className="m-f"><time>{clock(e.at)}</time>
        {e.offer && <span>{e.offer.scope === 'full' ? x('Exact total offered', 'Đã gửi tổng tiền chính xác') : x('Exact dates offered', 'Đã gửi ngày giao chính xác')}</span>}
        {e.decision && <span className="yes">{e.decision === 'accept' ? x('Agreed to your offer', 'Đồng ý lời đề nghị') : x('Said no to your offer', 'Không đồng ý')}</span>}
        {e.via === 'elsewhere' && <span>{x('Sent outside this app, recorded by you', 'Đã gửi ở nơi khác, bạn ghi lại')}</span>}
        {state && <span className="warn"><Icon n="alert" s={14} />{state}</span>}
      </div>
      {e.changes.length > 0 && (moved || e.can_reread) && <div className="tag">
        {moved && <button type="button" onClick={() => api.trace([e.id])} title={x('Show in the order', 'Xem trong đơn')}><Diffs d={e.changes} /></button>}
        {e.can_undo && moved && <button type="button" className="u" onClick={() => void api.act(conv.id, 'undo')}>{x('Undo', 'Hoàn tác')}</button>}
        {e.can_reread && <button type="button" className="u" onClick={() => void api.act(conv.id, 'reject_reading')}>{x('Read it wrong?', 'Đọc sai?')}</button>}
      </div>}
      {!e.changes.length && e.can_reread && <div className="tag"><button type="button" className="u" onClick={() => void api.act(conv.id, 'reject_reading')}>{x('Read it wrong?', 'Đọc sai?')}</button></div>}
    </div>
  )
}

function NoteItem({ e }: { e: Note }) {
  const { L, lang } = useDesk(), x = useX()
  if (e.kind === 'confirm') return <div className="done-l"><Icon n="check" s={18} /><p>{x(`You confirmed the order: ${money(e.total ?? 0, 'en')}`, `Bạn đã chốt đơn: ${money(e.total ?? 0, 'vi')}`)}</p></div>
  const words = (e.cues ?? []).length ? x(' It seemed to mention a condition. You said it sets none.', ' Tin có vẻ nhắc điều kiện, bạn xác nhận là không có.') : ''
  const text: Record<string, string> = {
    settled: x('You said the unclear message is settled', 'Bạn báo tin chưa rõ đã xong'), undo: x('You undid the last change', 'Bạn đã hoàn tác thay đổi cuối'), reject_change: x('You kept the confirmed order', 'Bạn giữ nguyên đơn đã chốt'),
    change_accepted: x('You accepted the change. The customer needs to agree to the new terms.', 'Bạn đã nhận thay đổi. Khách cần đồng ý điều khoản mới.'),
    cancel: e.accept ? x('You cancelled the order', 'Bạn đã hủy đơn') : x('You kept the order open. The customer has to agree again.', 'Bạn vẫn giữ đơn. Khách cần đồng ý lại.'),
    reopen: x('You reopened the order', 'Bạn đã mở lại đơn'), close_support: x('You marked the after-sales case as handled', 'Bạn đã xử lý xong phần đổi trả'),
    reject_reading: x('You said this message was read wrong', 'Bạn báo tin này bị đọc sai'), checked: x('You checked this reading', 'Bạn đã kiểm tra cách đọc này'),
    accept: x(`You checked that “${(e.words ?? []).join('”, “')}” adds nothing to the offer`, `Bạn xác nhận “${(e.words ?? []).join('”, “')}” không thêm gì vào đề nghị`), refuse: x('You recorded a no to this offer', 'Bạn ghi nhận khách không đồng ý'),
    read_by_you: e.changed ? x('You read this message yourself and recorded what it says', 'Bạn tự đọc tin này và ghi lại nội dung') : x('You read this message yourself. It didn’t change the order.', 'Bạn đã tự đọc tin này. Đơn không đổi.') + words,
  }
  if ((e.kind === 'accept' && !e.words?.length) || e.kind === 'checked') return null // shown on the message itself
  return <div className="priv"><Icon n="lock" s={14} /><p><span className="sr">{x('Private note: ', 'Ghi chú riêng: ')}</span>{e.kind === 'correct' ? <>{x('You corrected the order: ', 'Bạn đã sửa đơn: ')}<Diffs d={e.changes} /></> : e.text ? e.text[lang] : text[e.kind] ?? L({ en: e.kind, vi: e.kind })}</p></div>
}

const FAIL: Record<string, Bi> = {
  offline: { en: 'live AI is off', vi: 'AI trực tiếp đang tắt' }, timeout: { en: 'the AI took too long', vi: 'AI phản hồi quá lâu' }, budget_exhausted: { en: 'the AI budget is used up', vi: 'đã hết ngân sách AI' },
  model_unavailable: { en: 'the AI service is unavailable', vi: 'dịch vụ AI không khả dụng' },
  key_rejected: { en: 'the AI key was refused', vi: 'khóa AI bị từ chối' }, credit_exhausted: { en: 'the AI account is out of credit', vi: 'tài khoản AI đã hết tiền' }, rate_limited: { en: 'the AI is busy', vi: 'AI đang quá tải' }, overloaded: { en: 'the AI is busy', vi: 'AI đang quá tải' },
}

/** The suggested reply and the merchant's own draft. They never overwrite each other. */
function ReplyDock({ showTr }: { showTr: boolean }) {
  const { conv, api, job, lang, draft, picked, L, saving } = useDesk(), x = useX()
  const ta = useRef<HTMLTextAreaElement>(null), [why, setWhy] = useState(false), [peek, setPeek] = useState(false)
  const r = conv.reply, o = conv.order, l = conv.voice.language, other: 'en' | 'vi' = l === 'vi' ? 'en' : 'vi'
  const plan = r.kind === 'offer' ? o.options.find((k) => k.key === picked) ?? o.options.find((k) => k.key === r.option) : undefined
  const body = plan ? plan.text : r.text, text = body?.[l] ?? '', tr = body?.[other] ?? ''
  const style = r.style ?? 'default', busy = job?.kind === 'reading' || job?.kind === 'writing'
  const him = conv.voice.customer === 'anh' ? 'him' : conv.voice.customer === 'chị' ? 'her' : 'them'
  const open = o.requirements.filter((k) => k.id === 'question')
  useEffect(() => { setWhy(false); setPeek(false) }, [conv.events.length])
  useLayoutEffect(() => { const t = ta.current; if (t) { t.style.height = 'auto'; t.style.height = Math.min(t.scrollHeight, 168) + 'px' } }, [draft, conv.id])
  const sendText = (t: string, elsewhere = false) => { if (t.trim()) void api.send(conv.id, t.trim(), elsewhere) }
  const sendSuggestion = () => (plan ? void api.offer(conv.id, plan.key) : sendText(text))
  const put = (t: string) => { api.draft(conv.id, t); setTimeout(() => { ta.current?.focus(); ta.current?.setSelectionRange(t.length, t.length) }, 0) }
  const edit = () => { put(draft ? `${draft.trimEnd()}\n${text}` : text); if (plan) api.toast({ text: { en: 'Your own wording won’t be recorded as an exact offer. Send the suggestion as it is to do that.', vi: 'Câu tự sửa sẽ không được ghi là lời đề nghị chính xác. Muốn ghi thì gửi nguyên câu gợi ý.' } }) }
  const copy = async () => {
    let ok = true
    try { await navigator.clipboard.writeText(text) } catch { const a = document.createElement('textarea'); a.value = text; document.body.append(a); a.select(); ok = document.execCommand('copy'); a.remove() }
    api.toast(ok ? { text: { en: 'Copied. It isn’t recorded as sent yet.', vi: 'Đã chép. Chưa ghi là đã gửi.' }, act: { label: { en: 'I sent it', vi: 'Tôi đã gửi' }, run: sendSuggestion } } : { tone: 'warn', text: { en: 'Your browser blocked copying. Select the text and copy it yourself.', vi: 'Trình duyệt chặn sao chép. Bạn bôi đen rồi chép giúp nhé.' } })
  }
  const styles: [Style, string][] = [['short', x('Shorter', 'Ngắn hơn')], ['friendly', x('Warmer', 'Thân thiện hơn')], ['formal', x('More formal', 'Trang trọng hơn')]]
  const compact = !!draft.trim() && !peek, held = conv.pending?.held
  const ask = () => void api.compose(conv.id, 'default')
  const wait = o.next === 'done' ? x('Order confirmed. Nothing to reply to.', 'Đơn đã chốt. Không cần trả lời gì.')
    : o.next === 'read' ? (held && held.kind !== 'unclear' ? x('Check how the last message was read, then a reply appears here.', 'Kiểm tra cách đọc tin cuối, rồi câu trả lời sẽ hiện ở đây.') : x('Read the last message first, then a reply appears here.', 'Đọc tin cuối trước, rồi câu trả lời sẽ hiện ở đây.'))
      : o.next === 'workshop' ? x('Next, ask the workshop.', 'Tiếp theo, hỏi xưởng.') : o.next === 'courier' ? x('Next, ask the courier.', 'Tiếp theo, hỏi bên giao hàng.')
        : ['fee', 'grant', 'vouch', 'cancel', 'change', 'aftersales'].includes(o.next) ? x('Your decision comes first. It’s in the order.', 'Cần bạn quyết định trước, xem trong đơn.') : x(`Waiting for ${conv.name}.`, `Đang chờ ${conv.name}.`)

  return (
    <div className="dock">
      {busy ? <div className="ghost" role="status"><span className="sr">{x('Preparing a reply', 'Đang soạn câu trả lời')}</span><span className="sk" /><span className="sk w60" />{job?.kind === 'writing' && <button type="button" className="u" onClick={() => void api.stop(conv.id)}>{x('Stop', 'Dừng')}</button>}</div>
        : !conv.events.length ? null
          : o.can_confirm && r.kind === 'none' ? <div className="wait ready"><Icon n="check" /><p>{x(`${conv.name} agreed to everything. Confirm the order, then tell ${him}.`, `${conv.name} đã đồng ý hết. Chốt đơn rồi báo khách nhé.`)}</p><Btn v="text" onClick={ask}>{x('Reply first', 'Trả lời trước')}</Btn><Btn v="main" disabled={saving} onClick={() => void api.act(conv.id, 'confirm')}>{x('Confirm order', 'Chốt đơn')}</Btn></div>
            : r.kind === 'none' || (r.kind === 'reply' && r.waiting && o.next !== 'done') ? <div className="wait"><Icon n="clock" s={18} /><p>{wait}{open.length > 0 && o.next !== 'read' && <> {x(`${conv.name} still needs an answer on `, `${conv.name} đang chờ trả lời về `)}{open.map((q) => L(q.label)).join(', ')}.</>}</p>{!['read'].includes(o.next) && <Btn v="text" onClick={ask}>{o.next === 'done' ? x('Write a thank-you', 'Soạn lời cảm ơn') : x('Suggest a follow-up', 'Gợi ý tin nhắc')}</Btn>}</div>
              : null}
      {!busy && (r.kind === 'offer' || r.kind === 'reply') && !(r.kind === 'reply' && r.waiting && o.next !== 'done' && !peek) && text && <section className={`ghost ${compact ? 'compact' : ''}`} aria-label={x('Suggested reply', 'Câu trả lời gợi ý')}>
        <h2>{plan ? (plan.scope === 'full' ? x('Final terms, ready to send', 'Điều khoản cuối, có thể gửi') : x('Exact dates, ready to send', 'Ngày giao chính xác, có thể gửi')) : conv.draft.older && draft ? x('Updated suggestion', 'Gợi ý mới') : x('Suggested reply', 'Câu trả lời gợi ý')}{!plan && style !== 'default' && <span>{styles.find((s) => s[0] === style)?.[1]}</span>}</h2>
        <div className="g-s"><p className="g-t" lang={l}>{text}</p>
          {!compact && showTr && <p className="t" lang={other}>{tr}</p>}
          {!compact && why && <div className="based">
            {plan ? <p>{x('Every quantity, date and amount here comes from the order engine. Sending it records these exact terms, and only a yes to them counts.', 'Mọi số lượng, ngày và số tiền đều do hệ thống đơn tính. Gửi đi sẽ ghi đúng điều khoản này, và chỉ lời đồng ý với nó mới tính.')}</p>
              : <>
                {r.facts && r.facts.length > 0 ? <dl>{r.facts.map((f) => <div key={f.label.en}><dt>{L(f.label)}</dt><dd>{L(f.value)}<small>{L(f.source)}</small></dd></div>)}</dl> : <p>{x('Uses only what’s in this conversation. It makes no promise about price, stock or dates.', 'Chỉ dùng nội dung trong đoạn chat. Không hứa gì về giá, hàng hay ngày giao.')}</p>}
                {!!r.unchecked?.length && <p>{x('Not promised, because it isn’t known yet: ', 'Không hứa vì chưa rõ: ')}{r.unchecked.map(L).join(', ')}.</p>}
                <p className="mute">{r.source === 'ai' ? x('AI chose which checked sentences to use. It can’t write a price, date or promise of its own.', 'AI chọn câu từ những câu đã kiểm tra. AI không tự viết giá, ngày hay lời hứa.') : r.reason && FAIL[r.reason] ? x(`Standard wording, because ${FAIL[r.reason].en}.`, `Câu mẫu, vì ${FAIL[r.reason].vi}.`) : x('Standard wording filled from checked facts. No live AI.', 'Câu mẫu điền từ dữ liệu đã kiểm tra. Không dùng AI trực tiếp.')}</p>
              </>}
          </div>}
        </div>
        {compact ? <div className="g-a">
          {conv.draft.older && <span className="mute">{x(`${conv.name} wrote again after you started your draft.`, `${conv.name} nhắn thêm sau khi bạn viết nháp.`)}</span>}
          <Btn onClick={() => { const old = draft; put(text); api.toast({ text: { en: 'Your draft was replaced', vi: 'Đã thay bản nháp' }, act: { label: { en: 'Undo', vi: 'Hoàn tác' }, run: () => api.draft(conv.id, old) } }) }}>{x('Replace my draft', 'Thay bản nháp')}</Btn>
          <Btn onClick={() => put(`${draft.trimEnd()}\n${text}`)}>{x('Add to my draft', 'Thêm vào nháp')}</Btn>
          <Btn v="text" onClick={() => setPeek(true)}>{x('Read it all', 'Xem hết')}</Btn>
        </div> : <div className="g-a">
          <Btn v="main" disabled={saving} onClick={sendSuggestion}>{plan ? x('Send these terms', 'Gửi điều khoản này') : x('Send', 'Gửi')}</Btn>
          <Btn onClick={edit}>{draft.trim() ? x('Add to my draft', 'Thêm vào nháp') : x('Edit', 'Sửa')}</Btn>
          <Btn v="text" icon="copy" className="cp" onClick={copy}><span>{x('Copy', 'Chép')}</span></Btn>
          <span className="grow" />
          <Btn v="text" className="why" aria-expanded={why} onClick={() => setWhy(!why)}>{x('Why this?', 'Vì sao?')}</Btn>
          {!plan && <Menu label={x('Rewrite', 'Viết lại')} text={x('Rewrite', 'Viết lại')} icon="down" v="text" up items={styles.map(([k, t]) => ({ label: style === k ? `${t} ✓` : t, run: () => void api.compose(conv.id, style === k ? 'default' : k) }))} />}
        </div>}
      </section>}
      <form className="comp" onSubmit={(e) => { e.preventDefault(); sendText(draft) }}>
        <textarea ref={ta} rows={1} value={draft} maxLength={2000} lang={l} aria-label={x(`Your message to ${conv.name}`, `Tin nhắn cho ${conv.name}`)} placeholder={x('Write a message', 'Nhập tin nhắn')} onChange={(e) => api.draft(conv.id, e.target.value)} onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing && matchMedia('(pointer: fine)').matches) { e.preventDefault(); sendText(draft) } }} />
        {draft.trim() && <Menu label={x('More ways to finish', 'Lựa chọn khác')} icon="more" up items={[{ label: x('I already sent this elsewhere', 'Tôi đã gửi câu này ở nơi khác'), sub: x('Records it, sends nothing', 'Chỉ ghi lại, không gửi'), run: () => sendText(draft, true) }, { label: x('Clear draft', 'Xóa nháp'), run: () => { const old = draft; api.draft(conv.id, ''); api.toast({ text: { en: 'Draft cleared', vi: 'Đã xóa nháp' }, act: { label: { en: 'Undo', vi: 'Hoàn tác' }, run: () => api.draft(conv.id, old) } }) } }]} />}
        <button type="submit" className="btn btn-main round" disabled={!draft.trim() || saving} aria-label={x('Send', 'Gửi')}><Icon n="send" /></button>
      </form>
    </div>
  )
}
