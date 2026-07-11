import { useEffect, useState } from 'react'
import Loader from '../UI/Loader'

const stages = [
  'Routing request...',
  'Researching sources...',
  'Planning content...',
  'Writing sections...',
  'Finalizing output...'
]

function TypingIndicator({ isStreaming }) {
  const [stageIndex, setStageIndex] = useState(0)

  useEffect(() => {
    if (!isStreaming) return
    const timer = setInterval(() => {
      setStageIndex((prev) => (prev + 1) % stages.length)
    }, 1800)
    return () => clearInterval(timer)
  }, [isStreaming])

  return (
    <div className="flex items-center gap-3 text-xs text-app-muted">
      <Loader />
      <span>{stages[stageIndex]}</span>
    </div>
  )
}

export default TypingIndicator
