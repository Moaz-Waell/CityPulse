import type { TFunction } from 'i18next'
import { ageParts } from '@/entities/ticket'

export { categoryLabel } from '@/entities/ticket'

export function zoneLabel(t: TFunction, zones: readonly { id: number; name: string }[] | undefined, id: number | null): string {
  if (id === null) return t('triage.table.noZone')
  return zones?.find((z) => z.id === id)?.name ?? `#${id}`
}

/** "3 h" (tnum in the table). */
export function ageLabel(t: TFunction, iso: string, now?: Date): string {
  const { unit, n } = ageParts(iso, now)
  return t(`triage.age.${unit}`, { n })
}
