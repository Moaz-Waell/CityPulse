/**
 * MapLibre paint properties cannot read CSS variables, so layer colours are resolved from the
 * design tokens at runtime. Never hard-code hex in layer definitions.
 */
export function resolveTokenColor(token: string, element: Element = document.documentElement): string {
  return getComputedStyle(element).getPropertyValue(token).trim()
}

/** CpMapPin colours by civic status group (DESIGN_SYSTEM §6). */
export const CIVIC_PIN_TOKENS = {
  open: '--cp-blue-600',
  inWork: '--cp-amber-500',
  fixed: '--cp-green-600',
  disputed: '--cp-orange-600',
  closed: '--cp-ink-400',
} as const
export type CivicPinGroup = keyof typeof CIVIC_PIN_TOKENS

/** Heatmap ramp (DESIGN_SYSTEM §7) — amber/brown, deliberately not red. */
export const HEATMAP_RAMP_TOKENS = ['--cp-heat-0', '--cp-heat-1', '--cp-heat-2', '--cp-heat-3', '--cp-heat-4'] as const

export const LAYER_IDS = {
  civicTickets: 'civic-tickets',
  emergencyAlerts: 'emergency-alerts',
  heatmap: 'civic-heatmap',
} as const

export function resolvePinColors(element?: Element): Record<CivicPinGroup, string> {
  const out = {} as Record<CivicPinGroup, string>
  for (const [group, token] of Object.entries(CIVIC_PIN_TOKENS) as [CivicPinGroup, string][]) {
    out[group] = resolveTokenColor(token, element)
  }
  return out
}
