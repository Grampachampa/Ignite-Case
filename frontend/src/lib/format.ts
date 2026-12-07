const eurFmt = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })
const eurFmtDe = new Intl.NumberFormat('de-DE', { style: 'currency', currency: 'EUR', maximumFractionDigits: 0 })
const numFmt = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })

export const formatEur = (n: number | null | undefined, lang: 'en' | 'de' = 'en') =>
  n === null || n === undefined || !Number.isFinite(n) ? '—' : (lang === 'de' ? eurFmtDe : eurFmt).format(n)

export const formatNumber = (n: number | null | undefined) =>
  n === null || n === undefined || !Number.isFinite(n) ? '' : numFmt.format(n)

/** Accepts both fractions (0.25) and percentages (25). */
export const ratePct = (rate: number) => (rate <= 1 ? rate * 100 : rate)

export const formatRate = (rate: number | null | undefined) =>
  rate === null || rate === undefined ? '—' : `${numFmt.format(ratePct(rate))}%`

/** Document percentages: "35%" in English, "35 %" in German. */
export const formatPctLang = (rate: number | null | undefined, lang: 'en' | 'de' = 'en') =>
  rate === null || rate === undefined ? '—' : `${numFmt.format(ratePct(rate))}${lang === 'de' ? ' %' : '%'}`

export function formatDate(iso: string, lang: 'en' | 'de' = 'en', withTime = false) {
  const d = new Date(iso)
  if (Number.isNaN(d.getTime())) return iso
  return d.toLocaleDateString(lang === 'de' ? 'de-DE' : 'en-GB', {
    day: 'numeric',
    month: 'short',
    year: 'numeric',
    ...(withTime ? { hour: '2-digit', minute: '2-digit' } : {}),
  })
}

export function relativeTime(iso: string) {
  const d = new Date(iso).getTime()
  if (Number.isNaN(d)) return ''
  const s = Math.round((Date.now() - d) / 1000)
  if (s < 60) return 'just now'
  const m = Math.round(s / 60)
  if (m < 60) return `${m} min ago`
  const h = Math.round(m / 60)
  if (h < 24) return `${h} h ago`
  return formatDate(iso, 'en', true)
}

/** Display the verified excerpt in quotation marks, folding line wraps for the preview. */
export function quoteExcerpt(excerpt: string) {
  return `“${excerpt.replace(/\s+/g, ' ').trim()}”`
}
