import { useEffect, useRef, useState } from 'react'
import { useApp } from './context/AppContext'
import { exportElementToPdf } from './exportPdf'

// Clean line icons (replace emojis everywhere)
const ICON_PATHS = {
  sun: 'M12 8a4 4 0 100 8 4 4 0 000-8z M12 2v2 M12 20v2 M4.93 4.93l1.41 1.41 M17.66 17.66l1.41 1.41 M2 12h2 M20 12h2 M6.34 17.66l-1.41 1.41 M19.07 4.93l-1.41 1.41',
  sparkles: 'M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9z M19 16l.7 1.8 1.8.7-1.8.7L19 21l-.7-1.8-1.8-.7 1.8-.7z',
  clipboard: 'M9 2h6a1 1 0 011 1v2a1 1 0 01-1 1H9a1 1 0 01-1-1V3a1 1 0 011-1z M16 4h2a2 2 0 012 2v14a2 2 0 01-2 2H6a2 2 0 01-2-2V6a2 2 0 012-2h2 M9 14l2 2 4-4',
  cap: 'M22 10L12 5 2 10l10 5 10-5z M6 12v5c3 2 9 2 12 0v-5',
  flask: 'M10 2v7.5L4.5 19a2 2 0 001.7 3h11.6a2 2 0 001.7-3L14 9.5V2 M8.5 2h7 M7 16h10',
  upload: 'M12 16V4 M7 9l5-5 5 5 M4 20h16',
  download: 'M12 4v12 M7 11l5 5 5-5 M4 20h16',
  compass: 'M12 2a10 10 0 100 20 10 10 0 000-20z M16.2 7.8l-2.1 6.3-6.3 2.1 2.1-6.3z',
  flag: 'M4 22V4 M4 4h13l-2 4 2 4H4',
  briefcase: 'M4 7h16a2 2 0 012 2v10a2 2 0 01-2 2H4a2 2 0 01-2-2V9a2 2 0 012-2z M16 7V5a2 2 0 00-2-2h-4a2 2 0 00-2 2v2',
  pin: 'M12 17v5 M9 3h6l-1 7 3 3v2H7v-2l3-3z',
  book: 'M4 19.5A2.5 2.5 0 016.5 17H20 M6.5 2H20v20H6.5A2.5 2.5 0 014 19.5v-15A2.5 2.5 0 016.5 2z',
  check: 'M12 2a10 10 0 100 20 10 10 0 000-20z M8 12l3 3 5-6',
  hourglass: 'M6 2h12 M6 22h12 M7 2v4l5 6-5 6v4 M17 2v4l-5 6 5 6v4',
  clock: 'M12 2a10 10 0 100 20 10 10 0 000-20z M12 6v6l4 2',
  mic: 'M12 2a3 3 0 00-3 3v6a3 3 0 006 0V5a3 3 0 00-3-3z M5 11a7 7 0 0014 0 M12 18v4',
  x: 'M18 6L6 18 M6 6l12 12',
  alarm: 'M12 5a8 8 0 100 16 8 8 0 000-16z M12 9v4l2 2 M5 3L2 6 M22 6l-3-3',
  trash: 'M3 6h18 M8 6V4h8v2 M19 6l-1 14H6L5 6 M10 11v6 M14 11v6',
  star: 'M12 2l3.1 6.3 6.9 1-5 4.8 1.2 6.9-6.2-3.2-6.2 3.2L7 14.1 2 9.3l6.9-1z',
  lock: 'M6 11h12a2 2 0 012 2v7a2 2 0 01-2 2H6a2 2 0 01-2-2v-7a2 2 0 012-2z M8 11V7a4 4 0 018 0v4',
}
export function Icon({ name, size = 16, fill = false, className = '', style }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill={fill ? 'currentColor' : 'none'}
      stroke="currentColor"
      strokeWidth="2"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      className={className}
      style={{ display: 'inline-block', verticalAlign: '-0.15em', flexShrink: 0, ...style }}
    >
      <path d={ICON_PATHS[name] || ICON_PATHS.sparkles} />
    </svg>
  )
}

export function Empty({ t, d, children }) {
  return (
    <div className="card">
      <h3>{t}</h3>
      <p className="mut mt-1">{d}</p>
      {children && <div className="mt-3">{children}</div>}
    </div>
  )
}

