/**
 * Query key factory. Keys start with the owning service so invalidation can target one service.
 * Features add their keys here (one line each) to avoid ad-hoc string arrays.
 */
type Filters = Readonly<Record<string, string | number | boolean | undefined>>

export const queryKeys = {
  civic: {
    all: ['civic'] as const,
    tickets: (filters: Filters = {}) => ['civic', 'tickets', filters] as const,
    ticket: (id: string) => ['civic', 'ticket', id] as const,
    categories: () => ['civic', 'categories'] as const,
    zones: () => ['civic', 'zones'] as const,
    departments: () => ['civic', 'departments'] as const,
    disputes: (filters: Filters = {}) => ['civic', 'disputes', filters] as const,
    crews: () => ['civic', 'crews'] as const,
    analytics: (report: string, filters: Filters = {}) => ['civic', 'analytics', report, filters] as const,
  },
  emergency: {
    all: ['emergency'] as const,
    active: () => ['emergency', 'active'] as const,
    alert: (id: string) => ['emergency', 'alert', id] as const,
    history: (filters: Filters = {}) => ['emergency', 'history', filters] as const,
  },
  identity: {
    all: ['identity'] as const,
    me: () => ['identity', 'me'] as const,
    staff: (filters: Filters = {}) => ['identity', 'staff', filters] as const,
  },
} as const
