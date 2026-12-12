import { describe, expect, it } from 'vitest'
import { ProblemError } from '@/shared/api/problem'
import { crews, members, OMAR_ID, workers } from '../test/fixtures'
import { crewPatch } from './patch'
import { describeCrewProblem } from './problems'
import { validateName } from './validators'
import { filterWorkers, selectableWorkers } from './workers'

const crew = crews[0]!

describe('crewPatch (PATCH diff rule)', () => {
  it('is null when nothing changed (whitespace only)', () => {
    expect(
      crewPatch(crew, {
        name: ' Downtown Roads Crew ',
        zoneId: 1,
        departmentId: 1,
      }),
    ).toBeNull()
  })
  it('holds only the changed fields, trimmed, never null', () => {
    expect(crewPatch(crew, { name: 'Downtown Roads', zoneId: 2, departmentId: 1 })).toEqual({
      name: 'Downtown Roads',
      zone_id: 2,
    })
    expect(crewPatch(crew, { name: crew.name, zoneId: null, departmentId: 2 })).toEqual({ department_id: 2 })
  })
})

describe('selectableWorkers (R2)', () => {
  it('keeps active WORKER staff that are not in the crew, sorted by name, without phone numbers', () => {
    const options = selectableWorkers(workers, members)
    expect(options).toEqual([
      { userId: workers[2]!.id, fullName: 'Karim Paving' },
      { userId: workers[1]!.id, fullName: 'Test Worker' },
    ])
    expect(JSON.stringify(options)).not.toMatch(/\+20/)
    expect(options.some((o) => o.userId === OMAR_ID)).toBe(false)
  })
  it('drops other roles even if the API returned them', () => {
    const mixed = [...workers, { ...workers[1]!, id: 'x', role: 'DISPATCHER' as const }]
    expect(selectableWorkers(mixed, []).map((o) => o.userId)).not.toContain('x')
  })
  it('filters by name, case-insensitive', () => {
    const options = selectableWorkers(workers, [])
    expect(filterWorkers(options, ' karim ').map((o) => o.fullName)).toEqual(['Karim Paving'])
    expect(filterWorkers(options, '')).toHaveLength(3)
  })
})

describe('validateName', () => {
  it('requires 1–80 characters after trimming', () => {
    expect(validateName('  ')).toBe('admin.common.errors.required')
    expect(validateName('x'.repeat(81))).toBe('admin.common.errors.nameLength')
    expect(validateName('Zamalek Roads Crew')).toBeNull()
  })
})

describe('describeCrewProblem', () => {
  const problem = (status: number, code: string, extras: Record<string, unknown> = {}) =>
    new ProblemError({
      type: 't',
      title: code,
      status,
      code,
      retryable: status === 503,
      ...extras,
    })

  it('422 field errors go under the field; CREW_INACTIVE is a notice + reload', () => {
    const p = describeCrewProblem(
      problem(422, 'VALIDATION_FAILED', {
        errors: [{ field: 'zone_id', message: 'Unknown zone.' }],
      }),
      ['zone_id'],
    )
    expect(p.fields.zone_id).toEqual({ text: 'Unknown zone.' })
    const inactive = describeCrewProblem(problem(422, 'CREW_INACTIVE'), [])
    expect(inactive.notice).toEqual({ key: 'admin.crews.errors.inactive' })
    expect(inactive.reload).toBe(true)
  })
  it('404 closes + reloads; 503 waits', () => {
    expect(describeCrewProblem(problem(404, 'NOT_FOUND'), []).closeDialog).toBe(true)
    expect(describeCrewProblem(problem(503, 'SERVICE_UNAVAILABLE'), []).unavailable).toBe(true)
  })
})
