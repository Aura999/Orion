import { Copy, X } from 'lucide-react'

const MIN_USEFUL_LENGTH = 120
const MIN_BOUNDARY_LENGTH = 60

const normalizeForSimilarity = (text = '') =>
  String(text || '')
    .toLowerCase()
    .replace(/!\[[^\]]*\]\([^)]+\)/g, ' ')
    .replace(/[^a-z0-9]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()

const similarity = (first = '', second = '') => {
  const a = normalizeForSimilarity(first)
  const b = normalizeForSimilarity(second)
  if (!a || !b) return 0
  if (a === b) return 1
  const aTokens = new Set(a.split(' '))
  const bTokens = new Set(b.split(' '))
  let overlap = 0
  aTokens.forEach((token) => {
    if (bTokens.has(token)) overlap += 1
  })
  return overlap / Math.max(1, Math.min(aTokens.size, bTokens.size))
}

const isNaturalStart = (text) => {
  const stripped = text.trimStart()
  if (!stripped) return true
  if (/^(?:[-*]|\d+\.|\u2022)\s+/.test(stripped)) return true
  if (/^[,.;:)\]}]/.test(stripped) || stripped.startsWith('...')) return false
  if (/^[A-Za-z]{3,5},\s+/.test(stripped)) return false
  return /^[A-Z0-9"'(]/.test(stripped)
}

const repairStartBoundary = (text) => {
  const stripped = text.trimStart()
  if (isNaturalStart(stripped)) return stripped

  const windowText = stripped.slice(0, 300)
  const colon = windowText.indexOf(':')
  if (colon >= 8 && colon <= 120) {
    const candidate = stripped.slice(colon + 1).trimStart()
    if (candidate.length >= MIN_BOUNDARY_LENGTH) return candidate
  }

  const sentenceMatch = /(?:[.!?]\s+|\n+)(?=[A-Z0-9"'(-])/.exec(windowText)
  if (sentenceMatch) {
    const candidate = stripped.slice(sentenceMatch.index + sentenceMatch[0].length).trimStart()
    if (candidate.length >= MIN_BOUNDARY_LENGTH) return candidate
  }

  const bulletMatch = /(?:^|\n)\s*(?:[-*]|\d+\.|\u2022)\s+/.exec(stripped.slice(0, 320))
  if (bulletMatch && bulletMatch.index > 0) {
    const candidate = stripped.slice(bulletMatch.index).trimStart()
    if (candidate.length >= MIN_BOUNDARY_LENGTH) return candidate
  }

  return stripped
}

const lastSentenceBoundary = (text, windowSize = 300) => {
  const start = Math.max(0, text.length - windowSize)
  const segment = text.slice(start)
  let last = -1
  const pattern = /[.!?)](?=(?:\s|$))/g
  let match
  while ((match = pattern.exec(segment)) !== null) {
    last = start + match.index + match[0].length
  }
  return last
}

const repairEndBoundary = (text) => {
  const stripped = text.trimEnd()
  if (!stripped || /[.!?)]$/.test(stripped)) return stripped
  const boundary = lastSentenceBoundary(stripped)
  if (boundary >= MIN_BOUNDARY_LENGTH && stripped.length - boundary <= 300) {
    return stripped.slice(0, boundary).trimEnd()
  }
  return stripped
}

const truncateAtNaturalBoundary = (text, limit = 2000) => {
  if (text.length <= limit) return repairEndBoundary(text)
  let truncated = text.slice(0, limit).replace(/\s+\S*$/, '').trimEnd()
  const boundary = lastSentenceBoundary(truncated)
  if (boundary >= MIN_BOUNDARY_LENGTH && truncated.length - boundary <= 300) {
    truncated = truncated.slice(0, boundary).trimEnd()
  }
  return `${truncated}...`
}

const dedupeRepeatedSegments = (text) => {
  const paragraphs = text.split(/\n{2,}/).map((paragraph) => paragraph.trim()).filter(Boolean)
  if (!paragraphs.length) return text.trim()

  const kept = []
  const seen = []
  paragraphs.forEach((paragraph) => {
    if (paragraph.length >= 80 && seen.some((item) => similarity(paragraph, item) >= 0.86)) return
    kept.push(paragraph)
    if (paragraph.length >= 80) seen.push(paragraph)
  })

  const joined = kept.join('\n\n')
  const sentences = joined.split(/(?<=[.!?])\s+/).map((item) => item.trim()).filter(Boolean)
  if (sentences.length < 3) return joined

  const keptSentences = []
  const seenSentences = []
  sentences.forEach((sentence) => {
    if (sentence.length >= 50 && seenSentences.some((item) => similarity(sentence, item) >= 0.82)) return
    keptSentences.push(sentence)
    if (sentence.length >= 50) seenSentences.push(sentence)
  })
  return keptSentences.join(' ')
}

