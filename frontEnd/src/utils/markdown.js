const isAbsoluteUrl = (value) => /^https?:\/\//i.test(value)

const normalizeCitationSegment = (segment) => {
  const protectedCitations = []
  const protectedSegment = segment.replace(/\[Source\s+\d+(?:,\s*Source\s+\d+)*\]/gi, (match) => {
    protectedCitations.push(match)
    return `@@SOURCE_CITATION_${protectedCitations.length - 1}@@`
  })

  return protectedSegment
    .replace(/(^|[^\[\w])(Source\s+\d+(?:\s*Source\s+\d+)+)(?![\]\w])/gi, (match, prefix, citationRun) => {
      const numbers = [...citationRun.matchAll(/Source\s+(\d+)/gi)].map((item) => item[1])
      return `${prefix}[${numbers.map((number) => `Source ${number}`).join(', ')}]`
    })
    .replace(/(^|[^\[\w])Source\s+(\d+)(?![\]\w])/gi, (match, prefix, number) => {
      if (/^@@SOURCE_CITATION_\d+@@$/.test(match)) return match
      return `${prefix}[Source ${number}]`
    })
    .replace(/@@SOURCE_CITATION_(\d+)@@/g, (_match, index) => protectedCitations[Number(index)])
}

const normalizeInlineCitations = (markdown) => {
  const parts = String(markdown).split(/(```[\s\S]*?```)/g)
  return parts.map((part) => (part.startsWith('```') ? part : normalizeCitationSegment(part))).join('')
}

export const normalizeCitationsForRender = normalizeInlineCitations

export const resolveImageUrl = (src) => {
  if (!src) return src
  if (isAbsoluteUrl(src) || src.startsWith('data:') || src.startsWith('blob:')) {
    return src
  }
  const baseUrl = import.meta.env.VITE_API_BASE_URL || ''
  if (!baseUrl) return src
  if (src.startsWith('/')) {
    return `${baseUrl}${src}`
  }
  return `${baseUrl}/${src}`
}

export const sanitizeMarkdownForRender = (markdown = '') => (
  normalizeInlineCitations(markdown)
    .replace(/>?\s*\*\*\[?image generation failed\]?\*\*[\s\S]*?(?=\n{2,}|$)/gi, '')
    .replace(/^>?\s*(error|traceback|stack trace):.*$/gim, '')
    .replace(/^>?.*(500 internal|internal server error|api key|google\.genai|openai).*$/gim, '')
)
