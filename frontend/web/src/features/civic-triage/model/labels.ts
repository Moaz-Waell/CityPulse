import type { TFunction } from 'i18next'
import { ageParts, categoryLabelKey } from '@/entities/ticket'

interface CategoryLike {
  id: number
  code: string
  name: string
}

/** Category name by `code` (R4): `civic.categories.<CODE>`, else the API `name`, else `#id`. */
export function categoryLabel(t: TFunction, categories: readonly CategoryLike[] | undefined, id: number): string {
  const category = categories?.find((c) => c.id === id)
  if (!category) return `#${id}`
  const key = categoryLabelKey(category.code)
  return key ? t(key) : category.name
}

export function zoneLabel(t: TFunction, zones: readonly { id: number; name: string }[] | undefined, id: number | null): string {
  if (id === null) return t('triage.table.noZone')
  return zones?.find((z) => z.id === id)?.name ?? `#${id}`
}

/** "3 h" (tnum in the table). */
export function ageLabel(t: TFunction, iso: string, now?: Date): string {
  const { unit, n } = ageParts(iso, now)
  return t(`triage.age.${unit}`, { n })
}