const normalizeContextForDisplay = (text = '') => {
  const raw = String(text || '')
  if (!raw.trim()) return ''

  let cleaned = raw
    .replace(/\r\n?/g, '\n')
    .replace(/!\[[^\]]*\]\([^)]+\)/g, '')
    .replace(/^[ \t]*(Image|Figure):.*$/gim, '')

  const marker = cleaned.search(/(?:---\s*)?(?:Selected\s+References|##\s+References|References:)/i)
  if (marker > 120) {
    cleaned = cleaned.slice(0, marker)
  }

  cleaned = cleaned
    .split('\n')
    .map((line) => line.trim())
    .filter((line) => {
      if (!line) return true
      if (/^-{3,}$/.test(line)) return false
      if (/^(Selected\s+References|References)\b/i.test(line)) return false
      if (/^\d+\s+[^|]{5,}\s+\|\s+[^|]{2,}/.test(line)) return false
      return true
    })
    .join('\n')
    .replace(/[ \t]+/g, ' ')
    .replace(/\n{3,}/g, '\n\n')
    .trim()

  cleaned = dedupeRepeatedSegments(cleaned)
  const beforeBoundaries = cleaned
  cleaned = repairEndBoundary(repairStartBoundary(cleaned))

  if (cleaned.length < MIN_USEFUL_LENGTH && beforeBoundaries.length >= MIN_USEFUL_LENGTH) {
    cleaned = beforeBoundaries
  }

  cleaned = truncateAtNaturalBoundary(cleaned)

  return cleaned.length >= 80 ? cleaned : truncateAtNaturalBoundary(raw.trim())
}

function SourceDrawer({ source, isLoading, error, onClose }) {
  const rawSourceText = source?.raw_text || source?.text || ''
  const sourceText = source?.display_text || normalizeContextForDisplay(rawSourceText)

  const handleCopy = async () => {
    if (!sourceText) return
    await navigator.clipboard?.writeText(sourceText)
  }

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <button
        type="button"
        aria-label="Close source drawer"
        className="absolute inset-0 bg-black/60"
        onClick={onClose}
      />
      <aside className="relative z-10 flex h-full w-full max-w-2xl flex-col border-l border-app-border bg-app-bg shadow-panel">
        <div className="flex items-start justify-between gap-4 border-b border-app-border px-5 py-4">
          <div className="min-w-0">
            <p className="mb-1 text-[11px] uppercase tracking-[0.24em] text-app-muted">PDF Source</p>
            <h2 className="truncate text-base font-semibold text-app-text">
              {source?.filename || 'Source'}
            </h2>
            <div className="mt-2 flex flex-wrap gap-2 text-xs text-app-muted">
              {source ? (
                <>
                  <span className="rounded-full border border-app-border bg-black/20 px-2 py-0.5">
                    Page {source.page ?? 'unknown'}
                  </span>
                  <span className="rounded-full border border-app-border bg-black/20 px-2 py-0.5">
                    Chunk {source.chunk_index ?? 'unknown'}
                  </span>
                </>
              ) : (
                <span>Loading retrieved context</span>
              )}
            </div>
          </div>
          <button
            type="button"
            aria-label="Close source drawer"
            className="rounded-lg border border-app-border bg-app-hover p-2 text-app-muted transition hover:text-app-text"
            onClick={onClose}
          >
            <X size={16} />
          </button>
        </div>

        <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
          {isLoading ? (
            <div className="rounded-xl border border-app-border bg-app-hover p-4 text-sm text-app-muted">
              Loading source text...
            </div>
          ) : error ? (
            <p className="rounded-xl border border-red-500/40 bg-red-500/10 p-4 text-sm text-app-text">
              {error}
            </p>
          ) : (
            <div className="rounded-xl border border-app-border bg-app-input p-4 shadow-soft">
              <div className="mb-3 flex items-center justify-between gap-3">
                <p className="text-xs font-semibold uppercase tracking-[0.2em] text-app-muted">
                  Retrieved Context
                </p>
                {rawSourceText && sourceText !== rawSourceText ? (
                  <span className="rounded-full border border-app-border bg-black/20 px-2 py-0.5 text-[11px] text-app-muted">
                    Clean display excerpt
                  </span>
                ) : null}
              </div>
              <pre className="max-h-[70vh] whitespace-pre-wrap break-words font-sans text-sm leading-7 text-app-text">
                {sourceText || 'No source text available for this chunk.'}
              </pre>
            </div>
          )}
        </div>

        <div className="flex justify-end gap-2 border-t border-app-border px-5 py-4">
          <button
            type="button"
            className="inline-flex items-center gap-2 rounded-lg border border-app-border bg-app-hover px-3 py-2 text-sm text-app-text transition hover:border-app-accent/60"
            onClick={handleCopy}
            disabled={!sourceText}
          >
            <Copy size={15} />
            Copy displayed context
          </button>
        </div>
      </aside>
    </div>
  )
}

export default SourceDrawer
