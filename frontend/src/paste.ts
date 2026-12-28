/** Turns pasted chat text into messages. Nothing leaves the browser. */
export interface Pasted { who: string | null; text: string; at?: string }
const HEAD = /^\s*(?:\[?\s*(?:\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?,?\s*)?(\d{1,2}:\d{2})(?::\d{2})?\s*(?:[ap]m)?(?:,?\s*\d{1,2}[/.-]\d{1,2}(?:[/.-]\d{2,4})?)?\s*\]?\s*[-–]?\s*)?([\p{L}][\p{L}\p{M}0-9 .()]{0,30}?)\s*:\s+(.+)$/u
export function parseChat(raw: string): { items: Pasted[]; people: string[] } {
  const items: Pasted[] = []
  for (const row of raw.replace(/\r/g, '').split('\n')) {
    if (!row.trim()) continue
    const m = row.match(HEAD)
    if (m) items.push({ who: m[2].trim(), text: m[3].trim(), at: m[1]?.padStart(5, '0') })
    else if (items.length && items[items.length - 1].who) items[items.length - 1].text += '\n' + row.trim()
    else items.push({ who: null, text: row.trim() })
  }
  return { items, people: [...new Set(items.map((i) => i.who).filter(Boolean) as string[])] }
}
/** Which speaker is probably the shop: the one who says "Dạ" or calls themselves the shop. */
export const guessShop = (items: Pasted[], people: string[]) => people.map((p) => ({ p, n: items.filter((i) => i.who === p && (/^dạ\b|^dạ |\bshop\b|\bem (?:gửi|báo|kiểm|xin)/iu.test(i.text) || /^(shop|me|you|tôi|mình|em)$/iu.test(p))).length })).sort((a, b) => b.n - a.n).find((x) => x.n > 0)?.p ?? null
