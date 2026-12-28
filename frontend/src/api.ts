/** Transport only. A failed request keeps its key, so a retry can never apply twice. */
export class Problem extends Error {
  code: string; status: number; body: any
  constructor(status: number, body: any) {
    super(body?.detail ?? body?.code ?? 'Request failed')
    this.status = status; this.code = body?.code ?? (status === 0 ? 'network' : status === 401 ? 'session' : 'failed'); this.body = body
  }
}
const ROOT = '/desk/api'
let serial = 0
export const uid = () => `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 10)}-${(serial++).toString(36)}`

export async function call<T>(method: string, path: string, body?: unknown, keepalive = false): Promise<T> {
  const init: RequestInit = { method, keepalive, headers: body === undefined ? {} : { 'Content-Type': 'application/json' }, body: body === undefined ? undefined : JSON.stringify(body) }
  let r: Response
  try { r = await fetch(ROOT + path, init) } catch {
    await new Promise((f) => setTimeout(f, 700))
    try { r = await fetch(ROOT + path, init) } catch { throw new Problem(0, { code: 'network' }) }
  }
  const data = await r.json().catch(() => null)
  if (!r.ok) throw new Problem(r.status, data)
  return data as T
}
