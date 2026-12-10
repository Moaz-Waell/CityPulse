/** Manager dispute notice (architecture §20.6, D-M3-31): poll interval, page size, count cap. */
export const BADGE_REFETCH_MS = 30_000
export const BADGE_LIMIT = 100
export const BADGE_CAP = 99

/** Text on the nav badge: nothing for 0, `99+` above the cap. */
export function badgeText(count: number): string | null {
  if (count <= 0) return null
  return count > BADGE_CAP ? `${BADGE_CAP}+` : String(count)
}

/**
 * Ids not seen before, in list order (newest first), and marks them seen. The first call (`seen`
 * still null) only records the ids: disputes open before the console loaded never toast.
 */
export function takeNewDisputes<T extends { id: string }>(
  seen: { current: Set<string> | null },
  items: readonly T[],
): T[] {
  if (seen.current === null) {
    seen.current = new Set(items.map((i) => i.id))
    return []
  }
  const known = seen.current
  const fresh = items.filter((i) => !known.has(i.id))
  for (const i of fresh) known.add(i.id)
  return fresh
}
