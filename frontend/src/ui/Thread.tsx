import { useEffect, useRef, useState } from 'react'
import { useDesk } from './store'

/** The stitched thread between a message and the order line it shaped. */
export function Thread() {
  const { focusMsg, conv } = useDesk(), [paths, set] = useState<{ d: string; a: [number, number]; b: [number, number] }[]>([]), key = useRef('')
  useEffect(() => {
    key.current = ''
    if (!focusMsg) { set([]); return }
    let raf = 0
    const draw = () => {
      const out: typeof paths = [], msgs = document.querySelector('.msgs')?.getBoundingClientRect(), ord = document.querySelector('.order-s')?.getBoundingClientRect()
      if (msgs && ord) for (const id of focusMsg.ids) {
        const m = document.querySelector(`.msgs [data-msg="${CSS.escape(id)}"]`)?.getBoundingClientRect()
        if (!m || m.bottom < msgs.top + 6 || m.top > msgs.bottom - 6) continue
        document.querySelectorAll('.order-s .line.lit').forEach((l) => {
          const r = (l.querySelector('.line-b') ?? l).getBoundingClientRect(); if (r.bottom < ord.top || r.top > ord.bottom) return
          const x1 = m.right, y1 = Math.min(Math.max(m.top + m.height / 2, msgs.top + 8), msgs.bottom - 8), x2 = r.left + 14, y2 = r.top + Math.min(24, r.height / 2), g = ord.left - 13, up = Math.sign(y2 - y1) || 1, c = Math.min(12, Math.abs(y2 - y1) / 2)
          out.push({ d: `M${x1} ${y1}H${g - c}Q${g} ${y1} ${g} ${y1 + up * c}V${y2 - up * c}Q${g} ${y2} ${g + c} ${y2}H${x2}`, a: [x1, y1], b: [x2, y2] })
        })
      }
      const k = out.map((o) => o.d).join(); if (k !== key.current) { key.current = k; set(out) }
      raf = requestAnimationFrame(draw)
    }
    raf = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(raf)
  }, [focusMsg, conv.id])
  if (!paths.length) return null
  return <svg className="thread" aria-hidden="true" key={focusMsg?.n}><defs><mask id="th">{paths.map((p, i) => <path key={i} className="reveal" d={p.d} pathLength={1} />)}</mask></defs><g mask="url(#th)">{paths.map((p, i) => <path key={i} className="st" d={p.d} />)}</g>{paths.map((p, i) => <g key={i}><circle cx={p.a[0]} cy={p.a[1]} r="3.5" /><circle cx={p.b[0]} cy={p.b[1]} r="3.5" /></g>)}</svg>
}
