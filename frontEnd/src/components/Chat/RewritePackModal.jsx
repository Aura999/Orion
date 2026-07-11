import { useMemo, useState } from 'react'
import { generateRewritePack } from '../../services/api'

const TARGETS = [
  { id: 'devto', label: 'DEV.to' },
  { id: 'linkedin', label: 'LinkedIn' },
  { id: 'twitter_thread', label: 'X Thread' },
  { id: 'newsletter', label: 'Newsletter' },
  { id: 'seo', label: 'SEO' }
]

const TONES = [
  { id: 'professional', label: 'Professional' },
  { id: 'consulting-style', label: 'Consulting-style' },
  { id: 'casual', label: 'Casual' },
  { id: 'executive', label: 'Executive' }
]

const copyText = async (value) => {
  await navigator.clipboard.writeText(value || '')
}

const asText = (target, output) => {
  if (!output) return ''
  if (target === 'devto') {
    return [`# ${output.title || ''}`, output.description || '', output.content_markdown || '', (output.tags || []).join(', ')]
      .filter(Boolean)
      .join('\n\n')
  }
  if (target === 'linkedin') {
    return [output.hook, output.post, output.cta, (output.hashtags || []).join(' ')].filter(Boolean).join('\n\n')
  }
  if (target === 'twitter_thread') return (output.tweets || []).join('\n\n')
  if (target === 'newsletter') return [output.subject, output.preview_text, output.body, output.cta].filter(Boolean).join('\n\n')
  if (target === 'seo') {
    return [
      `SEO title: ${output.seo_title || ''}`,
      `Meta description: ${output.meta_description || ''}`,
      `Slug: ${output.slug || ''}`,
      `Keywords: ${(output.keywords || []).join(', ')}`
    ].join('\n')
  }
  return JSON.stringify(output, null, 2)
}

