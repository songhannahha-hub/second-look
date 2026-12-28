import { useEffect, useState } from 'react'
import { Problem } from '../api'
import { addDays, colorName, topics } from '../text'
import type { Bi, EditLine, Manual } from '../types'
import { Btn, Delta, Icon, Quote, useX } from './kit'
import { areaName, LineEditor } from './Order'
import { useDesk } from './store'

const WHY: Record<string, Bi> = {
  offline: { en: 'Live AI is off, and this message isn’t one of the prepared examples. Nothing was changed.', vi: 'AI trực tiếp đang tắt và tin này không có trong ví dụ soạn sẵn. Chưa thay đổi gì.' },
  model_unavailable: { en: 'The AI service isn’t available. Nothing was changed, and you can still handle this yourself.', vi: 'Dịch vụ AI không khả dụng. Chưa thay đổi gì, bạn vẫn tự xử lý được.' },
  timeout: { en: 'The AI took too long. Nothing was changed.', vi: 'AI phản hồi quá lâu. Chưa thay đổi gì.' },
  budget_exhausted: { en: 'The AI budget for this session is used up. Nothing was changed.', vi: 'Đã hết ngân sách AI của phiên này. Chưa thay đổi gì.' },
  cancelled: { en: 'You stopped the reading. Nothing was changed.', vi: 'Bạn đã dừng việc đọc. Chưa thay đổi gì.' },
  network: { en: 'The connection dropped. Nothing was changed.', vi: 'Mất kết nối. Chưa thay đổi gì.' },
}

