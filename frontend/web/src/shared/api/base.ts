/** API base path. The Vite dev server proxies `/api` to the gateway (localhost:8080). */
export const API_BASE: string = import.meta.env.VITE_API_BASE ?? '/api'

export function apiUrl(path: string, baseUrl: string = API_BASE): string {
  return `${baseUrl.replace(/\/$/, '')}/${path.replace(/^\//, '')}`
}
