/**
 * `CallStartedOut.ice_servers` is typed `{[key: string]: unknown}[]` in the generated OpenAPI
 * (the server copies `WEBRTC_ICE_SERVERS`). Narrow it to `RTCIceServer[]`, dropping anything
 * malformed instead of handing it to `RTCPeerConnection` (which would throw).
 */
export function toIceServers(raw: unknown): RTCIceServer[] {
  if (!Array.isArray(raw)) return []
  const out: RTCIceServer[] = []
  for (const item of raw) {
    if (!item || typeof item !== 'object') continue
    const { urls, username, credential } = item as Record<string, unknown>
    const validUrls =
      typeof urls === 'string' || (Array.isArray(urls) && urls.length > 0 && urls.every((u) => typeof u === 'string'))
    if (!validUrls) continue
    const server: RTCIceServer = { urls: urls as string | string[] }
    if (typeof username === 'string') server.username = username
    if (typeof credential === 'string') server.credential = credential
    out.push(server)
  }
  return out
}
