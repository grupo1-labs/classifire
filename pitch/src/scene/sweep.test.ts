import { describe, expect, it } from 'vitest'
import { ACROSS, SWATH_WIDTH, TRACK } from './orbit'
import { SMOKE_BOX } from './smokeVolume'
import { createSweep, smokeGone } from './sweep'

const CORNERS = [SMOKE_BOX.min.x, SMOKE_BOX.max.x].flatMap((x) => [SMOKE_BOX.min.y, SMOKE_BOX.max.y].map((y) => ({ x, y })))

describe('smokeGone', () => {
  it('quita el humo solo cuando la línea ha pasado toda su caja y lo ya visto se ve del todo', () => {
    const sweep = createSweep()
    const farthest = Math.max(...CORNERS.map((c) => c.x * TRACK.x + c.y * TRACK.y))
    sweep.uScan.value.z = farthest + 50
    sweep.uScan.value.w = 1
    expect(smokeGone(sweep)).toBe(true)
    sweep.uScan.value.w = 0.5
    expect(smokeGone(sweep)).toBe(false)
    sweep.uScan.value.w = 1
    sweep.uScan.value.z = farthest - 50
    expect(smokeGone(sweep)).toBe(false)
  })

  it('toda la caja del humo cabe en la franja de 290 km: si no, quedaría humo que el satélite no ha visto', () => {
    for (const c of CORNERS) expect(Math.abs(c.x * ACROSS.x + c.y * ACROSS.y)).toBeLessThan(SWATH_WIDTH / 2)
  })
})
