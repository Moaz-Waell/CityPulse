import { setWorkerUrl } from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'

/**
 * MapLibre v6 locates its worker with `new URL('./maplibre-gl-worker.mjs', import.meta.url)`,
 * which breaks under Vite's dependency pre-bundling (dev) and is not emitted by the build.
 * Let Vite bundle the worker (`?worker&url`, ES module) and hand its URL to MapLibre once.
 */
setWorkerUrl(workerUrl)