function RewritePackModal({ message, publishingEnabled, onClose, onUseDevtoDraft }) {
  const [selectedTargets, setSelectedTargets] = useState(() => Object.fromEntries(TARGETS.map((target) => [target.id, true])))
  const [tone, setTone] = useState('professional')
  const [outputs, setOutputs] = useState(null)
  const [activeTarget, setActiveTarget] = useState('devto')
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState('')

  const targets = useMemo(
    () => TARGETS.filter((target) => selectedTargets[target.id]).map((target) => target.id),
    [selectedTargets]
  )

  const handleGenerate = async () => {
    setLoading(true)
    setError('')
    setCopied('')
    try {
      const result = await generateRewritePack({
        conversation_id: message.backendConversationId || message.conversationId || null,
        message_id: message.backendMessageId || message.id || null,
        source_content: message.content || '',
        targets,
        tone,
        preserve_claims: true
      })
      setOutputs(result.outputs || {})
      setActiveTarget(targets[0] || 'devto')
    } catch (err) {
      setError(err?.message || 'Could not generate rewrite pack.')
    } finally {
      setLoading(false)
    }
  }

  const handleCopy = async (target) => {
    await copyText(asText(target, outputs?.[target]))
    setCopied(target)
  }

  const renderOutput = (target) => {
    const output = outputs?.[target]
    if (!output) return <p className="text-sm text-app-muted">No output generated for this target.</p>

    if (target === 'devto') {
      return (
        <div className="space-y-3">
          <div className="rounded-lg border border-app-border bg-app-input p-3">
            <p className="text-xs uppercase tracking-wide text-app-muted">Title</p>
            <p className="mt-1 text-sm font-medium text-app-text">{output.title}</p>
          </div>
          {output.description ? (
            <div className="rounded-lg border border-app-border bg-app-input p-3">
              <p className="text-xs uppercase tracking-wide text-app-muted">Description</p>
              <p className="mt-1 text-sm text-app-text">{output.description}</p>
            </div>
          ) : null}
          <div className="rounded-lg border border-app-border bg-app-input p-3">
            <p className="text-xs uppercase tracking-wide text-app-muted">Tags</p>
            <p className="mt-1 text-sm text-app-text">{(output.tags || []).join(', ') || 'none'}</p>
          </div>
          <textarea
            className="min-h-[280px] w-full rounded-lg border border-app-border bg-app-input px-3 py-2 font-mono text-xs leading-5 text-app-text"
            value={output.content_markdown || ''}
            readOnly
          />
          <div className="flex flex-wrap gap-2">
            <button type="button" className="rounded-full border border-app-border px-3 py-1.5 text-xs text-app-muted hover:text-app-text" onClick={() => handleCopy(target)}>
              {copied === target ? 'Copied' : 'Copy Article'}
            </button>
            {publishingEnabled ? (
              <button
                type="button"
                className="rounded-full border border-app-accent/60 bg-app-accent/15 px-3 py-1.5 text-xs font-medium text-app-text hover:bg-app-accent/20"
                onClick={() => onUseDevtoDraft?.(output)}
              >
                Use in Publish
              </button>
            ) : null}
          </div>
        </div>
      )
    }

    return (
      <div className="space-y-3">
        <textarea
          className="min-h-[280px] w-full rounded-lg border border-app-border bg-app-input px-3 py-2 font-mono text-xs leading-5 text-app-text"
          value={asText(target, output)}
          readOnly
        />
        <button type="button" className="rounded-full border border-app-border px-3 py-1.5 text-xs text-app-muted hover:text-app-text" onClick={() => handleCopy(target)}>
          {copied === target ? 'Copied' : 'Copy'}
        </button>
      </div>
    )
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 px-4 py-6 backdrop-blur-sm">
      <div className="max-h-full w-full max-w-4xl overflow-y-auto rounded-2xl border border-app-border bg-app-sidebar shadow-panel">
        <div className="border-b border-app-border px-5 py-4">
          <h2 className="font-display text-lg font-semibold text-app-text">Rewrite Pack</h2>
          <p className="mt-1 text-xs text-app-muted">Repurpose this answer into platform-ready drafts. Review before publishing.</p>
        </div>

        <div className="space-y-4 px-5 py-4">
          <div className="grid gap-4 md:grid-cols-[1.2fr_0.8fr]">
            <div>
              <p className="mb-2 text-xs font-medium uppercase tracking-wide text-app-muted">Targets</p>
              <div className="flex flex-wrap gap-2">
                {TARGETS.map((target) => (
                  <label key={target.id} className="flex items-center gap-2 rounded-full border border-app-border bg-black/20 px-3 py-1.5 text-xs text-app-text">
                    <input
                      type="checkbox"
                      checked={selectedTargets[target.id]}
                      onChange={(event) => setSelectedTargets((current) => ({ ...current, [target.id]: event.target.checked }))}
                    />
                    {target.label}
                  </label>
                ))}
              </div>
            </div>
            <div>
              <label className="mb-2 block text-xs font-medium uppercase tracking-wide text-app-muted">Tone</label>
              <select
                className="w-full rounded-lg border border-app-border bg-app-input px-3 py-2 text-sm text-app-text outline-none focus:border-app-accent"
                value={tone}
                onChange={(event) => setTone(event.target.value)}
              >
                {TONES.map((item) => (
                  <option key={item.id} value={item.id}>{item.label}</option>
                ))}
              </select>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-app-border pt-4">
            <p className="text-xs text-app-muted">Uses the source answer as the factual basis. No external publishing happens here.</p>
            <button
              type="button"
              className="rounded-full border border-app-accent/60 bg-app-accent/15 px-3 py-1.5 text-sm font-medium text-app-text hover:bg-app-accent/20 disabled:cursor-wait disabled:opacity-60"
              disabled={loading || targets.length === 0}
              onClick={handleGenerate}
            >
              {loading ? 'Generating...' : 'Generate Pack'}
            </button>
          </div>

          {error ? <p className="rounded-lg border border-red-500/30 bg-red-500/10 px-3 py-2 text-xs text-red-200">{error}</p> : null}

          {outputs ? (
            <div className="border-t border-app-border pt-4">
              <div className="mb-3 flex flex-wrap gap-2">
                {Object.keys(outputs).map((target) => (
                  <button
                    key={target}
                    type="button"
                    className={`rounded-full border px-3 py-1.5 text-xs transition ${
                      activeTarget === target
                        ? 'border-app-accent/60 bg-app-accent/15 text-app-text'
                        : 'border-app-border bg-black/20 text-app-muted hover:text-app-text'
                    }`}
                    onClick={() => setActiveTarget(target)}
                  >
                    {TARGETS.find((item) => item.id === target)?.label || target}
                  </button>
                ))}
              </div>
              {renderOutput(activeTarget)}
            </div>
          ) : null}

          <div className="flex justify-end border-t border-app-border pt-4">
            <button type="button" className="rounded-full border border-app-border px-3 py-1.5 text-sm text-app-muted transition hover:border-app-accent/40 hover:text-app-text" onClick={onClose}>
              Close
            </button>
          </div>
        </div>
      </div>
    </div>
  )
}

export default RewritePackModal
