import { useState } from 'react'
import { CheckCircle2, MessageSquareText, Send, ThumbsDown, ThumbsUp } from 'lucide-react'
import { submitFeedback } from '../../services/api'

const NEGATIVE_REASONS = [
  'Incorrect',
  'Not grounded',
  'Missing detail',
  'Too verbose',
  'Poor structure',
  'Bad citations',
  'Other'
]

const REFINE_INTENTS = new Set(['edit_or_refine_content', 'refine_content', 'refinement'])

const inferRouteType = (message) => {
  const metadata = message.metadata || {}
  const routeType = message.routeType || metadata.route_type
  if (routeType) return routeType
  if (message.intent === 'generate_content') return 'blog'
  if (REFINE_INTENTS.has(message.intent) || REFINE_INTENTS.has(metadata.intent)) return 'refinement'
  if (Array.isArray(message.sources) && message.sources.some((source) => source?.type === 'pdf_chunk' || source?.document_id)) {
    return 'rag'
  }
  return 'chat'
}

const compactPreview = (content) =>
  (content || '')
    .replace(/\s+/g, ' ')
    .trim()
    .slice(0, 500)

const getEvaluationScore = (evaluation) => {
  const value = Number(evaluation?.scores?.overall)
  return Number.isFinite(value) ? value : null
}

function FeedbackControls({ message, conversationId }) {
  const [mode, setMode] = useState('idle')
  const [reason, setReason] = useState('')
  const [comment, setComment] = useState('')
  const [error, setError] = useState('')

  const saveFeedback = async (rating, nextReason = reason, nextComment = comment) => {
    setMode('saving')
    setError('')
    try {
      const evaluation = message.evaluation || null
      await submitFeedback({
        message_id: message.backendMessageId || message.id || null,
        request_id: message.requestId || message.metadata?.request_id || null,
        conversation_id: message.backendConversationId || message.conversationId || conversationId || null,
        route_type: inferRouteType(message),
        intent: message.intent || message.metadata?.intent || null,
        rating,
        reason: rating === 'negative' ? nextReason || null : null,
        comment: rating === 'negative' ? nextComment.trim() || null : null,
        message_preview: compactPreview(message.content),
        evaluation_id: evaluation?.evaluation_id || null,
        evaluation_overall: getEvaluationScore(evaluation),
        evaluation_passed: typeof evaluation?.passed === 'boolean' ? evaluation.passed : null,
        sources_count: Array.isArray(message.sources) ? message.sources.length : null
      })
      setMode('saved')
    } catch (feedbackError) {
      setError(feedbackError?.message || 'Could not save feedback. Try again.')
      setMode(rating === 'negative' ? 'negative' : 'idle')
    }
  }

  if (mode === 'saved') {
    return (
      <div className="mt-3 border-t border-app-border pt-3">
        <div className="inline-flex items-center gap-2 rounded-full border border-emerald-500/25 bg-emerald-500/10 px-3 py-1.5 text-xs text-emerald-200">
          <CheckCircle2 size={14} />
          Feedback saved. Thank you.
        </div>
      </div>
    )
  }

  return (
    <div className="mt-3 border-t border-app-border pt-3 text-xs text-app-muted">
      <div className="flex flex-wrap items-center gap-2">
        <span className="inline-flex items-center gap-1.5 font-medium text-app-text">
          <MessageSquareText size={14} />
          Was this helpful?
        </span>
        <button
          type="button"
          className="inline-flex items-center gap-1.5 rounded-full border border-app-border bg-black/20 px-2.5 py-1 transition hover:border-emerald-500/40 hover:text-app-text disabled:cursor-wait disabled:opacity-60"
          disabled={mode === 'saving'}
          onClick={() => saveFeedback('positive')}
        >
          <ThumbsUp size={13} />
          Helpful
        </button>
        <button
          type="button"
          className="inline-flex items-center gap-1.5 rounded-full border border-app-border bg-black/20 px-2.5 py-1 transition hover:border-amber-500/40 hover:text-app-text disabled:cursor-wait disabled:opacity-60"
          disabled={mode === 'saving'}
          onClick={() => {
            setError('')
            setMode('negative')
          }}
        >
          <ThumbsDown size={13} />
          Needs improvement
        </button>
        {mode === 'saving' ? <span>Saving...</span> : null}
      </div>

      {mode === 'negative' ? (
        <div className="mt-3 rounded-xl border border-app-border bg-black/20 p-3">
          <div className="mb-2 flex flex-wrap gap-2">
            {NEGATIVE_REASONS.map((item) => (
              <button
                key={item}
                type="button"
                className={`rounded-full border px-2.5 py-1 transition ${
                  reason === item
                    ? 'border-app-accent/60 bg-app-accent/10 text-app-accent'
                    : 'border-app-border bg-app-input text-app-muted hover:border-app-accent/40 hover:text-app-text'
                }`}
                onClick={() => setReason(item)}
              >
                {item}
              </button>
            ))}
          </div>
          <textarea
            value={comment}
            onChange={(event) => setComment(event.target.value)}
            placeholder="Add a note..."
            maxLength={1000}
            className="min-h-[72px] w-full resize-y rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none transition placeholder:text-app-muted focus:border-app-accent"
          />
          <div className="mt-2 flex flex-wrap items-center gap-2">
            <button
              type="button"
              className="inline-flex items-center gap-1.5 rounded-full border border-app-accent/50 bg-app-accent/10 px-3 py-1.5 font-medium text-app-accent transition hover:border-app-accent disabled:cursor-wait disabled:opacity-60"
              disabled={mode === 'saving'}
              onClick={() => saveFeedback('negative')}
            >
              <Send size={13} />
              Submit feedback
            </button>
            <button
              type="button"
              className="rounded-full border border-app-border px-3 py-1.5 text-app-muted transition hover:border-app-accent/40 hover:text-app-text"
              onClick={() => {
                setMode('idle')
                setReason('')
                setComment('')
                setError('')
              }}
            >
              Cancel
            </button>
          </div>
        </div>
      ) : null}

      {error ? <p className="mt-2 text-red-300">{error}</p> : null}
    </div>
  )
}

export default FeedbackControls
