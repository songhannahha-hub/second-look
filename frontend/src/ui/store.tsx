import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { call, Problem, uid } from '../api'
import type { Bi, Chat, EditLine, Lang, Manual, Style, View } from '../types'

export interface Toast { text: Bi; tone?: 'ok' | 'warn'; act?: { label: Bi; run: () => void } }
export interface Trouble { code: string; at: number } // why a message, reply or question could not be handled
interface Job { key: string; kind: 'reading' | 'writing' | 'asking' }
interface LocalDraft { text: string; revision: number; saved: string }

const PREFS = 'second-look-desk-prefs'
const prefs = () => { try { return JSON.parse(localStorage.getItem(PREFS) ?? '{}') as { lang?: Lang; tr?: boolean; seen?: boolean; sel?: string } } catch { return {} } }
const fingerprint = (c?: Chat | null) => (c ? JSON.stringify([c.order, c.events.length, c.pending?.message]) : '')

const SAY: Record<string, Bi> = {
  network: { en: 'Not saved. Your text is still here. Check the connection and try again.', vi: 'Chưa lưu được. Nội dung bạn gõ vẫn còn. Kiểm tra kết nối rồi thử lại.' },
  stale: { en: 'This order changed somewhere else. Check it, then try again. Your draft is safe.', vi: 'Đơn vừa thay đổi ở nơi khác. Xem lại rồi thử lại nhé. Bản nháp vẫn còn.' },
  session: { en: 'This session ended. Reload the page to start again.', vi: 'Phiên này đã kết thúc. Tải lại trang để bắt đầu lại.' },
  failed: { en: 'That didn’t work, and nothing was changed.', vi: 'Chưa làm được, và chưa có gì thay đổi.' },
}