export function Stat({ t, v, d, chip, chipTone = 'ok' }) {
  return (
    <div className="card lift">
      <div className="flex justify-between items-center gap-2">
        <h3 className="mb-0">{t}</h3>
        {chip && <span className={`chip ${chipTone}`}>{chip}</span>}
      </div>
      <div className="big my-2">{v}</div>
      {d && <p className="mut text-sm">{d}</p>}
    </div>
  )
}

export function Bar({ pct = 0, color = 'var(--ac)' }) {
  const clamped = Math.max(0, Math.min(100, Number(pct) || 0))
  return (
    <div className="bar">
      <i style={{ width: `${clamped}%`, '--c': color }} />
    </div>
  )
}

export function CleanText({ text, className = 'whitespace-pre-wrap text-sm leading-relaxed' }) {
  const lines = String(text || '').split('\n')
  return (
    <div className={className}>
      {lines.map((line, i) => {
        const cleanLine = line
          .replace(/^\s{0,3}#{1,6}\s+/, '')
          .replace(/^\s*[-*]\s+/, '• ')
          .replace(/`/g, '')
        const parts = cleanLine.split(/(\*\*.*?\*\*)/g)
        const isSectionHeader = /^\s*\d+\.\s+[A-Z]/.test(cleanLine)
        return (
          <div key={i} className={isSectionHeader ? 'font-bold mt-2 first:mt-0' : ''}>
            {parts.map((part, j) => {
              if (part.startsWith('**') && part.endsWith('**') && part.length > 4) {
                return <strong key={j}>{part.slice(2, -2)}</strong>
              }
              return <span key={j}>{part.replace(/(^|\s)\*([^*\n]+)\*(\s|$|[.,;:!?])/g, '$1$2$3')}</span>
            })}
            {cleanLine === '' && '\u00A0'}
          </div>
        )
      })}
    </div>
  )
}

export function PdfButton({ targetRef, title, subtitle, label = 'Download PDF' }) {
  const [busy, setBusy] = useState(false)
  const { toast } = useApp()
  return (
    <button
      type="button"
      className="btn s g no-pdf"
      disabled={busy}
      onClick={async () => {
        setBusy(true)
        try {
          await exportElementToPdf(targetRef.current, { title, subtitle, filename: title })
        } catch (ex) {
          toast?.(`Could not create the PDF: ${ex.message || ex}`)
        } finally {
          setBusy(false)
        }
      }}
    >
      {busy ? 'Preparing PDF...' : <><Icon name="download" /> {label}</>}
    </button>
  )
}

export function AIBox({ text, source, label = 'AI-generated, please verify', targetType = 'ai_answer', targetId = null, pdfTitle = 'AI answer' }) {
  const { reportIssue } = useApp()
  const ref = useRef(null)
  return (
    <div className="ai" ref={ref}>
      <CleanText text={text} />
      <div className="flex flex-wrap items-center justify-between gap-2 mt-2 text-xs mut">
        <span>
          {label}
          {source ? ` · ${source}` : ''}
        </span>
        <PdfButton targetRef={ref} title={pdfTitle} subtitle={source} />
        <button
          type="button"
          className="underline font-semibold no-pdf"
          onClick={() => reportIssue(targetType, targetId, `Flagged AI output: ${String(text).slice(0, 80)}`)}
        >
          This is wrong (Report)
        </button>
      </div>
    </div>
  )
}

export function Modal({ open, onClose, title, children }) {
  if (!open) return null
  return (
    <div className="modal" onClick={(e) => e.target === e.currentTarget && onClose()}>
      <div className="card">
        <div className="flex justify-between items-center gap-3 mb-3">
          <h3 className="mb-0 text-xl">{title}</h3>
          <button type="button" className="btn g s" onClick={onClose}>
            Close
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function Table({ cols, rows, act }) {
  return (
    <div className="card tbl-card">
      <div className="tbl-scroll">
        <table>
          <thead>
            <tr>
              {cols.map((c) => (
                <th key={c[0]}>{c[0]}</th>
              ))}
              {act && <th className="acts-cell" />}
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id} className={r.status === 'Hidden' ? 'hid' : ''}>
                {cols.map((c) => (
                  <td key={c[0]}>{c[1](r)}</td>
                ))}
                {act && (
                  <td className="acts-cell">
                    <div className="acts">{act(r)}</div>
                  </td>
                )}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/* ───────── AI status + rich explanation components ───────── */
export function AIStatus({ aiUsed, reason, what = 'This' }) {
  if (aiUsed !== false) return null
  return (
    <div className="p-3 rounded-lg border-2 border-amber-500 bg-amber-50 text-amber-900 text-sm" role="alert">
      <b>{what} is a basic version, not real AI output.</b>
      {reason ? <div className="text-xs mt-1 break-words">Why: {reason}</div> : null}
    </div>
  )
}

let _mermaidPromise = null
function loadMermaid() {
  if (!_mermaidPromise) {
    _mermaidPromise = import('mermaid').then((m) => {
      const mermaid = m.default || m
      mermaid.initialize({
        startOnLoad: false,
        securityLevel: 'strict',
        theme: 'base',
        themeVariables: {
          fontFamily: 'inherit',
          primaryColor: '#dbe4ff',
          primaryBorderColor: '#2f4bff',
          primaryTextColor: '#0e1a4f',
          lineColor: '#5b6bd6',
          secondaryColor: '#d3f9e8',
          tertiaryColor: '#fff3bf',
        },
        htmlLabels: false,
        flowchart: { curve: 'basis', htmlLabels: false, padding: 14 },
      })
      return mermaid
    })
  }
  return _mermaidPromise
}

// Bright pastel fills with a strong border; dark text keeps every box readable in light and dark themes.
export const NODE_PALETTE = [
  { fill: '#dbe4ff', stroke: '#2f4bff' },
  { fill: '#d3f9e8', stroke: '#00a86b' },
  { fill: '#fff3bf', stroke: '#e0a800' },
  { fill: '#ffe0e9', stroke: '#f0436a' },
  { fill: '#e8dcff', stroke: '#7a4dff' },
  { fill: '#d0f4f7', stroke: '#0aa3b5' },
  { fill: '#ffe5cc', stroke: '#f26a1b' },
  { fill: '#e6f7c9', stroke: '#6aa30a' },
]

const FLOW_START = /^\s*(flowchart|graph)\b/i
const SKIP_LINE = /^\s*(%%|classDef\b|class\b|style\b|linkStyle\b|click\b|subgraph\b|end\b|direction\b|flowchart\b|graph\b)/i

// Give every node of a flowchart its own colour by appending classDef/class lines (no-op for other diagram types).
export function colorizeMermaid(code) {
  const src = String(code || '').trim()
  if (!src || !FLOW_START.test(src.split('\n')[0]) || /\bclassDef\b/.test(src)) return src
  const ids = []
  for (const raw of src.split('\n').slice(1)) {
    if (SKIP_LINE.test(raw)) continue
    let line = raw
    for (let i = 0; i < 3; i += 1) line = line.replace(/\[[^\]]*\]|\([^()]*\)|\{[^{}]*\}/g, ' ')
    line = line
      .replace(/--+\s*[^->=.\n]+?\s*--+>?/g, ' -> ')
      .replace(/\|[^|]*\|/g, ' ')
      .replace(/[-=.~]+[>ox]?|&|;/g, ' ')
    for (const tok of line.split(/\s+/)) {
      if (/^[A-Za-z_][\w]*$/.test(tok) && !ids.includes(tok)) ids.push(tok)
    }
  }
  if (!ids.length) return src
  const defs = NODE_PALETTE.map(
    (c, i) => `classDef lk${i} fill:${c.fill},stroke:${c.stroke},stroke-width:2px,color:#0e1a4f`,
  )
  const groups = NODE_PALETTE.map((_, i) => ids.filter((_, j) => j % NODE_PALETTE.length === i)).map(
    (g, i) => (g.length ? `class ${g.join(',')} lk${i}` : ''),
  )
  return [src, ...defs, ...groups.filter(Boolean), 'linkStyle default stroke:#5b6bd6,stroke-width:2px'].join('\n')
}

export function MermaidDiagram({ code, title }) {
  const [svg, setSvg] = useState('')
  const [failed, setFailed] = useState(false)
  useEffect(() => {
    let alive = true
    setSvg('')
    setFailed(false)
    if (!code) return undefined
    loadMermaid()
      .then((mermaid) => {
        const id = () => `mmd-${Math.random().toString(36).slice(2)}`
        return mermaid.render(id(), colorizeMermaid(code)).catch(() => mermaid.render(id(), code))
      })
      .then((out) => alive && setSvg(out.svg))
      .catch(() => alive && setFailed(true))
    return () => {
      alive = false
    }
  }, [code])
  if (!code) return null
  return (
    <div className="grid gap-1 pdf-avoid">
      {title ? <div className="text-xs font-bold uppercase tracking-wide mut">{title}</div> : null}
      {svg ? (
        <div className="overflow-x-auto p-2 rounded-lg border border-[#2f4bff]" style={{ background: '#f5f8ff' }} dangerouslySetInnerHTML={{ __html: svg }} />
      ) : failed ? (
        <pre className="text-xs p-2 rounded-lg bg-[var(--bg)] border border-[var(--ln)] overflow-x-auto">{code}</pre>
      ) : (
        <div className="text-xs mut">Drawing diagram...</div>
      )}
    </div>
  )
}

const BLOCK_TONES = {
  blue: { bg: '#e3ebff', bd: '#2f4bff' },
  green: { bg: '#dcf8ec', bd: '#00a86b' },
  yellow: { bg: '#fff4c2', bd: '#e0a800' },
  pink: { bg: '#ffe3ec', bd: '#f0436a' },
  purple: { bg: '#ece3ff', bd: '#7a4dff' },
  teal: { bg: '#d6f5f8', bd: '#0aa3b5' },
  orange: { bg: '#ffe8d2', bd: '#f26a1b' },
}

// Every answer box gets its own pastel colour + a bold left stripe; text stays dark so it reads in dark theme too.
const LINE_TINTS = [
  { bg: '#eef2ff', bd: '#2f4bff' },
  { bg: '#e6fbf1', bd: '#00a86b' },
  { bg: '#fff8d6', bd: '#e0a800' },
  { bg: '#ffeaf0', bd: '#f0436a' },
  { bg: '#f1eaff', bd: '#7a4dff' },
]

function Block({ title, children, tone = 'blue' }) {
  const t = BLOCK_TONES[tone] || BLOCK_TONES.blue
  return (
    <div
      className="grid gap-1 p-3 rounded-xl border pdf-avoid"
      style={{ background: t.bg, borderColor: t.bd, borderLeftWidth: 6, color: '#0e1a4f' }}
    >
      <div className="text-xs font-bold uppercase tracking-wide" style={{ color: t.bd }}>
        {title}
      </div>
      {children}
    </div>
  )
}

export function ExplainCard({ data, source, label = 'AI-generated, please verify', targetType = 'ai_answer', pdfTitle }) {
  const { reportIssue } = useApp()
  const ref = useRef(null)
  const s = data?.sections
  if (!s) return null
  const mn = s.mnemonic || {}
  const title = pdfTitle || data.topic || 'AI explanation'
  return (
    <div className="grid gap-3" ref={ref}>
      <AIStatus aiUsed={data.ai_used} reason={data.fallback_reason} what="This explanation" />
      {s.direct_answer ? (
        <Block title="Short answer" tone="blue">
          <div className="text-sm font-semibold leading-relaxed">{s.direct_answer}</div>
          {s.from_notes === false ? <small style={{ color: '#4d5a8f' }}>Your notes did not cover this, so it is answered from general knowledge.</small> : null}
        </Block>
      ) : null}
      {s.hook ? (
        <div className="text-sm font-semibold p-2 rounded-lg" style={{ background: '#fde7ff', border: '1px solid #c04dd6', color: '#0e1a4f' }}>
          {s.hook}
        </div>
      ) : null}
      {s.simple_explanation ? (
        <Block title="In simple words" tone="green">
          <CleanText text={s.simple_explanation} />
        </Block>
      ) : null}
      {s.analogy ? (
        <Block title="Think of it like this" tone="yellow">
          <CleanText text={s.analogy} />
        </Block>
      ) : null}
      {s.diagram?.mermaid ? <MermaidDiagram code={s.diagram.mermaid} title={s.diagram.title || 'Diagram'} /> : null}
      {s.diagram?.steps?.length ? (
        <Block title="Diagram explained step by step" tone="purple">
          <ol className="grid gap-2">
            {s.diagram.steps.map((st, i) => {
              const c = NODE_PALETTE[i % NODE_PALETTE.length]
              return (
                <li key={i} className="flex gap-2 items-start p-2 rounded-lg" style={{ background: c.fill, border: `2px solid ${c.stroke}` }}>
                  <span className="shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold" style={{ background: c.stroke, color: '#fff' }}>
                    {i + 1}
                  </span>
                  <div className="text-sm">
                    {st.node ? <b>{st.node}: </b> : null}
                    {st.meaning}
                  </div>
                </li>
              )
            })}
          </ol>
        </Block>
      ) : null}
      {s.automaton?.formal || s.automaton?.rows?.length ? (
        <Block title={`${s.automaton.kind || 'Automaton'}: formal definition and transition table`} tone="teal">
          {s.automaton.formal ? (
            <div className="text-sm font-semibold break-words" style={{ fontFamily: 'ui-monospace, Menlo, Consolas, monospace' }}>
              {s.automaton.formal}
            </div>
          ) : null}
          {s.automaton.rows?.length ? (
            <div className="overflow-x-auto">
              <table className="text-sm border-collapse" style={{ background: '#fff', color: '#0e1a4f' }}>
                <thead>
                  <tr>
                    {s.automaton.header.map((h, i) => (
                      <th key={i} className="px-3 py-1 border text-center" style={{ background: '#d6f5f8', borderColor: '#0aa3b5' }}>
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {s.automaton.rows.map((r, i) => (
                    <tr key={i}>
                      {r.map((c, j) => (
                        <td key={j} className={`px-3 py-1 border text-center ${j === 0 ? 'font-bold' : ''}`} style={{ borderColor: '#0aa3b5' }}>
                          {c}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : null}
          <small style={{ color: '#4d5a8f' }}>-&gt; marks the start state, * marks a final (accepting) state.</small>
          {s.automaton.language ? <div className="text-sm">Language accepted: <b>{s.automaton.language}</b></div> : null}
        </Block>
      ) : null}
      {s.math?.steps?.length ? (
        <Block title="Maths: solved step by step" tone="orange">
          {s.math.problem ? (
            <div className="text-sm font-bold" style={{ fontFamily: 'ui-monospace, Menlo, Consolas, monospace' }}>
              Problem: {s.math.problem}
            </div>
          ) : null}
          <ol className="grid gap-2">
            {s.math.steps.map((st, i) => {
              const c = NODE_PALETTE[i % NODE_PALETTE.length]
              return (
                <li key={i} className="flex gap-2 items-start p-2 rounded-lg" style={{ background: c.fill, border: `2px solid ${c.stroke}` }}>
                  <span className="shrink-0 w-6 h-6 rounded-full flex items-center justify-center text-xs font-bold" style={{ background: c.stroke, color: '#fff' }}>
                    {i + 1}
                  </span>
                  <div className="grid gap-1 text-sm min-w-0">
                    {st.step ? <div>{st.step}</div> : null}
                    {st.equation ? (
                      <div className="font-bold break-words overflow-x-auto" style={{ fontFamily: 'ui-monospace, Menlo, Consolas, monospace' }}>
                        {st.equation}
                      </div>
                    ) : null}
                  </div>
                </li>
              )
            })}
          </ol>
          {s.math.final_answer ? (
            <div className="p-2 rounded-lg font-bold text-base" style={{ background: '#d3f9e8', border: '2px solid #00a86b' }}>
              Answer: <span style={{ fontFamily: 'ui-monospace, Menlo, Consolas, monospace' }}>{s.math.final_answer}</span>
            </div>
          ) : null}
          {s.math.verification ? <div className="text-sm">Check: {s.math.verification}</div> : null}
        </Block>
      ) : null}
      {s.key_points?.length ? (
        <Block title="Key points" tone="teal">
          <ul className="grid gap-1 text-sm">
            {s.key_points.map((p, i) => (
              <li key={i}>• {p}</li>
            ))}
          </ul>
        </Block>
      ) : null}
      {mn.phrase ? (
        <Block title="Memory trick" tone="purple">
          <div className="text-base font-bold">{mn.phrase}</div>
          {mn.decodes ? <div className="text-sm whitespace-pre-wrap">{mn.decodes}</div> : null}
        </Block>
      ) : null}
      {s.code?.program ? (
        <Block title={`Program${s.code.language ? ` (${s.code.language})` : ''}`} tone="blue">
          <pre
            className="text-xs p-3 rounded-lg overflow-x-auto"
            style={{ background: '#0e1a4f', color: '#e8f0ff', fontFamily: 'ui-monospace, Menlo, Consolas, monospace', lineHeight: 1.5 }}
          >
            {s.code.program}
          </pre>
          {s.code.line_by_line?.length ? (
            <div className="grid gap-1 mt-2">
              <div className="text-xs font-bold uppercase tracking-wide" style={{ color: '#7a4dff' }}>
                Line by line
              </div>
              {s.code.line_by_line.map((x, i) => (
                <div key={i} className="grid gap-1 p-2 rounded-lg" style={{ background: LINE_TINTS[i % LINE_TINTS.length].bg, borderLeft: `4px solid ${LINE_TINTS[i % LINE_TINTS.length].bd}` }}>
                  {x.line ? (
                    <code className="text-xs font-bold whitespace-pre-wrap break-words" style={{ fontFamily: 'ui-monospace, Menlo, Consolas, monospace' }}>
                      {x.line.trim()}
                    </code>
                  ) : null}
                  <div className="text-sm">{x.meaning}</div>
                </div>
              ))}
            </div>
          ) : null}
          {s.code.sample_output ? (
            <div className="grid gap-1 mt-2">
              <div className="text-xs font-bold uppercase tracking-wide" style={{ color: '#00a86b' }}>
                Sample output
              </div>
              <pre className="text-xs p-2 rounded-lg overflow-x-auto" style={{ background: '#d3f9e8', border: '1px solid #00a86b' }}>
                {s.code.sample_output}
              </pre>
            </div>
          ) : null}
        </Block>
      ) : null}
      {s.worked_example?.length ? (
        <Block title="Worked example" tone="orange">
          <ol className="grid gap-1 text-sm list-decimal pl-5">
            {s.worked_example.map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ol>
        </Block>
      ) : null}
      {s.common_mistakes?.length ? (
        <Block title="Common mistakes" tone="pink">
          <ul className="grid gap-1 text-sm">
            {s.common_mistakes.map((p, i) => (
              <li key={i}>• {p}</li>
            ))}
          </ul>
        </Block>
      ) : null}
      {s.exam_tip ? (
        <Block title="Exam tip" tone="yellow">
          <div className="text-sm">{s.exam_tip}</div>
        </Block>
      ) : null}
      {s.check_yourself?.length ? (
        <Block title="Test yourself (tap to reveal)" tone="green">
          <div className="grid gap-2">
            {s.check_yourself.map((c, i) => (
              <details key={i} className="text-sm">
                <summary className="cursor-pointer font-semibold">{c.q}</summary>
                <div className="mt-1 pl-3 border-l-2 border-[#00a86b]">{c.a}</div>
              </details>
            ))}
          </div>
        </Block>
      ) : null}
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs mut">
        <span>
          {label}
          {source ? ` · ${source}` : ''}
        </span>
        <PdfButton targetRef={ref} title={title} subtitle={source} />
        <button
          type="button"
          className="underline font-semibold no-pdf"
          onClick={() => reportIssue(targetType, null, `Flagged AI output: ${String(data.explanation || '').slice(0, 80)}`)}
        >
          This is wrong (Report)
        </button>
      </div>
    </div>
  )
}


const GAP_STATUS = {
  new: 'To learn',
  pending_quiz: 'Quiz pending',
  needs_practice: 'Beginner, practise more',
}

/**
 * Skills a student is missing for a role, drive, opening or career goal.
 * Each gap skill has "I know this" (opens the verification quiz) because a skill only leaves the gap
 * after its quiz is passed. `missing` items: {id, name, status, any_of, alternatives:[{id,name,status}]}.
 */
export function GapSkills({ missing = [], unmapped = [], onVerify, onCourses }) {
  if (!missing.length && !unmapped.length) return null
  return (
    <div className="grid gap-2">
      {missing.length > 0 && (
        <div className="grid gap-1.5">
          <div className="text-xs font-bold uppercase tracking-wide mut">Skills to learn ({missing.length})</div>
          {missing.map((m) => {
            const alts = m.any_of && m.alternatives?.length > 1 ? m.alternatives : [{ id: m.id, name: m.name, status: m.status }]
            return (
              <div key={`${m.id}-${m.name}`} className="flex items-center gap-2 flex-wrap text-xs p-2 rounded-lg border border-[var(--ln)] bg-[var(--pa)]">
                <b className="text-sm">{m.name}</b>
                <span className="clean-chip bad">{GAP_STATUS[m.status] || GAP_STATUS.new}</span>
                {onVerify &&
                  alts.map((a) => (
                    <button key={a.id} type="button" className="btn s g" onClick={() => onVerify(a.id)}>
                      {alts.length > 1 ? `I know ${a.name}` : 'I know this'}
                    </button>
                  ))}
              </div>
            )
          })}
          {onCourses && (
            <div>
              <button type="button" className="btn s" onClick={() => onCourses(missing.map((m) => m.id))}>
                Courses &amp; projects for these gaps
              </button>
            </div>
          )}
        </div>
      )}
      {unmapped.length > 0 && (
        <div className="text-xs mut">
          Not tracked in the skill list: {unmapped.join(', ')}
        </div>
      )}
    </div>
  )
}