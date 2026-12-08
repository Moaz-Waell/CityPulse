/**
 * WebSocket URL for a gateway path such as `/ws/emergency/console`. `VITE_WS_BASE` (e.g.
 * `ws://localhost:8080`) wins; otherwise the page's own host, so the Vite proxy (dev) and the
 * gateway (built console) both work. Never carries a token (D6-5).
 */
export function wsUrl(path: string, base: string | undefined = import.meta.env.VITE_WS_BASE, loc: Location = window.location): string {
  const suffix = path.startsWith('/') ? path : `/${path}`
  if (base) return `${base.replace(/\/$/, '')}${suffix}`
  const scheme = loc.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${scheme}//${loc.host}${suffix}`
}
