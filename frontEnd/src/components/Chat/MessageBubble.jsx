import { useEffect, useState } from 'react'
import { FileCheck2 } from 'lucide-react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import { Prism as SyntaxHighlighter } from 'react-syntax-highlighter'
import { vscDarkPlus } from 'react-syntax-highlighter/dist/esm/styles/prism'
import { createExport, getExportDownloadUrl, getPublishingConfig } from '../../services/api'
import { resolveImageUrl, sanitizeMarkdownForRender } from '../../utils/markdown'
import EvaluationBadge from './EvaluationBadge'
import FeedbackControls from './FeedbackControls'
import PublishModal from './PublishModal'
import RewritePackModal from './RewritePackModal'

const sourceMarkerPattern = /\[(Source\s+\d+(?:\s*,\s*Source\s+\d+)*)\]/g

const isSafeWebUrl = (url) => /^https?:\/\//i.test(url || '')

const getSourceType = (source) => {
  if (!source) return 'unavailable'
  if (source.type === 'pdf_chunk' || (source.document_id && source.chunk_index !== undefined && source.chunk_index !== null)) {
    return 'pdf_chunk'
  }
  if ((source.type === 'web_reference' || source.url) && isSafeWebUrl(source.url)) {
    return 'web_reference'
  }
  return 'unavailable'
}

const inlineSourceClass = 'mx-0.5 rounded-full border px-2 py-0.5 text-xs font-medium transition'
const interactiveSourceClass = `${inlineSourceClass} border-app-accent/50 bg-app-accent/10 text-app-accent hover:border-app-accent hover:bg-app-accent/15`
const unavailableSourceClass = `${inlineSourceClass} cursor-default border-app-border bg-black/10 text-app-muted`

function renderInlineSource(sourceNumber, source, key, onSourceClick) {
  const sourceType = getSourceType(source)
  const label = source?.label || `Source ${sourceNumber}`

  if (sourceType === 'pdf_chunk') {
    return (
      <button
        key={key}
        type="button"
        className={interactiveSourceClass}
        onClick={() => onSourceClick?.(source)}
        title={source.filename ? `Open ${source.filename}` : 'Open source'}
      >
        {label}
      </button>
    )
  }

  if (sourceType === 'web_reference') {
    return (
      <a
        key={key}
        className={interactiveSourceClass}
        href={source.url}
        target="_blank"
        rel="noopener noreferrer"
        title={source.title || source.url}
      >
        {label}
      </a>
    )
  }

  return (
    <span key={key} className={unavailableSourceClass}>
      {label}
    </span>
  )
}

function renderWithSourceBadges(children, sources, onSourceClick) {
  return children.map((child, childIndex) => {
    if (typeof child !== 'string') return child

    const parts = []
    let lastIndex = 0
    let match
    sourceMarkerPattern.lastIndex = 0
    while ((match = sourceMarkerPattern.exec(child)) !== null) {
      const sourceNumbers = [...match[1].matchAll(/Source\s+(\d+)/gi)].map((item) => Number(item[1]))
      if (match.index > lastIndex) {
        parts.push(child.slice(lastIndex, match.index))
      }
      parts.push('[')
      sourceNumbers.forEach((sourceNumber, index) => {
        if (index > 0) parts.push(', ')
        const source = sources[sourceNumber - 1]
        parts.push(renderInlineSource(sourceNumber, source, `${childIndex}-${match.index}-${sourceNumber}`, onSourceClick))
      })
      parts.push(']')
      lastIndex = match.index + match[0].length
    }

    if (lastIndex < child.length) {
      parts.push(child.slice(lastIndex))
    }
    return parts.length ? parts : child
  })
}

