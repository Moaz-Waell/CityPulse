import type { FullConfig, FullResult, Reporter, Suite, TestCase, TestResult } from '@playwright/test/reporter'
import { execFileSync } from 'node:child_process'
import { mkdirSync, readdirSync, writeFileSync } from 'node:fs'
import { basename, join } from 'node:path'
import { BASE_URL, EVIDENCE_DIR, REPO } from './env.ts'
import { loginLedger, peak } from './loginBudget.ts'

/**
 * One small JSON file per *full* run in docs/m3/qa/web-e2e/, failed runs included. Only titles,
 * outcomes, durations and measured numbers: Playwright's own JSON carries error texts and request
 * data, which do not belong in a public repository.
 */
export default class EvidenceReporter implements Reporter {
  private root: Suite | null = null
  private readonly results = new Map<TestCase, TestResult>()
  private testDir = ''
  private startedAt = new Date()

  onBegin(config: FullConfig, suite: Suite): void {
    this.root = suite
    this.testDir = config.projects[0]!.testDir
    this.startedAt = new Date()
  }

  onTestEnd(test: TestCase, result: TestResult): void {
    this.results.set(test, result)
  }

  onEnd(result: FullResult): void {
    const tests = this.root?.allTests() ?? []
    const run = process.env.CP_E2E_RUN_ID
    const files = new Set(tests.map((t) => basename(t.location.file)))
    const all = readdirSync(this.testDir).filter((f) => f.endsWith('.spec.ts'))
    if (!run || files.size !== all.length) return // a partial run is not evidence

    const logins = loginLedger().filter((e) => e.run === run)
    const times = logins.map((e) => e.at)
    const byKind: Record<string, number> = {}
    for (const { kind } of logins) byKind[kind] = (byKind[kind] ?? 0) + 1
    const annotations = tests.flatMap((t) => this.results.get(t)?.annotations ?? [])

    const evidence = {
      run,
      commit: execFileSync('git', ['rev-parse', '--short', 'HEAD'], { cwd: REPO, encoding: 'utf8' }).trim(),
      base_url: BASE_URL,
      status: result.status,
      duration_s: Math.round((Date.now() - this.startedAt.getTime()) / 100) / 10,
      tests: tests.map((t) => ({
        spec: basename(t.location.file),
        title: t.title,
        outcome: this.results.get(t)?.status ?? 'not run',
        duration_s: Math.round((this.results.get(t)?.duration ?? 0) / 100) / 10,
      })),
      measured: annotations.filter((a) => a.type === 'measure').map((a) => JSON.parse(a.description ?? '{}') as unknown),
      openfreemap_errors: annotations.filter((a) => a.type === 'openfreemap').map((a) => a.description),
      logins: { total: logins.length, peak_10s: peak(times, 10_000), peak_60s: peak(times, 60_000), by_kind: byKind },
    }
    mkdirSync(EVIDENCE_DIR, { recursive: true })
    const file = join(EVIDENCE_DIR, `web-e2e-${run}.json`)
    writeFileSync(file, `${JSON.stringify(evidence, null, 2)}\n`)
    console.log(`evidence: ${file}`)
  }

  printsToStdio(): boolean {
    return false
  }
}
