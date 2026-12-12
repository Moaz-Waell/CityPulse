import { describe, expect, it } from 'vitest'
import { heatLayers } from './heatLayers'

const RAMP = ['a', 'b', 'c', 'd', 'e'] as const

/** Stops of a MapLibre `interpolate` expression: inputs at 3, 5, 7 … must strictly ascend. */
function inputs(expr: unknown): number[] {
  const e = expr as unknown[]
  return e.slice(3).filter((_, i) => i % 2 === 0) as number[]
}

describe('heatLayers (R3)', () => {
  it.each([0, 1, 2, 24])('every interpolate has strictly ascending inputs (max open_count %i)', (max) => {
    const { heat, cells } = heatLayers(RAMP, max, 'white')
    const exprs = [
      heat.paint!['heatmap-weight'],
      heat.paint!['heatmap-color'],
      heat.paint!['heatmap-radius'],
      heat.paint!['heatmap-opacity'],
      cells.paint!['circle-radius'],
      cells.paint!['circle-color'],
      cells.paint!['circle-opacity'],
    ]
    for (const expr of exprs) {
      const xs = inputs(expr)
      for (let i = 1; i < xs.length; i++) expect(xs[i]).toBeGreaterThan(xs[i - 1]!)
    }
  })

  it('ramp exactly the five heat colours after a transparent 0 stop; circles start at heat-1', () => {
    const { heat, cells } = heatLayers(RAMP, 5, 'white')
    expect(heat.paint!['heatmap-color']).toEqual(['interpolate', ['linear'], ['heatmap-density'], 0, 'rgba(0,0,0,0)', 0.2, 'a', 0.4, 'b', 0.6, 'c', 0.8, 'd', 1, 'e'])
    expect(cells.paint!['circle-color']).toEqual(['interpolate', ['linear'], ['get', 'open_count'], 1, 'b', 5, 'e'])
  })
})