function renderSourceListItem(source, index, onSourceClick) {
  const sourceType = getSourceType(source)
  const label = source?.label || `Source ${index + 1}`

  if (sourceType === 'pdf_chunk') {
    return (
      <button
        key={source.source_id || source.chunk_id || `${source.document_id}-${source.chunk_index}`}
        type="button"
        className="rounded-full border border-app-border bg-black/20 px-2 py-1 text-xs text-app-muted transition hover:border-app-accent/60 hover:text-app-text"
        onClick={() => onSourceClick?.(source)}
      >
        {label} - {source.filename || 'Document'} - page {source.page ?? 'unknown'}
      </button>
    )
  }

  if (sourceType === 'web_reference') {
    return (
      <a
        key={source.url || `${label}-${index}`}
        className="rounded-full border border-app-border bg-black/20 px-2 py-1 text-xs text-app-muted transition hover:border-app-accent/60 hover:text-app-text"
        href={source.url}
        target="_blank"
        rel="noopener noreferrer"
        title={source.title || source.url}
      >
        {label} - {source.title || source.url}
      </a>
    )
  }

  return (
    <span
      key={`${label}-${index}`}
      className="cursor-default rounded-full border border-app-border bg-black/10 px-2 py-1 text-xs text-app-muted"
    >
      {label}
    </span>
  )
}

const renderSourceChildren = (children, sources, onSourceClick) =>
  renderWithSourceBadges(Array.isArray(children) ? children : [children], sources, onSourceClick)

const EXPORT_INTENTS = new Set([
  'generate_content',
  'edit_or_refine_content',
  'refine_content',
  'refinement'
])

const EXPORT_ROUTE_TYPES = new Set(['blog', 'refinement', 'content_generation'])

