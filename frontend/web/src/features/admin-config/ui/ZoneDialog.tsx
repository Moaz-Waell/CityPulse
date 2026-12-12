import { Info } from '@phosphor-icons/react'
import { useCallback, useId, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CpButton, CpDialog, CpPolygonEditor, type PasteParse, type PolygonEditorValue, toast } from '@/shared/design-system'
import type { Zone } from '../api/adminConfigApi'
import { useConfigInvalidation, useZoneMutations } from '../api/queries'
import { parsePastedGeoJson, type PasteError } from '../model/geojson'
import { zonePatch } from '../model/patch'
import { boundaryFromVertices, checkPolygon, type PolygonIssue, ringToVertices } from '../model/polygon'
import { validateName } from '../model/validators'
import { Notice, TextField } from './FormBits'
import { useConfigProblem } from './useConfigProblem'

const FIELDS = ['name', 'boundary'] as const

const ISSUE_KEYS: Record<PolygonIssue, string> = {
  TOO_FEW: 'admin.zones.errors.tooFew',
  TOO_MANY: 'admin.zones.errors.tooMany',
  OUT_OF_RANGE: 'admin.zones.errors.outOfRange',
  CROSSING: 'admin.zones.errors.crossing',
  NO_AREA: 'admin.zones.errors.noArea',
}
const PASTE_KEYS: Record<PasteError, string> = {
  BAD_JSON: 'admin.zones.errors.pasteBadJson',
  NOT_POLYGON: 'admin.zones.errors.pasteNotPolygon',
  HOLES: 'admin.zones.errors.pasteHoles',
  BAD_POSITIONS: 'admin.zones.errors.pasteBadPositions',
}

/**
 * R4: name + `CpPolygonEditor`. The shape is checked on the client with the §21.1 rules and the
 * self-crossing check before anything is sent; the body carries one closed ring, 6 decimals.
 */
export function ZoneDialog({ zone, onClose }: { zone: Zone | null; onClose: () => void }) {
  const { t } = useTranslation()
  const formId = useId()
  const editing = zone !== null
  const [name, setName] = useState(zone?.name ?? '')
  const [shape, setShape] = useState<PolygonEditorValue>(() => {
    const vertices = zone ? ringToVertices(zone.boundary.coordinates[0] ?? []) : []
    return { vertices, closed: vertices.length >= 3 }
  })
  const [submitted, setSubmitted] = useState(false)
  const { create, update } = useZoneMutations()
  const reload = useConfigInvalidation().zones
  const close = useCallback(() => onClose(), [onClose])
  const problem = useConfigProblem(FIELDS, close, reload)
  const pending = create.isPending || update.isPending

  const issue = useMemo(() => checkPolygon(shape.vertices), [shape.vertices])
  // The crossing warning shows as soon as the shape is closed (R4); the other rules on submit.
  const crossing = shape.closed && issue === 'CROSSING'
  const shapeKey = crossing
    ? ISSUE_KEYS.CROSSING
    : submitted && !shape.closed
      ? 'admin.zones.errors.notClosed'
      : submitted && issue
        ? ISSUE_KEYS[issue]
        : null
  const serverShape = problem.field('boundary')
  const shapeMessage = shapeKey ? t(shapeKey) : serverShape ? ('key' in serverShape ? t(serverShape.key) : serverShape.text) : null
  const nameError = submitted ? validateName(name) : null
  const invalid = validateName(name) !== null || !shape.closed || issue !== null
  const patch = editing && !invalid ? zonePatch(zone, { name, vertices: shape.vertices }) : null
  const unchanged = editing && !invalid && patch === null

  const parsePaste = useCallback(
    (text: string): PasteParse => {
      const r = parsePastedGeoJson(text)
      return r.ok ? { vertices: r.vertices } : { error: t(PASTE_KEYS[r.error]) }
    },
    [t],
  )

  const submit = () => {
    setSubmitted(true)
    if (invalid) return
    problem.clear()
    const done = (title: string) => {
      problem.onSuccess()
      onClose()
      toast({ tone: 'success', title })
    }
    if (editing) {
      if (!patch) return
      update.mutate({ id: zone.id, body: patch }, { onSuccess: () => done(t('admin.common.saved')), onError: problem.onError })
      return
    }
    const body = { name: name.trim(), boundary: boundaryFromVertices(shape.vertices) }
    create.mutate(body, { onSuccess: () => done(t('admin.zones.added', { name: body.name })), onError: problem.onError })
  }

  return (
    <CpDialog
      open
      onOpenChange={(o) => (o ? undefined : onClose())}
      title={editing ? t('admin.zones.editTitle', { name: zone.name }) : t('admin.zones.createTitle')}
      // `!`: CpDialog's own `max-w-dialog` comes later in the generated CSS and would win.
      className="max-w-3xl!"
      footer={
        <>
          <CpButton variant="secondary" onClick={onClose}>
            {t('common.cancel')}
          </CpButton>
          <CpButton
            type="submit"
            form={formId}
            data-testid="zone-submit"
            loading={pending}
            disabled={problem.waitSeconds > 0 || unchanged}
          >
            {problem.waitSeconds > 0
              ? t('admin.common.wait', { seconds: problem.waitSeconds })
              : t(editing ? 'admin.common.save' : 'admin.common.create')}
          </CpButton>
        </>
      }
    >
      <form
        id={formId}
        noValidate
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          submit()
        }}
      >
        <TextField
          id={`${formId}-name`}
          label={t('admin.common.name')}
          maxLength={120}
          value={name}
          onChange={(e) => {
            setName(e.target.value)
            problem.clearField('name')
          }}
          error={nameError ? { key: nameError } : problem.field('name')}
        />
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-1 text-label text-text">{t('admin.zones.boundary')}</legend>
          {editing ? (
            <p className="flex items-center gap-2 text-caption text-text-muted" data-testid="zone-keep-note">
              <Info size={14} aria-hidden />
              {t('admin.zones.keepZoneNote')}
            </p>
          ) : null}
          <CpPolygonEditor
            value={shape}
            onChange={(next) => {
              setShape(next)
              problem.clearField('boundary')
            }}
            crossing={crossing}
            message={shapeMessage}
            parsePaste={parsePaste}
          />
        </fieldset>
        <Notice message={problem.notice} />
      </form>
    </CpDialog>
  )
}