/** The last message is unread, unclear, or carries something only a person may accept. */
export function ReadStep({ onEdit }: { onEdit: () => void }) {
  const { conv, api, trouble, job, L, saving } = useDesk(), x = useX(), p = conv.pending!, held = p.held
  const [own, setOwn] = useState(false), [cue, setCue] = useState<{ words: Bi[]; run: () => void } | null>(null)
  const e = conv.events.find((k) => k.type === 'message' && k.index === p.message), text = e?.type === 'message' ? e.text : ''
  const guard = async (f: (ok: boolean) => Promise<unknown>) => {
    try { await f(false); setCue(null) } catch (err) {
      if (err instanceof Problem && err.code === 'cue') setCue({ words: err.body.cues, run: () => void f(true).then(() => setCue(null)).catch(api.complain) })
      else api.complain(err)
    }
  }
  const decide = (d: 'apply' | 'accept' | 'refuse') => void guard((ok) => api.decide(conv.id, d, ok))
  const quote = <button type="button" className="link" onClick={() => api.trace([`m${p.message}`])}><Quote>{text}</Quote></button>
  const warn = cue && <div className="cue" role="alert"><p><Icon n="alert" s={16} />{x(`This message seems to mention ${cue.words.map((w) => w.en).join(' and ')}.`, `Tin này có vẻ nhắc ${cue.words.map((w) => w.vi).join(' và ')}.`)}</p><p>{x('Record it, or confirm that it asks for nothing. Your answer is kept in the history.', 'Hãy ghi lại, hoặc xác nhận là không có yêu cầu gì. Câu trả lời của bạn được lưu lại.')}</p><Btn disabled={saving} onClick={cue.run}>{x('It sets no condition', 'Không có điều kiện')}</Btn></div>
  const more = p.count > 1 && <p className="mute">{x(`${p.count - 1} more after this one.`, `Còn ${p.count - 1} tin sau tin này.`)}</p>
  if (job?.kind === 'reading') return null
  const says = held && <ul className="says">{held.changes.map((d, i) => <li key={i}>{L(d.label)} <Delta from={d.from} to={d.to} /></li>)}{held.says.map((s, i) => <li key={i}>{L(s)}</li>)}</ul>
  const terms = p.terms && <p className="terms">{L(p.terms)}</p>
  const wrong = <Btn v="text" onClick={() => setOwn(true)}>{x('That’s not right', 'Không đúng')}</Btn>
  const frame = (title: string, body: React.ReactNode, acts: React.ReactNode, note?: string) => <section className="step-c" aria-label={x('Next step', 'Việc tiếp theo')}><h3>{title}</h3>{quote}{body}{note && <p className="mute">{note}</p>}{warn}<div className="acts">{acts}</div>{more}</section>

  if (held && !own) switch (held.kind) {
    case 'accept': return p.cues.length ? frame(x('Check the attached terms', 'Kiểm tra điều kiện đi kèm'), terms, wrong, x('Record the terms or ask for a clear answer before accepting.', 'Ghi lại điều kiện hoặc hỏi lại khách trước khi xác nhận.')) : frame(x(`Did ${conv.name} agree to these exact terms?`, `${conv.name} đồng ý đúng các điều khoản này?`), <>{terms}{says}</>, <><Btn v="main" disabled={saving} onClick={() => decide('accept')}>{x('Yes, they agreed', 'Đúng, khách đồng ý')}</Btn>{wrong}</>, x('Only your check of their words records a yes. AI can’t accept for them.', 'Chỉ khi bạn kiểm tra lời khách thì mới ghi là đồng ý. AI không thể đồng ý thay.'))
    case 'refuse': return frame(x('They seem to be saying no', 'Có vẻ khách không đồng ý'), says, <><Btn v="main" disabled={saving} onClick={() => decide('refuse')}>{x('Record a no', 'Ghi là không đồng ý')}</Btn>{wrong}</>)
    case 'cancel': return frame(x('They seem to want to cancel', 'Có vẻ khách muốn hủy đơn'), null, <><Btn v="main" disabled={saving} onClick={() => decide('apply')}>{x('Yes, they want to cancel', 'Đúng, khách muốn hủy')}</Btn>{wrong}</>, x('This records their request. You decide what happens next.', 'Thao tác này chỉ ghi yêu cầu. Bạn quyết định bước tiếp theo.'))
    case 'withdraws': return frame(x('They seem to be taking back their yes', 'Có vẻ khách rút lại lời đồng ý'), says, <><Btn v="main" disabled={saving} onClick={() => decide('apply')}>{x('Yes, record that', 'Đúng, ghi lại')}</Btn>{wrong}</>)
    case 'masked': return frame(x('Check this reading', 'Kiểm tra cách đọc này'), says, <><Btn v="main" disabled={saving} onClick={() => decide('apply')}>{x('Looks right', 'Đúng rồi')}</Btn>{wrong}</>, x('An address or phone number was hidden from the AI, so please check it yourself.', 'Địa chỉ hoặc số điện thoại đã được che với AI, nên bạn kiểm tra giúp.'))
    case 'derived': return frame(x('Check these numbers', 'Kiểm tra các con số này'), says, <><Btn v="main" disabled={saving} onClick={() => decide('apply')}>{x('Yes, that’s what they meant', 'Đúng ý khách')}</Btn>{wrong}</>, x('They didn’t type these exact amounts. They were worked out from what they said, so please check.', 'Khách không gõ đúng các số này. Số được suy ra từ lời khách nên bạn kiểm tra giúp.'))
    case 'terms': return frame(x('They set terms. Check them first', 'Khách đặt điều kiện. Kiểm tra trước nhé'), says, <><Btn v="main" disabled={saving} onClick={() => decide('apply')}>{x('Record these terms', 'Ghi các điều kiện này')}</Btn>{wrong}</>, x('Recording doesn’t mean you accept them. It keeps them open until they’re met.', 'Ghi lại không có nghĩa là shop chấp nhận. Điều kiện sẽ để mở đến khi được đáp ứng.'))
  }
  const why = p.rejected ? { en: 'You said it was read wrong, so it’s yours to read.', vi: 'Bạn báo đọc sai, nên bạn tự đọc nhé.' } : held?.kind === 'unclear' ? { en: 'The reader wasn’t sure what they meant, so nothing was changed. The suggested reply asks them.', vi: 'Chưa rõ ý khách nên chưa đổi gì. Câu trả lời gợi ý sẽ hỏi lại khách.' } : WHY[trouble?.code ?? ''] ?? { en: 'This message couldn’t be read safely, so nothing was changed.', vi: 'Tin này chưa đọc được chắc chắn nên chưa đổi gì.' }
  const again = trouble && !['offline', 'budget_exhausted'].includes(trouble.code) && !own
  return <section className="step-c" aria-label={x('Next step', 'Việc tiếp theo')}>
    <h3>{x('Read this one yourself', 'Bạn tự đọc tin này nhé')}</h3>{quote}<p className="mute">{L(why)}</p>{more}
    {again && <div className="acts"><Btn onClick={() => api.retryRead(conv.id, p.message)}>{x('Try the AI again', 'Thử lại AI')}</Btn></div>}
    {p.answers_offer && terms}
    {p.answers_offer && !!p.cues.length && <p className="mute">{x('Check the conditions below. Ask for a clear answer to the updated offer.', 'Kiểm tra điều kiện bên dưới và hỏi lại khách về đề nghị mới.')}</p>}
    {p.answers_offer && !held && <div className="acts">{!p.cues.length && <Btn v="main" disabled={saving} onClick={() => decide('accept')}>{x('They agreed to my exact offer', 'Khách đồng ý đúng đề nghị')}</Btn>}<Btn disabled={saving} onClick={() => decide('refuse')}>{x('They said no', 'Khách không đồng ý')}</Btn></div>}
    <ManualForm guard={guard} warn={warn} changed={() => setCue(null)} />
  </section>
}

