import { useState } from 'react'
import { CheckCircle2, ChevronDown, ChevronRight, ShieldCheck, TriangleAlert } from 'lucide-react'

const SCORE_LABELS = [
  ['overall', 'Overall'],
  ['instruction_following', 'Instruction following'],
  ['grounding', 'Grounding'],
  ['structure', 'Structure'],
  ['citation_quality', 'Citation quality'],
  ['completeness', 'Completeness'],
  ['conciseness', 'Conciseness']
]

const formatScore = (score) => {
  const value = Number(score)
  if (!Number.isFinite(value)) return null
  const bounded = Math.max(0, Math.min(10, value))
  return `${bounded}/10`
}

const normalizeRecommendations = (recommendations) => {
  if (Array.isArray(recommendations)) return recommendations.filter(Boolean)
  if (typeof recommendations === 'string' && recommendations.trim()) return [recommendations.trim()]
  return []
}

function EvaluationBadge({ evaluation }) {
  const [expanded, setExpanded] = useState(false)
  if (!evaluation) return null

  const scores = evaluation.scores || {}
  const overall = formatScore(scores.overall)
  const grounding = formatScore(scores.grounding)
  const citations = formatScore(scores.citation_quality)
  const flags = Array.isArray(evaluation.flags) ? evaluation.flags.filter(Boolean) : []
  const recommendations = normalizeRecommendations(evaluation.recommendations)
  const revision = evaluation.revision || null
  const autoRevised = revision?.auto_revised === true
  const passed = evaluation.passed === true
  const needsReview = evaluation.passed === false || flags.length > 0

  const statusLabel = autoRevised ? 'Revised' : passed && !needsReview ? 'Passed' : needsReview ? 'Needs review' : 'Evaluated'
  const statusClass = needsReview
    ? 'border-amber-500/30 bg-amber-500/10 text-amber-200'
    : 'border-emerald-500/25 bg-emerald-500/10 text-emerald-200'
  const Icon = needsReview ? TriangleAlert : CheckCircle2

  const scoreRows = SCORE_LABELS
    .map(([key, label]) => [label, formatScore(scores[key])])
    .filter(([, value]) => value)

  return (
    <div className="mt-3 border-t border-app-border pt-3">
      <button
        type="button"
        className={`inline-flex flex-wrap items-center gap-2 rounded-full border px-3 py-1.5 text-xs transition hover:border-app-accent/60 ${statusClass}`}
        onClick={() => setExpanded((value) => !value)}
        aria-expanded={expanded}
        aria-label="Toggle evaluation details"
      >
        {expanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
        <ShieldCheck size={14} />
        <span className="font-medium">Evaluated</span>
        {autoRevised ? <span>Revised</span> : null}
        {overall ? <span>Overall {overall}</span> : null}
        <span className="inline-flex items-center gap-1">
          <Icon size={13} />
          {statusLabel}
        </span>
      </button>

      {!expanded ? (
        <div className="mt-2 flex flex-wrap gap-2 text-[11px] text-app-muted">
          {grounding ? <span>Grounding {grounding}</span> : null}
          {citations ? <span>Citations {citations}</span> : null}
          {flags.length ? <span>{flags.length} flag{flags.length === 1 ? '' : 's'}</span> : null}
          {autoRevised ? <span>Auto-revised once</span> : null}
        </div>
      ) : null}

      {expanded ? (
        <div className="mt-3 rounded-xl border border-app-border bg-black/20 p-3 text-xs text-app-muted">
          <div className="mb-3 flex items-center justify-between gap-3">
            <p className="font-semibold text-app-text">Evaluation Details</p>
            <span className={`rounded-full border px-2 py-0.5 ${statusClass}`}>{statusLabel}</span>
          </div>

          {scoreRows.length ? (
            <div className="grid gap-2 sm:grid-cols-2">
              {scoreRows.map(([label, value]) => (
                <div key={label} className="flex items-center justify-between gap-3 rounded-lg border border-app-border bg-app-input px-2 py-1.5">
                  <span>{label}</span>
                  <span className="font-medium text-app-text">{value}</span>
                </div>
              ))}
            </div>
          ) : null}

          <div className="mt-3">
            <p className="mb-1 font-medium text-app-text">Flags</p>
            {flags.length ? (
              <div className="flex flex-wrap gap-1.5">
                {flags.map((flag) => (
                  <span key={flag} className="rounded-full border border-amber-500/25 bg-amber-500/10 px-2 py-0.5 text-amber-200">
                    {flag.replace(/_/g, ' ')}
                  </span>
                ))}
              </div>
            ) : (
              <p>None</p>
            )}
          </div>

          {evaluation.summary ? (
            <div className="mt-3">
              <p className="mb-1 font-medium text-app-text">Summary</p>
              <p>{evaluation.summary}</p>
            </div>
          ) : null}

          {revision ? (
            <div className="mt-3 rounded-lg border border-app-border bg-app-input px-3 py-2">
              <p className="mb-2 font-medium text-app-text">Auto-Revision</p>
              <div className="grid gap-2 sm:grid-cols-2">
                <div className="flex justify-between gap-3">
                  <span>Status</span>
                  <span className="font-medium text-app-text">{revision.auto_revised ? 'Revised' : revision.attempted ? 'Attempted' : 'Not revised'}</span>
                </div>
                {revision.revision_passes !== undefined ? (
                  <div className="flex justify-between gap-3">
                    <span>Passes</span>
                    <span className="font-medium text-app-text">{revision.revision_passes}</span>
                  </div>
                ) : null}
                {formatScore(revision.initial_overall) ? (
                  <div className="flex justify-between gap-3">
                    <span>Initial overall</span>
                    <span className="font-medium text-app-text">{formatScore(revision.initial_overall)}</span>
                  </div>
                ) : null}
                {formatScore(revision.final_overall) ? (
                  <div className="flex justify-between gap-3">
                    <span>Final overall</span>
                    <span className="font-medium text-app-text">{formatScore(revision.final_overall)}</span>
                  </div>
                ) : null}
              </div>
              {revision.reason ? (
                <p className="mt-2">
                  <span className="font-medium text-app-text">Reason:</span> {String(revision.reason).replace(/_/g, ' ')}
                </p>
              ) : null}
              {revision.revision_summary ? <p className="mt-1">{revision.revision_summary}</p> : null}
            </div>
          ) : null}

          {recommendations.length ? (
            <div className="mt-3">
              <p className="mb-1 font-medium text-app-text">Recommendations</p>
              <ul className="ml-4 list-disc space-y-1">
                {recommendations.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  )
}

export default EvaluationBadge