function useStoreValue() {
  const p = useRef(prefs())
  const url = new URLSearchParams(location.search)
  const [lang, setLang] = useState<Lang>(url.get('lang') === 'vi' ? 'vi' : url.get('lang') === 'en' ? 'en' : p.current.lang ?? 'en')
  const [tr, setTr] = useState(p.current.tr ?? true), [seen, setSeen] = useState(p.current.seen ?? false)
  const [view, setView] = useState<View | null>(null), [chats, setChats] = useState<Record<string, Chat>>({}), [sel, setSel] = useState('')
  const [fatal, setFatal] = useState<string | null>(null), [toast, setToast] = useState<Toast | null>(null)
  const [jobs, setJobs] = useState<Record<string, Job>>({}), [trouble, setTrouble] = useState<Record<string, Trouble>>({}), [askError, setAskError] = useState<Record<string, string>>({})
  const [saving, setSaving] = useState(0), [drafts, setDrafts] = useState<Record<string, LocalDraft>>({}), [pick, setPick] = useState<Record<string, string>>({})
  const [focusMsg, setFocusMsg] = useState<{ ids: string[]; line?: string; n: number; auto?: boolean } | null>(null)

  const live = useRef({ version: -1, sel: '', chats: {} as Record<string, Chat>, drafts: {} as Record<string, LocalDraft>, jobs: {} as Record<string, Job> })
  live.current.sel = sel
  const line = useRef<Promise<unknown>>(Promise.resolve())
  const tried = useRef(new Set<string>()), timers = useRef<Record<string, ReturnType<typeof setTimeout>>>({})
  const running = (chat: string): Job | undefined => live.current.jobs[chat]
  const job = (chat: string, j: Job | null) => { const next = { ...live.current.jobs }; if (j) next[chat] = j; else delete next[chat]; live.current.jobs = next; setJobs(next) }

  useEffect(() => { document.documentElement.lang = lang; try { localStorage.setItem(PREFS, JSON.stringify({ lang, tr, seen, sel })) } catch { /* preferences are optional */ } }, [lang, tr, seen, sel])

  /** Accept a snapshot unless a newer one is already on screen. */
  const adopt = useCallback((v: View) => {
    if (v.version < live.current.version) return false
    live.current.version = v.version
    setView(v)
    if (v.chat) {
      const c = v.chat, mine = live.current.drafts[c.id]
      live.current.chats = { ...live.current.chats, [c.id]: c }; setChats(live.current.chats)
      // Unsaved typing always wins over the copy the server sent back.
      if (!mine || mine.text === mine.saved) { live.current.drafts = { ...live.current.drafts, [c.id]: { text: c.draft.text, revision: Math.max(c.draft.revision, mine?.revision ?? 0), saved: c.draft.text } }; setDrafts(live.current.drafts) }
    }
    return true
  }, [])
  const load = useCallback(async (chat?: string) => { const v = await call<View>('GET', `/view${chat ? `?chat=${encodeURIComponent(chat)}` : ''}`); adopt(v); return v }, [adopt])

  const begin = useCallback(async (fresh = false) => {
    try {
      const v = await call<View>('POST', `/session${fresh ? '?fresh=true' : ''}`)
      if (fresh) { live.current = { version: -1, sel: '', chats: {}, drafts: {}, jobs: {} }; tried.current.clear(); setChats({}); setDrafts({}); setTrouble({}); setJobs({}); setPick({}); setAskError({}) }
      const want = !fresh && p.current.sel && v.inbox.some((r) => r.id === p.current.sel) ? p.current.sel : v.chat?.id ?? ''
      adopt(v); setSel(want); setFatal(null)
      if (want !== v.chat?.id) await load(want)
    } catch (e) { setFatal(e instanceof Problem ? e.code : 'failed') }
  }, [adopt, load])
  const booted = useRef(false)
  useEffect(() => { if (!booted.current) { booted.current = true; void begin(url.has('fresh')) } }, [])

  const complain = useCallback((e: unknown) => {
    const q = e instanceof Problem ? e : null
    if (q?.code === 'blocked' && q.body?.detail) setToast({ tone: 'warn', text: { en: q.body.detail, vi: q.body.detail } })
    else setToast({ tone: 'warn', text: SAY[q?.code ?? 'failed'] ?? SAY.failed })
  }, [])

  /** One write at a time, each against the newest version. A clash is replayed only if this chat did not move. */
  const write = useCallback((chat: string, path: string, body: object = {}, quiet = false): Promise<View | null> => {
    const before = fingerprint(live.current.chats[chat])
    const run = async (): Promise<View | null> => {
      setSaving((n) => n + 1)
      const key = uid()
      try {
        for (let turn = 0; ; turn++) {
          try { const v = await call<View>('POST', `/chats/${chat}/${path}`, { ...body, key: turn ? `${key}-${turn}` : key, expected: live.current.version }); adopt(v); return v } catch (e) {
            if (!(e instanceof Problem) || e.code !== 'stale' || turn > 1) throw e
            await load(chat)
            if (fingerprint(live.current.chats[chat]) !== before) throw e
          }
        }
      } catch (e) { if (quiet) throw e; complain(e); return null } finally { setSaving((n) => n - 1) }
    }
    const next = line.current.then(run, run)
    line.current = next.catch(() => null)
    return next
  }, [adopt, complain, load])

  /** Model work runs beside the write queue, can be cancelled, and is dropped when it is out of date. */
  const model = useCallback(async (chat: string, kind: Job['kind'], path: string, body: object, message: number): Promise<any> => {
    if (running(chat)) return null
    await line.current.catch(() => null)
    if (running(chat)) return null
    for (let turn = 0; ; turn++) {
      const key = uid()
      job(chat, { key, kind })
      try {
        const r = await call<any>('POST', `/chats/${chat}/${path}`, { ...body, key, expected: live.current.version })
        if (running(chat)?.key !== key) return null // superseded or cancelled
        job(chat, null); adopt(r.view ?? r)
        setTrouble((t) => { const { [chat]: _, ...rest } = t; return rest })
        return r
      } catch (e) {
        const code = e instanceof Problem ? e.code : 'failed', mine = running(chat)?.key === key
        if (mine) job(chat, null)
        if (!mine || code === 'cancelled') return null
        if (code === 'stale' && turn < 1) { await load(chat).catch(() => null); const c = live.current.chats[chat]; if (kind === 'reading' ? c?.pending?.message === message : true) continue }
        if (kind === 'asking') setAskError((a) => ({ ...a, [chat]: code })); else setTrouble((t) => ({ ...t, [chat]: { code, at: message } }))
        await load(chat).catch(() => null)
        return null
      }
    }
  }, [adopt, load])

  const read = useCallback(async (chat: string, message: number) => {
    const r = await model(chat, 'reading', 'read', {}, message)
    if (r?.applied && chat === live.current.sel) {
      const e = live.current.chats[chat].events.find((k) => k.type === 'message' && k.index === message)
      if (e?.type === 'message' && e.changes.some((d) => d.from !== null)) setFocusMsg((f) => ({ ids: [e.id], n: (f?.n ?? 0) + 1, auto: true }))
    }
  }, [model])
  const compose = useCallback((chat: string, style: Style) => model(chat, 'writing', 'reply', { style }, -1), [model])

  const conv = chats[sel] ?? null
  // Read what just arrived, then prepare a reply. Each is attempted once per message or state.
  useEffect(() => {
    if (!conv || jobs[conv.id] || saving) return
    const q = conv.pending
    if (q && !q.held && !q.rejected && trouble[conv.id]?.at !== q.message) { const k = `${conv.id}:r${q.message}`; if (!tried.current.has(k)) { tried.current.add(k); void read(conv.id, q.message); return } }
    if (conv.reply.kind === 'none' && conv.reply.needed) { const k = `${conv.id}:w${view?.version}`; if (!tried.current.has(k)) { tried.current.add(k); void compose(conv.id, 'default') } }
  }, [conv, jobs, saving, trouble, view?.version, read, compose])
  useEffect(() => { if (!focusMsg?.auto) return; const t = setTimeout(() => setFocusMsg(null), 3400); return () => clearTimeout(t) }, [focusMsg?.n])
  // Another window may have changed things while this one was in the background.
  useEffect(() => { const f = () => { if (document.visibilityState === 'visible' && live.current.sel) void load(live.current.sel).catch(() => null) }; document.addEventListener('visibilitychange', f); return () => document.removeEventListener('visibilitychange', f) }, [load])

  const saveDraft = useCallback(async (chat: string, keepalive = false) => {
    const d = live.current.drafts[chat]
    if (!d || d.text === d.saved) return
    const text = d.text
    const put = (o: Partial<LocalDraft>) => { live.current.drafts = { ...live.current.drafts, [chat]: { ...live.current.drafts[chat], ...o } }; setDrafts(live.current.drafts) }
    try {
      const r = await call<{ revision: number }>('PUT', `/chats/${chat}/draft`, { text, revision: d.revision }, keepalive)
      put({ saved: text, revision: r.revision })
      setView((v) => (v ? { ...v, inbox: v.inbox.map((k) => (k.id === chat ? { ...k, draft: !!text.trim() } : k)) } : v))
    } catch (e) {
      if (e instanceof Problem && e.code === 'draft_conflict') {
        const other = await call<View>('GET', `/view?chat=${chat}`).then((v) => v.chat?.draft).catch(() => null)
        if (!other) return
        put({ revision: other.revision })
        setToast({ tone: 'warn', text: { en: 'This draft was also edited in another window. Yours is still here.', vi: 'Bản nháp này cũng được sửa ở cửa sổ khác. Bản của bạn vẫn còn.' }, act: { label: { en: 'Use the other one', vi: 'Dùng bản kia' }, run: () => put({ text: other.text, saved: other.text, revision: other.revision }) } })
      }
    }
  }, [])
  useEffect(() => { const f = () => Object.keys(live.current.drafts).forEach((c) => void saveDraft(c, true)); addEventListener('pagehide', f); return () => removeEventListener('pagehide', f) }, [saveDraft])

  const api = useMemo(() => {
    // The server clears only the exact text that was sent. Clear an older saved copy too.
    const settle = (chat: string) => { const d = live.current.chats[chat].draft; live.current.drafts = { ...live.current.drafts, [chat]: { text: '', saved: d.text, revision: d.revision } }; setDrafts(live.current.drafts); void saveDraft(chat) }
    const self = {
      setLang, toggleTr: () => setTr((t) => !t), seen: () => setSeen(true), toast: setToast,
      select: async (id: string) => { setSel(id); live.current.sel = id; setFocusMsg(null); try { const v = await call<View>('POST', `/chats/${id}/seen`); adopt(v) } catch (e) { complain(e) } },
      draft: (chat: string, text: string) => {
        const d = live.current.drafts[chat] ?? { revision: 0, saved: '', text: '' }
        live.current.drafts = { ...live.current.drafts, [chat]: { ...d, text } }; setDrafts(live.current.drafts)
        clearTimeout(timers.current[chat]); timers.current[chat] = setTimeout(() => void saveDraft(chat), 450)
      },
      incoming: async (chat: string, text: string) => { setFocusMsg(null); setTrouble((t) => { const { [chat]: _, ...rest } = t; return rest }); await write(chat, 'customer', { text }) },
      retryRead: (chat: string, message: number) => { setTrouble((t) => { const { [chat]: _, ...rest } = t; return rest }); void read(chat, message) },
      stop: async (chat: string) => { const j = live.current.jobs[chat]; if (!j) return; job(chat, null); const m = live.current.chats[chat]?.pending?.message ?? -1; if (j.kind === 'reading') setTrouble((t) => ({ ...t, [chat]: { code: 'cancelled', at: m } })); await call('DELETE', `/jobs/${j.key}`).catch(() => null) },
      compose: (chat: string, style: Style) => compose(chat, style),
      send: async (chat: string, text: string, elsewhere = false) => { const v = await write(chat, 'send', { text, elsewhere }); if (v && live.current.drafts[chat]?.text.trim() === text.trim()) settle(chat); setFocusMsg(null); return !!v },
      offer: async (chat: string, option: string) => { const v = await write(chat, 'offer', { option }); setPick((k) => { const { [chat]: _, ...rest } = k; return rest }); setFocusMsg(null); return !!v },
      choose: (chat: string, option: string) => setPick((k) => ({ ...k, [chat]: option })),
      decide: (chat: string, decision: 'apply' | 'accept' | 'refuse', acknowledge = false) => write(chat, 'decide', { decision, acknowledge }, true),
      manual: (chat: string, body: Manual) => write(chat, 'manual', body, true),
      correct: (chat: string, l: EditLine) => write(chat, 'correct', { line: l }),
      settle: async (chat: string, message: number, acknowledge: boolean) => { try { return await write(chat, 'settle', { message, acknowledge }, true) } catch (e) { if (e instanceof Problem && e.code === 'cue') return 'cue' as const; complain(e); return null } },
      act: (chat: string, kind: string) => write(chat, 'act', { kind }),
      post: (chat: string, path: string, body: object) => write(chat, path, body),
      ask: async (chat: string, question: string) => { setAskError((a) => { const { [chat]: _, ...rest } = a; return rest }); return !!(await model(chat, 'asking', 'ask', { question }, -1)) },
      trial: (chat: string, body: object) => write(chat, 'trial', body),
      create: async (body: { name: string; voice: Chat['voice']; messages: { author: string; text: string }[] }) => {
        try { const v = await call<View>('POST', '/chats', { ...body, key: uid(), expected: live.current.version }); adopt(v); if (v.chat) { setSel(v.chat.id); live.current.sel = v.chat.id }; return true } catch (e) { if (e instanceof Problem && e.code === 'stale') await load(live.current.sel).catch(() => null); complain(e); return false }
      },
      search: (q: string) => call<{ hits: { id: string; name: boolean; message: number | null; text: string | null }[] }>('GET', `/search?q=${encodeURIComponent(q)}`),
      restart: async () => { setFocusMsg(null); await begin(true); setSeen(true); setToast({ text: { en: 'Demo restarted', vi: 'Đã bắt đầu lại' } }) },
      retry: () => begin(false), complain,
      trace: (ids: string[], l?: string) => setFocusMsg((f) => (f && l && f.line === l ? null : { ids, line: l, n: (f?.n ?? 0) + 1 })),
      clearTrace: () => setFocusMsg(null),
    }
    return self
  }, [adopt, begin, complain, compose, load, model, read, saveDraft, write])

  return { view, conv, sel, lang, tr, seen, toast, fatal, focusMsg, saving: saving > 0, job: conv ? jobs[conv.id] ?? null : null, trouble: conv ? trouble[conv.id] ?? null : null, askError: conv ? askError[conv.id] ?? null : null, draft: conv ? drafts[conv.id]?.text ?? '' : '', drafts, picked: conv ? pick[conv.id] ?? null : null, api, L: (b: Bi) => b[lang] }
}
type Store = ReturnType<typeof useStoreValue>
const Ctx = createContext<Store>(null as never)
export const StoreProvider = ({ children }: { children: ReactNode }) => <Ctx.Provider value={useStoreValue()}>{children}</Ctx.Provider>
export const useStore = () => useContext(Ctx)
/** Inside the workspace a conversation is always loaded. */
export const useDesk = () => { const s = useStore(); return { ...s, view: s.view!, conv: s.conv! } }
