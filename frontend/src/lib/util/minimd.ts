/**
 * A tiny Markdown subset for SRD rules texts: paragraphs, **bold**, *italic*, lists and pipe
 * tables. Everything is HTML-escaped first, so the output is safe for {@html}.
 */

const escape = (s: string) =>
  s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;')

function inline(s: string): string {
  return escape(s)
    .replace(/\*\*_?(.+?)_?\*\*/g, '<b>$1</b>')
    .replace(/(^|[^*])\*(?!\s)(.+?)\*/g, '$1<i>$2</i>')
    .replace(/(^|\s)_(?!\s)(.+?)_(?=\s|[.,;:]|$)/g, '$1<i>$2</i>')
}

function table(lines: string[]): string {
  const rows = lines
    .filter((l) => !/^\|?\s*:?-{2,}/.test(l.replace(/\|/g, '|').trim()))
    .map((l) => l.trim().replace(/^\||\|$/g, '').split('|').map((c) => inline(c.trim())))
  if (!rows.length) return ''
  const [head, ...body] = rows
  return (
    `<table><thead><tr>${head.map((c) => `<th>${c}</th>`).join('')}</tr></thead>` +
    `<tbody>${body.map((r) => `<tr>${r.map((c) => `<td>${c}</td>`).join('')}</tr>`).join('')}</tbody></table>`
  )
}

export function minimd(text: string): string {
  const out: string[] = []
  for (const block of text.replace(/\r/g, '').split(/\n{2,}/)) {
    const lines = block.split('\n').filter((l) => l.trim())
    if (!lines.length) continue
    if (lines.every((l) => l.trim().startsWith('|'))) out.push(table(lines))
    else if (lines.every((l) => /^\s*([-*•]|\d+\.)\s+/.test(l)))
      out.push(`<ul>${lines.map((l) => `<li>${inline(l.replace(/^\s*([-*•]|\d+\.)\s+/, ''))}</li>`).join('')}</ul>`)
    else out.push(`<p>${lines.map(inline).join('<br>')}</p>`)
  }
  return out.join('')
}
