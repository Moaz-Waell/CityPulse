/**
 * Ratings — SAD Table 3.16 `ratings` (FR-11): two axes, 1–5 each, optional comment.
 * Field names follow POST /tickets/{id}/confirmation (SAD Table 4.4). */

export const RATING_MIN = 1
export const RATING_MAX = 5
export type RatingValue = 1 | 2 | 3 | 4 | 5

export interface Rating {
  speed_rating: RatingValue
  quality_rating: RatingValue
  comment?: string
}

export function isRatingValue(value: unknown): value is RatingValue {
  return Number.isInteger(value) && (value as number) >= RATING_MIN && (value as number) <= RATING_MAX
}

/** Average of a list of ratings on one axis, or null when there are none. */
export function averageRating(values: readonly number[]): number | null {
  if (values.length === 0) return null
  return values.reduce((sum, v) => sum + v, 0) / values.length
}
