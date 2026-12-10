import { WarningCircle } from '@phosphor-icons/react'
import { useTranslation } from 'react-i18next'
import type { TriageProblem } from '../model/problems'

/** Inline problem text inside a dialog: plain language, never raw JSON (R8). */
export function ProblemNotice({ problem, waitSeconds }: { problem: TriageProblem | null; waitSeconds: number }) {
  const { t } = useTranslation()
  if (!problem) return null
  const text = problem.key ? t(problem.key, { seconds: waitSeconds }) : problem.text
  return (
    <p role="alert" data-testid="triage-problem" className="flex items-start gap-2 text-body text-danger">
      <WarningCircle size={16} className="mt-0.5 shrink-0" aria-hidden />
      <span>{text}</span>
    </p>
  )
}
