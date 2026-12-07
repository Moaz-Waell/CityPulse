/** P3-04 R2: 100 per page, at most 5 pages (500 pins), then "Showing the newest 500 — zoom in". */
export const PAGE_LIMIT = 100
export const MAX_PAGES = 5

export interface Paged<T> {
  items: T[]
  /** More tickets exist past the last loaded page. */
  truncated: boolean
}

/** Follows `next_cursor` until it is null or `maxPages` pages were read. */
export async function fetchAllPages<T>(
  fetchPage: (cursor: string | null) => Promise<{ items: T[]; next_cursor: string | null }>,
  maxPages: number = MAX_PAGES,
): Promise<Paged<T>> {
  const items: T[] = []
  let cursor: string | null = null
  for (let page = 0; page < maxPages; page++) {
    const result = await fetchPage(cursor)
    items.push(...result.items)
    cursor = result.next_cursor
    if (!cursor) return { items, truncated: false }
  }
  return { items, truncated: true }
}