const inferExportTitle = (content) => {
  const heading = content.match(/^#\s+(.+)$/m)
  if (heading?.[1]) return heading[1].trim().slice(0, 120)
  const firstLine = content
    .split('\n')
    .map((line) => line.replace(/[#*_`[\]()]/g, '').trim())
    .find(Boolean)
  return (firstLine || 'ProjectX Export').slice(0, 120)
}

const isExportEligible = (message, isUser, isError) => {
  if (isUser || isError || message.isStreaming) return false
  const content = message.content || ''
  if (content.trim().length > 800) return true
  const metadata = message.metadata || {}
  return (
    EXPORT_INTENTS.has(message.intent) ||
    EXPORT_INTENTS.has(metadata.intent) ||
    EXPORT_ROUTE_TYPES.has(message.routeType) ||
    EXPORT_ROUTE_TYPES.has(metadata.route_type)
  )
}

const exportDocumentType = (routeType) => {
  if (routeType === 'rag') return 'PDF-grounded summary'
  if (routeType === 'blog') return 'AI-generated research brief'
  if (routeType === 'refinement') return 'Refined content'
  return 'AI-generated report'
}

const pluralize = (count, label) => `${count} ${label}${count === 1 ? '' : 's'}`

function UploadSuccessCard({ status }) {
  const documents = status?.documents || []
  const failedDocuments = status?.failedDocuments || []
  const suggestions = status?.suggestions || []

  return (
    <div className="rounded-xl border border-app-border bg-black/20 p-4">
      <div className="mb-3 flex items-center gap-2">
        <span className="rounded-lg border border-app-accent/30 bg-app-accent/10 p-2 text-app-accent">
          <FileCheck2 size={18} />
        </span>
        <div>
          <p className="text-sm font-semibold text-app-text">PDF ready</p>
          <p className="text-xs text-app-muted">Ready for questions, summaries, and grounded content.</p>
        </div>
      </div>

      <div className="space-y-2">
        {documents.map((document) => {
          const pageCount = document.page_count ?? document.pages
          const chunkCount = document.chunk_count ?? document.chunks_indexed
          const indexedMeta = [
            Number.isFinite(pageCount) ? pluralize(pageCount, 'page') : null,
            Number.isFinite(chunkCount) ? `${pluralize(chunkCount, 'chunk')} indexed` : null
          ].filter(Boolean)

          return (
            <div
              key={document.document_id || document.filename}
              className="rounded-lg border border-app-border bg-app-input px-3 py-2"
            >
              <p className="truncate text-sm font-medium text-app-text">{document.filename || 'Uploaded PDF'}</p>
              {indexedMeta.length ? (
                <p className="mt-1 text-xs text-app-muted">{indexedMeta.join(' - ')}</p>
              ) : null}
              <p className="mt-1 text-xs text-emerald-300">Status: ready</p>
            </div>
          )
        })}
      </div>

      {suggestions.length ? (
        <div className="mt-3">
          <p className="mb-2 text-xs font-semibold uppercase tracking-[0.18em] text-app-muted">Try</p>
          <div className="flex flex-wrap gap-2">
            {suggestions.map((suggestion) => (
              <span
                key={suggestion}
                className="rounded-full border border-app-border bg-black/20 px-2.5 py-1 text-xs text-app-muted"
              >
                {suggestion}
              </span>
            ))}
          </div>
        </div>
      ) : null}

      {failedDocuments.length ? (
        <p className="mt-3 rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">
          Some files were not indexed:{' '}
          {failedDocuments.map((document) => `${document.filename}: ${document.error || document.status}`).join('; ')}
        </p>
      ) : null}
    </div>
  )
}

function ExportControls({ message }) {
  const [exportingFormat, setExportingFormat] = useState(null)
  const [exportError, setExportError] = useState('')
  const [exportSuccess, setExportSuccess] = useState('')

  const handleExport = async (format) => {
    setExportingFormat(format)
    setExportError('')
    setExportSuccess('')
    try {
      const title = inferExportTitle(message.content || '')
      const routeType =
        message.routeType ||
        message.metadata?.route_type ||
        (message.intent === 'generate_content' ? 'blog' : undefined) ||
        (['edit_or_refine_content', 'refine_content', 'refinement'].includes(message.intent)
          ? 'refinement'
          : undefined)
      const result = await createExport({
        content: message.content || '',
        format,
        title,
        metadata: {
          message_id: message.backendMessageId || message.id,
          conversation_id: message.backendConversationId || message.conversationId || null,
          intent: message.intent,
          route_type: routeType,
          document_type: exportDocumentType(routeType),
          sources_count: Array.isArray(message.sources) ? message.sources.length : 0,
          evaluation: message.evaluation || null
        }
      })
      const link = document.createElement('a')
      link.href = getExportDownloadUrl(result.download_url)
      link.download = result.filename || ''
      document.body.appendChild(link)
      link.click()
      link.remove()
      setExportSuccess(`${format === 'markdown' ? 'MD' : format.toUpperCase()} ready`)
    } catch (error) {
      setExportError(error?.message || 'Export failed. Please try again.')
    } finally {
      setExportingFormat(null)
    }
  }

  return (
    <div className="mt-3 border-t border-app-border pt-3">
      <div className="flex flex-wrap items-center gap-2 text-xs text-app-muted">
        <span className="font-medium text-app-text">Export:</span>
        {['markdown', 'pdf', 'docx'].map((format) => (
          <button
            key={format}
            type="button"
            className="rounded-full border border-app-border bg-black/20 px-2.5 py-1 uppercase tracking-wide transition hover:border-app-accent/60 hover:text-app-text disabled:cursor-wait disabled:opacity-60"
            disabled={Boolean(exportingFormat)}
            onClick={() => handleExport(format)}
          >
            {exportingFormat === format ? 'Preparing...' : format === 'markdown' ? 'MD' : format}
          </button>
        ))}
      </div>
      {exportError ? <p className="mt-2 text-xs text-red-300">{exportError}</p> : null}
      {exportSuccess && !exportError ? <p className="mt-2 text-xs text-emerald-300">{exportSuccess}</p> : null}
    </div>
  )
}

function PublishControls({ message }) {
  const [isOpen, setIsOpen] = useState(false)
  const [rewriteOpen, setRewriteOpen] = useState(false)
  const [publishDraft, setPublishDraft] = useState(null)
  const [publishedJob, setPublishedJob] = useState(message.metadata?.publishing || null)
  const [publishingEnabled, setPublishingEnabled] = useState(false)

  useEffect(() => {
    let cancelled = false
    getPublishingConfig()
      .then((config) => {
        if (!cancelled) setPublishingEnabled(Boolean(config?.enabled))
      })
      .catch(() => {
        if (!cancelled) setPublishingEnabled(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const publishFailed = publishedJob?.status === 'failed'
  const isScheduled = ['scheduled', 'due', 'processing'].includes(publishedJob?.schedule_status)
  const isPubliclyViewable = Boolean(publishedJob?.is_publicly_viewable)
  const statusLabel = publishFailed
    ? 'DEV.to publishing failed'
    : isScheduled
      ? `Scheduled for ${publishedJob?.scheduled_for ? new Date(publishedJob.scheduled_for).toLocaleString() : 'later'}`
      : isPubliclyViewable
        ? 'Published to DEV.to'
        : 'Draft created on DEV.to'
  const publishLink = isPubliclyViewable
    ? publishedJob?.external_url
    : publishedJob?.dashboard_url || 'https://dev.to/dashboard'
  const publishLinkLabel = isPubliclyViewable ? 'View Post' : 'Open DEV.to Dashboard'
  const title = inferExportTitle(message.content || '')
  const canRepurpose = (message.content || '').trim().length >= 400

  if (!publishingEnabled && !publishedJob && !canRepurpose) return null

  return (
    <div className="mt-3 border-t border-app-border pt-3">
      <div className="flex flex-wrap items-center gap-2 text-xs text-app-muted">
        {publishingEnabled || publishedJob ? (
          <>
            <span className="font-medium text-app-text">Publishing:</span>
            <button
              type="button"
              className="rounded-full border border-app-border bg-black/20 px-2.5 py-1 transition hover:border-app-accent/60 hover:text-app-text"
              onClick={() => {
                setPublishDraft(null)
                setIsOpen(true)
              }}
            >
              Publish
            </button>
          </>
        ) : null}
        {canRepurpose ? (
          <>
            <span className="font-medium text-app-text">Repurpose:</span>
            <button
              type="button"
              className="rounded-full border border-app-border bg-black/20 px-2.5 py-1 transition hover:border-app-accent/60 hover:text-app-text"
              onClick={() => setRewriteOpen(true)}
            >
              Generate Pack
            </button>
          </>
        ) : null}
      </div>
      {publishedJob ? (
        <div className="mt-2 space-y-1 text-xs">
          <p className={publishFailed ? 'text-red-300' : 'text-emerald-300'}>
            {statusLabel}
            {!publishFailed && publishLink ? (
              <>
                {' '}
                <a
                  href={publishLink}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="underline underline-offset-4"
                >
                  {publishLinkLabel}
                </a>
              </>
            ) : null}
          </p>
          {publishFailed && publishedJob?.error_message ? (
            <p className="text-app-muted">{publishedJob.error_message}</p>
          ) : null}
          {!publishFailed && !isPubliclyViewable && !isScheduled ? (
            <p className="text-app-muted">Drafts may not be publicly viewable until published.</p>
          ) : null}
        </div>
      ) : null}
      {isOpen ? (
        <PublishModal
          message={message}
          title={title}
          initialDraft={publishDraft}
          onClose={() => setIsOpen(false)}
          onPublished={(job) => setPublishedJob(job)}
        />
      ) : null}
      {rewriteOpen ? (
        <RewritePackModal
          message={message}
          publishingEnabled={publishingEnabled}
          onClose={() => setRewriteOpen(false)}
          onUseDevtoDraft={(draft) => {
            setPublishDraft(draft)
            setRewriteOpen(false)
            setIsOpen(true)
          }}
        />
      ) : null}
    </div>
  )
}

function MessageBubble({ message, onSourceClick }) {
  const isUser = message.role === 'user'
  const isError = Boolean(message.isError)
  const sources = message.sources ?? []
  const drawerSources = sources.filter((source) => getSourceType(source) === 'pdf_chunk')
  const showExportControls = isExportEligible(message, isUser, isError)
  const isUploadSuccess = message.messageType === 'upload_success' && message.uploadStatus
  const showEvaluation = !isUser && !isError && !isUploadSuccess && !message.isStreaming && message.evaluation
  const showFeedbackControls =
    !isUser &&
    !isError &&
    !isUploadSuccess &&
    !message.isStreaming &&
    ((message.content || '').trim().length > 180 || showExportControls || Boolean(message.evaluation) || drawerSources.length > 0)

  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[92%] overflow-hidden rounded-2xl px-4 py-3 text-sm leading-relaxed sm:max-w-[82%] ${
          isUser
            ? 'bg-[#1c1c1c] text-app-text lg:max-w-[68%]'
            : isError
              ? 'border border-red-500/40 bg-red-500/10 text-app-text'
              : 'border border-app-border bg-app-hover text-app-text shadow-soft lg:max-w-[78%]'
        }`}
      >
        {isUploadSuccess ? (
          <UploadSuccessCard status={message.uploadStatus} />
        ) : (
          <ReactMarkdown
            remarkPlugins={[remarkGfm]}
            components={{
            h1: ({ ...props }) => <h1 className="mb-3 mt-1 font-display text-xl font-semibold leading-snug" {...props} />,
            h2: ({ ...props }) => <h2 className="mb-2 mt-5 font-display text-lg font-semibold leading-snug" {...props} />,
            h3: ({ ...props }) => <h3 className="mb-2 mt-4 text-base font-semibold leading-snug" {...props} />,
            p: ({ children, ...props }) => (
              <p className="mb-3 text-sm leading-7 text-app-text last:mb-0" {...props}>
                {renderSourceChildren(children, sources, onSourceClick)}
              </p>
            ),
            ul: ({ ...props }) => <ul className="mb-3 ml-5 list-disc space-y-1.5" {...props} />,
            ol: ({ ...props }) => <ol className="mb-3 ml-5 list-decimal space-y-1.5" {...props} />,
            li: ({ children, ...props }) => (
              <li className="text-sm leading-7 text-app-text" {...props}>
                {renderSourceChildren(children, sources, onSourceClick)}
              </li>
            ),
            blockquote: ({ ...props }) => (
              <blockquote className="mb-3 border-l-2 border-app-accent/60 pl-3 text-app-muted" {...props} />
            ),
            a: ({ ...props }) => (
              <a className="text-app-accent underline underline-offset-4" {...props} />
            ),
            table: ({ ...props }) => (
              <div className="mb-3 overflow-x-auto rounded-lg border border-app-border">
                <table className="min-w-full border-collapse text-sm" {...props} />
              </div>
            ),
            th: ({ ...props }) => (
              <th className="border-b border-app-border bg-black/20 px-3 py-2 text-left font-semibold" {...props} />
            ),
            td: ({ ...props }) => (
              <td className="border-b border-app-border px-3 py-2 align-top text-app-text" {...props} />
            ),
            img: ({ src, alt, ...props }) => (
              <img
                src={resolveImageUrl(src)}
                alt={alt || ''}
                className="mt-3 rounded-xl border border-app-border"
                loading="lazy"
                {...props}
              />
            ),
            code({ inline, className, children, ...props }) {
              const match = /language-(\w+)/.exec(className || '')
              if (!inline && match) {
                return (
                  <SyntaxHighlighter
                    style={vscDarkPlus}
                    language={match[1]}
                    PreTag="div"
                    customStyle={{
                      background: '#141414',
                      borderRadius: '12px',
                      padding: '16px',
                      marginTop: '8px'
                    }}
                    {...props}
                  >
                    {String(children).replace(/\n$/, '')}
                  </SyntaxHighlighter>
                )
              }
              return (
                <code className="rounded bg-black/40 px-1 py-0.5 text-xs" {...props}>
                  {children}
                </code>
              )
            }
            }}
          >
            {sanitizeMarkdownForRender(message.content || '')}
          </ReactMarkdown>
        )}
        {message.isStreaming ? (
          <div className="mt-2 flex items-center gap-2 text-xs text-app-muted">
            <span className="inline-block h-4 w-1 animate-pulse rounded bg-app-accent align-middle" />
            {message.statusMessage ? <span>{message.statusMessage}</span> : null}
          </div>
        ) : null}
        {showExportControls ? <ExportControls message={message} /> : null}
        {showExportControls ? <PublishControls message={message} /> : null}
        {!isUser && drawerSources.length > 0 ? (
          <div className="mt-3 flex flex-wrap gap-2 border-t border-app-border pt-3">
            {drawerSources.map((source, index) => renderSourceListItem(source, index, onSourceClick))}
          </div>
        ) : null}
        {showEvaluation ? <EvaluationBadge evaluation={message.evaluation} /> : null}
        {showFeedbackControls ? <FeedbackControls message={message} conversationId={message.conversationId} /> : null}
      </div>
    </div>
  )
}

export default MessageBubble