function ManualForm({ guard, warn, changed }: { guard: (f: (ok: boolean) => Promise<unknown>) => Promise<void>; warn: React.ReactNode; changed: () => void }) {
  const { conv, view, api, L, lang, saving } = useDesk(), x = useX(), o = conv.order
  const [on, setOn] = useState<string[]>([]), [lines, setLines] = useState<EditLine[]>(() => o.lines.map((k) => ({ id: k.id, product: k.product, color: k.color, size: k.size, quantity: k.quantity }))), [edit, setEdit] = useState<number | 'new' | null>(o.lines.length ? null : 'new')
  const [ask, setAsk] = useState<string[]>([]), [kind, setKind] = useState('before'), [day, setDay] = useState(addDays(view.shop.today, 4)), [area, setArea] = useState(o.area ?? view.shop.areas[0]), [drop, setDrop] = useState<string[]>([]), [term, setTerm] = useState('')
  // A warning belongs to what was on the form when it appeared.
  useEffect(changed, [on, lines, ask, kind, day, area, drop, term])
  const has = (k: string) => on.includes(k), flip = (k: string) => setOn((s) => (s.includes(k) ? s.filter((z) => z !== k) : [...s, k]))
  const tick = (k: string, en: string, vi: string) => <label><input type="checkbox" checked={has(k)} onChange={() => flip(k)} /><span>{x(en, vi)}</span></label>
  const body = (): Manual => ({
    lines: has('order') ? lines : null, questions: has('ask') ? ask : [], area: has('area') ? area : null, cancel: has('cancel'), split: has('split'), withdraws: has('withdraws'), released: has('drop') ? drop : [],
    conditions: [...(has('date') ? [{ kind, day }] : []), ...(has('free') ? [{ kind: 'free_shipping' }] : []), ...(has('nofee') ? [{ kind: 'no_extra_fee' }] : []), ...(has('single') ? [{ kind: 'single' }] : []), ...(has('other') ? [{ kind: 'other', text: term.trim() }] : [])],
  })
  const ready = on.length > 0 && !(has('ask') && !ask.length) && !(has('drop') && !drop.length) && !(has('other') && !term.trim()) && edit !== 'new'
  return <form className="man" onSubmit={(e) => { e.preventDefault(); void guard((ok) => api.manual(conv.id, { ...body(), acknowledge: ok })) }}>
    <fieldset className="opts one"><legend>{x('What does it say?', 'Tin này nói gì?')}</legend>
      {tick('order', 'Changes the order', 'Thay đổi đơn')}
      {has('order') && <div className="sub">{lines.map((k, i) => (edit === i ? <LineEditor key={i} plain line={k} onDone={() => setEdit(null)} onSave={(e) => setLines((s) => s.map((z, n) => (n === i ? e : z)))} /> : <button key={i} type="button" className="mini" onClick={() => setEdit(i)}><span>{L(view.shop.products.find((p) => p.id === k.product)?.name ?? { en: 'Item', vi: 'Món' })}, {k.color ? colorName(k.color, lang) : '?'}, {k.size ?? '?'}</span><b>{k.quantity || x('removed', 'bỏ')}</b></button>))}
        {edit === 'new' ? <LineEditor plain onDone={() => setEdit(null)} onSave={(e) => setLines((s) => [...s, { ...e, id: null }])} /> : <Btn v="text" icon="plus" onClick={() => setEdit('new')}>{x('Add item', 'Thêm món')}</Btn>}</div>}
      {tick('ask', 'Asks a question', 'Hỏi thông tin')}
      {has('ask') && <div className="sub picks">{topics.map(([k, b]) => <button key={k} type="button" aria-pressed={ask.includes(k)} onClick={() => setAsk((s) => (s.includes(k) ? s.filter((z) => z !== k) : [...s, k]))}>{L(b)}</button>)}</div>}
      {tick('date', 'Needs it by a date', 'Cần trước một ngày')}
      {has('date') && <div className="sub two"><select aria-label={x('Kind of deadline', 'Loại hạn')} value={kind} onChange={(e) => setKind(e.target.value)}><option value="before">{x('before', 'trước')}</option><option value="by">{x('by, including', 'chậm nhất')}</option><option value="after">{x('only after', 'chỉ sau')}</option></select><input type="date" aria-label={x('Date', 'Ngày')} value={day} min={view.shop.today} required onChange={(e) => setDay(e.target.value)} /></div>}
      {tick('area', 'Says where to deliver', 'Cho biết nơi giao')}
      {has('area') && <div className="sub"><select aria-label={x('Area', 'Khu vực')} value={area} onChange={(e) => setArea(e.target.value)}>{view.shop.areas.map((a) => <option key={a} value={a}>{areaName(a, x)}</option>)}</select></div>}
      {tick('free', 'Only with free shipping', 'Chỉ lấy nếu miễn phí ship')}
      {tick('nofee', 'No extra fee allowed', 'Không chịu thêm phí')}
      {tick('single', 'One delivery only', 'Chỉ giao một lần')}
      {tick('other', 'Sets another condition', 'Đặt điều kiện khác')}
      {has('other') && <div className="sub"><input aria-label={x('Their words', 'Lời khách')} value={term} maxLength={300} onChange={(e) => setTerm(e.target.value)} placeholder={x('Copy their words', 'Ghi đúng lời khách')} /></div>}
      {tick('split', 'Two deliveries are fine', 'Giao 2 lần cũng được')}
      {o.conditions.length > 0 && tick('drop', 'Drops an earlier condition', 'Bỏ một điều kiện trước đó')}
      {has('drop') && <div className="sub picks">{o.conditions.map((c) => <button key={c.kind} type="button" aria-pressed={drop.includes(c.kind)} onClick={() => setDrop((s) => (s.includes(c.kind) ? s.filter((z) => z !== c.kind) : [...s, c.kind]))}>{L(c.label)}</button>)}</div>}
      {o.agreed_total !== null && tick('withdraws', 'Takes back their yes', 'Rút lại lời đồng ý')}
      {tick('cancel', 'Wants to cancel', 'Muốn hủy đơn')}
    </fieldset>
    {warn}
    <div className="acts">{on.length ? <Btn type="submit" v="main" disabled={!ready || saving}>{x('Record what it says', 'Ghi lại nội dung')}</Btn> : <Btn type="submit" v="main" disabled={saving}>{x('It changes nothing', 'Không thay đổi gì')}</Btn>}</div>
  </form>
}
