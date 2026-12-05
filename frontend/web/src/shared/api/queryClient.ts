import { QueryClient } from '@tanstack/react-query'
import { isProblemError } from './problem'

export const MAX_RETRIES = 3

/** Retry only problems that say `retryable: true` (CLAUDE.md §5, DESIGN_SYSTEM CpErrorState). */
export function shouldRetry(failureCount: number, error: unknown): boolean {
  return isProblemError(error) && error.retryable && failureCount < MAX_RETRIES
}

export function createQueryClient(): QueryClient {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: shouldRetry, staleTime: 30_000, refetchOnWindowFocus: false },
      mutations: { retry: false },
    },
  })
}
