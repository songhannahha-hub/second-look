/** Shapes returned by the desk service. Nothing here is calculated in the browser. */
export type Lang = 'en' | 'vi'
export type Bi = { en: string; vi: string }

export interface Diff { line: string; label: Bi; from: number | null; to: number | null; note: Bi | null }
export type Next =
  | 'cancelled' | 'cancel' | 'read' | 'po' | 'aftersales' | 'done' | 'confirm' | 'empty' | 'change' | 'not_sold' | 'missing'
  | 'alternative' | 'workshop' | 'area' | 'courier' | 'wait' | 'grant' | 'vouch' | 'offer' | 'fee' | 'recap'

export interface Line {
  id: string; product: string | null; color: string | null; size: string | null; unit: string | null; quantity: number
  label: Bi; unit_label: Bi; sources: number[]; corrected: boolean
}
export interface Trip { day: string; label: Bi; qty: number; late: boolean }
export interface Option {
  key: string; scope: 'schedule' | 'full'; refused: boolean; agreed: boolean; unmet: string[]; on_time: number
  drops: Trip[]; goods: number; shipping: number; discount: number; total: number; text: Bi
}
export interface Requirement { id: string; index?: number; ok: boolean; who: 'shop' | 'customer'; label: Bi; detail: Bi | null; msg: number | null }
export interface Short { sku: string; label: Bi; need: number; have: number; short: number; batch: string | null; incoming: number; ready: Bi | null }
export interface Condition { kind: string; day: string | null; text?: string; lines?: string[]; label: Bi; msg: number | null }
export interface OrderView {
  next: Next; status: 'draft' | 'confirmed' | 'review' | 'cancelled'; can_confirm: boolean
  lines: Line[]; area: string | null; live: Diff[]
  money: { lines: Record<string, { unit: number; sum: number; tier: boolean; from: number } | null>; goods: number | null; discount: number; shipping: number | null; per_trip: number | null; total: number | null }
  short: Short[]; missing: { line: string; what: string[] }[]; unsold: string[]
  trips: Trip[] | null; options: Option[]; requirements: Requirement[]; left: number
  grant: 'none' | 'extra' | 'all'; conditions: Condition[]; released: { label: Bi; msg: number; gone: boolean }[]; fallback: boolean
  permission: { state: 'granted' | 'restricted' | 'withdrawn'; label: Bi; msg: number | null } | null
  pending_change: Diff[]; agreed_total: number | null; support: { kind: string; quantity: number | null }[]; can_undo: boolean; slots: string[]
}
export interface Message {
  id: string; type: 'message'; index: number; from: 'customer' | 'merchant' | 'signed_po'; at: string; text: string; tr: string | null
  spans: [number, number][]; via: string | null; pending: boolean; unresolved: boolean; changes: Diff[]; can_undo: boolean; can_reread: boolean
  offer: { scope: 'schedule' | 'full'; current: boolean } | null; decision: 'accept' | 'refuse' | null
}
export interface Note { id: string; type: 'note'; kind: string; text?: Bi; changes: Diff[]; total?: number | null; accept?: boolean; message?: number; cues?: string[]; words?: string[]; changed?: boolean }
export type Event = Message | Note
export interface Fact { label: Bi; value: Bi; source: Bi }
export type Style = 'default' | 'short' | 'friendly' | 'formal'
export interface Reply {
  kind: 'offer' | 'reply' | 'none'; waiting: boolean; first: Bi[]; needed?: boolean
  option?: string; scope?: 'schedule' | 'full'; text?: Bi; source?: 'engine' | 'ai' | 'template'; reason?: string | null
  style?: Style; facts?: Fact[]; unchecked?: Bi[]; asks?: string[]
}
export interface Held { kind: 'unclear' | 'derived' | 'accept' | 'refuse' | 'cancel' | 'withdraws' | 'masked' | 'terms'; says: Bi[]; changes: { label: Bi; from: number | null; to: number | null }[]; reason?: string; narrowed: boolean }
export interface Pending { message: number; count: number; answers_offer: boolean; rejected: boolean; terms: Bi | null; cues: Bi[]; extra: { words: string[]; conditional: boolean } | null; held: Held | null }
export interface TrialCard { diffs: Diff[]; goods_before: number | null; goods_after: number | null; delivery: Bi; ask: Bi | null }
export interface Answer { text: Bi; basis: { label: Bi; value: Bi | null; msg: number | null }[]; unknown: Bi | null; trial: TrialCard | null; source: 'engine' | 'ai' }
export interface Turn { key: string; q: Bi; a: Answer; old: boolean }
export interface Sample { label: Bi; text: string }
export interface Chat {
  id: string; name: string; note: Bi | null; origin: 'sample' | 'new' | 'pasted'
  past: { code: string; en: string; vi: string }[] | null; script: Sample[] | null; extras: Sample[] | null
  voice: { customer: string; shop: string; language: Lang }
  draft: { text: string; revision: number; older: boolean }
  events: Event[]; order: OrderView; reply: Reply; pending: Pending | null; private: Turn[]; starters: { id: string; label: Bi }[]; likely_answered: number[]
}
export interface Row {
  id: string; name: string; pinned: boolean; unread: number; draft: boolean; preview: string; from: string | null; at: string | null
  group: 'reply' | 'check' | 'waiting' | 'done'; status: Bi; score: number
}
export interface Product { id: string; name: Bi; unit: string; colors: string[]; sizes: string[]; price: { retail: number; wholesale: number; threshold: number } }
export interface View {
  version: number
  ai: { mode: 'live' | 'offline' | 'model_unavailable' | 'mock' | 'recorded_example' | 'replay'; model: string | null; budget?: { left: number; limit: number } }
  shop: { name: string; today: string; products: Product[]; areas: string[] }
  inbox: Row[]; chat: Chat | null
}
export interface EditLine { id: string | null; product: string | null; color: string | null; size: string | null; quantity: number }
export interface Manual {
  lines?: EditLine[] | null; questions?: string[]; conditions?: { kind: string; day?: string | null; text?: string; lines?: string[] }[]; released?: string[]
  area?: string | null; split?: boolean; cancel?: boolean; withdraws?: boolean; acknowledge?: boolean
}
