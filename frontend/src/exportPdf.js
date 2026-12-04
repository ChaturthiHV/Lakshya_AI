// Real PDF download (no print dialog): the visible answer is cloned into a clean light-theme sheet and saved as an A4 PDF.
const LIGHT_VARS = {
  '--bg': '#f4f7ff',
  '--pa': '#ffffff',
  '--ink': '#0e1a4f',
  '--mut': '#4d5a8f',
  '--ln': '#cdd8ee',
  '--bd': '#0e1a4f',
  '--ac': '#2f4bff',
  '--ok': '#00a86b',
  '--bad': '#f0436a',
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

// Mermaid renders asynchronously: wait until every "Drawing diagram..." placeholder is gone.
export async function waitForDiagrams(root, maxMs = 8000) {
  const t0 = Date.now()
  await sleep(60)
  while (root && root.textContent.includes('Drawing diagram') && Date.now() - t0 < maxMs) {
    await sleep(120)
  }
}

export function safeFileName(name, fallback = 'Lakshya-AI') {
  const clean = String(name || '')
    .replace(/[^\p{L}\p{N} ._-]+/gu, ' ')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 80)
  return clean || fallback
}

export async function exportElementToPdf(source, { filename, title, subtitle } = {}) {
  if (!source) return
  const html2pdf = (await import('html2pdf.js')).default
  const host = document.createElement('div')
  host.style.cssText = 'position:fixed;left:-12000px;top:0;width:724px;'
  const sheet = source.cloneNode(true)
  sheet.querySelectorAll('.no-pdf').forEach((n) => n.remove())
  sheet.querySelectorAll('details').forEach((d) => d.setAttribute('open', ''))
  sheet.querySelectorAll('button').forEach((b) => b.removeAttribute('onclick'))
  Object.entries(LIGHT_VARS).forEach(([k, v]) => sheet.style.setProperty(k, v))
  sheet.style.background = '#ffffff'
  sheet.style.color = '#0e1a4f'
  sheet.style.padding = '6px'
  sheet.style.width = '724px'
  sheet.style.fontFamily = 'system-ui, -apple-system, "Segoe UI", Roboto, sans-serif'

  const head = document.createElement('div')
  head.style.cssText = 'border-bottom:3px solid #2f4bff;padding-bottom:8px;margin-bottom:12px;color:#0e1a4f;'
  const h = document.createElement('div')
  h.style.cssText = 'font-size:20px;font-weight:800;line-height:1.25;'
  h.textContent = title || 'Lakshya AI'
  const sub = document.createElement('div')
  sub.style.cssText = 'font-size:11px;color:#4d5a8f;margin-top:3px;'
  sub.textContent = [subtitle, new Date().toLocaleString()].filter(Boolean).join(' · ')
  head.append(h, sub)
  sheet.prepend(head)

  host.appendChild(sheet)
  document.body.appendChild(host)
  try {
    await waitForDiagrams(sheet)
    await html2pdf()
      .set({
        margin: [10, 8, 14, 8],
        filename: `${safeFileName(filename || title)}.pdf`,
        image: { type: 'jpeg', quality: 0.96 },
        html2canvas: { scale: 2, useCORS: true, backgroundColor: '#ffffff', logging: false },
        jsPDF: { unit: 'mm', format: 'a4', orientation: 'portrait' },
        pagebreak: { mode: ['css', 'legacy'], avoid: ['.pdf-avoid'] },
      })
      .from(sheet)
      .toPdf()
      .get('pdf')
      .then((pdf) => {
        const n = pdf.internal.getNumberOfPages()
        const w = pdf.internal.pageSize.getWidth()
        const hgt = pdf.internal.pageSize.getHeight()
        for (let i = 1; i <= n; i += 1) {
          pdf.setPage(i)
          pdf.setFontSize(8)
          pdf.setTextColor(110, 120, 160)
          pdf.text('Lakshya AI · AI-generated, please verify', 8, hgt - 6)
          pdf.text(`Page ${i} of ${n}`, w - 8, hgt - 6, { align: 'right' })
        }
      })
      .save()
  } finally {
    host.remove()
  }
}
