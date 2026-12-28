import type { Bi, Lang } from './types'

export const num = (n: number, l: Lang) => n.toLocaleString(l === 'vi' ? 'de-DE' : 'en-US')
export const money = (n: number, l: Lang) => num(n, l) + 'đ'
export const cap = (t: string) => t.charAt(0).toUpperCase() + t.slice(1)
/** For search highlighting only. The server decides what matches. */
export const plain = (t: string) => t.normalize('NFC').toLowerCase().replace(/đ/g, 'd').normalize('NFD').replace(/\p{M}/gu, '')

export const COLORS: Record<string, Bi & { hex: string }> = {
  black: { en: 'black', vi: 'đen', hex: '#23262a' }, white: { en: 'white', vi: 'trắng', hex: '#ffffff' },
  beige: { en: 'beige', vi: 'be', hex: '#d9c4a0' }, navy: { en: 'navy', vi: 'xanh navy', hex: '#26365c' },
  red: { en: 'red', vi: 'đỏ', hex: '#b3322c' }, grey: { en: 'grey', vi: 'xám', hex: '#8d9399' },
  pink: { en: 'pink', vi: 'hồng', hex: '#e2a3b0' }, yellow: { en: 'yellow', vi: 'vàng', hex: '#e2bd45' },
  brown: { en: 'brown', vi: 'nâu', hex: '#7a5538' }, green: { en: 'green', vi: 'xanh lá', hex: '#4c7a53' }, blue: { en: 'blue', vi: 'xanh dương', hex: '#3f6fa8' },
}
export const colorName = (c: string, l: Lang) => COLORS[c]?.[l] ?? c
const D = { en: ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'], vi: ['Chủ nhật', 'thứ Hai', 'thứ Ba', 'thứ Tư', 'thứ Năm', 'thứ Sáu', 'thứ Bảy'] }
const M = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const parts = (iso: string) => { const [y, m, d] = iso.slice(0, 10).split('-').map(Number); return { m, d, w: new Date(Date.UTC(y, m - 1, d)).getUTCDay() } }
export const dayLabel = (iso: string, l: Lang) => { const p = parts(iso); return l === 'en' ? `${D.en[p.w]} ${p.d} ${M[p.m - 1]}` : `${D.vi[p.w]} ${p.d}/${p.m}` }
export const weekday = (iso: string, l: Lang) => D[l][parts(iso).w]
export const addDays = (iso: string, n: number) => new Date(Date.parse(iso.slice(0, 10) + 'T00:00:00Z') + n * 864e5).toISOString().slice(0, 10)
export const clock = (at: string) => at.slice(11, 16)
export const topics: [string, Bi][] = [
  ['shipping_fee', { en: 'Shipping fee', vi: 'Phí ship' }], ['total', { en: 'Total', vi: 'Tổng tiền' }], ['price', { en: 'Price', vi: 'Giá' }], ['delivery_date', { en: 'Delivery date', vi: 'Ngày giao' }],
  ['stock', { en: 'Stock', vi: 'Còn hàng không' }], ['discount', { en: 'Discount', vi: 'Giảm giá' }], ['size_advice', { en: 'Which size', vi: 'Tư vấn size' }], ['exchange_policy', { en: 'Exchanges', vi: 'Đổi hàng' }],
  ['invoice', { en: 'Invoice', vi: 'Hóa đơn' }], ['order_status', { en: 'Earlier order', vi: 'Đơn trước' }], ['other', { en: 'Something else', vi: 'Câu khác' }],
]
