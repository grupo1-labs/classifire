import { describe, expect, it, vi } from 'vitest'

import type { Analysis } from '@/api/types'
import { makeAnalysis } from '@/viewer/fixtures'

import { POLL_MS, STALL_MS, type Fetch, followAnalysis, loadAnalysis } from './source'

function respond(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'content-type': 'application/json' } })
}

/** Una API de prueba que da estas respuestas en orden (la última se repite) y un reloj que avanza 1 s
 *  con cada consulta. Un número es un error HTTP. */
function server(...replies: (Analysis | number)[]) {
  let clock = 0
  let calls = 0
  const fetchFn: Fetch = async () => {
    clock += 1000
    const reply = replies[Math.min(calls++, replies.length - 1)]
    return typeof reply === 'number' ? respond({}, reply) : respond(reply)
  }
  return { fetchFn, now: () => clock, calls: () => calls }
}

const pending = makeAnalysis([], [{ name: 'registration', status: 'pending', reason: null }])
const done = makeAnalysis([], [{ name: 'registration', status: 'done', reason: null, seconds: 4.2 }])

describe('fuente de datos', () => {
  it('carga igual un análisis de la API que uno estático', async () => {
    const analysis = makeAnalysis()
    const fetchFn = vi.fn(async () => respond(analysis))
    expect(await loadAnalysis('/api/analyses/abc/analysis.json', fetchFn)).toEqual(analysis)
    expect(await loadAnalysis('/results/24jul/analysis.json', fetchFn)).toEqual(analysis)
  })

  it('da un error claro si no existe', async () => {
    await expect(loadAnalysis('/x', async () => respond({}, 404))).rejects.toThrow('404')
    await expect(followAnalysis('/x', () => {}, server(404))).rejects.toThrow('404')
  })

  it('vuelve a pedirlo mientras haya extras pendientes, y avisa solo cuando cambia', async () => {
    const api = server(pending, pending, done)
    const updates: string[] = []
    await followAnalysis('/a', (a) => updates.push(a.extras[0]?.status ?? ''), { ...api, intervalMs: 1 })
    expect(updates).toEqual(['pending', 'done'])
    expect(api.calls()).toBe(3)
  })

  it('sin extras pendientes lo pide una sola vez', async () => {
    const api = server(makeAnalysis())
    await followAnalysis('/a', () => {}, { ...api, intervalMs: 1 })
    expect(api.calls()).toBe(1)
  })

  it('consulta cada segundo y deja de esperar tras 60 s sin cambios', () => {
    expect(POLL_MS).toBe(1000)
    expect(STALL_MS).toBe(60_000)
  })

  it('tras el plazo sin cambios se para y avisa de que no hay respuesta', async () => {
    const api = server(pending)
    const stalled: boolean[] = []
    await followAnalysis('/a', (_, s) => stalled.push(s), { ...api, intervalMs: 1, stallMs: 3000 })
    expect(stalled).toEqual([false, true])
    expect(api.calls()).toBe(4)
  })

  it('cada cambio vuelve a dar todo el plazo', async () => {
    const both = makeAnalysis([], [
      { name: 'registration', status: 'pending', reason: null },
      { name: 'map_images', status: 'pending', reason: null },
    ])
    const one = makeAnalysis([], [
      { name: 'registration', status: 'done', reason: null, seconds: 4.2 },
      { name: 'map_images', status: 'pending', reason: null },
    ])
    const api = server(both, both, one)
    const stalled: boolean[] = []
    await followAnalysis('/a', (_, s) => stalled.push(s), { ...api, intervalMs: 1, stallMs: 3000 })
    expect(stalled).toEqual([false, false, true])
    expect(api.calls()).toBe(6)
  })

  it('una consulta que falla no quita lo que ya se ve', async () => {
    const api = server(pending, 502, done)
    const updates: string[] = []
    await followAnalysis('/a', (a) => updates.push(a.extras[0]?.status ?? ''), { ...api, intervalMs: 1 })
    expect(updates).toEqual(['pending', 'done'])
  })
})

describe('con el ETag del análisis', () => {
  /** Una API que da su ETag y responde 304 sin cuerpo si no ha cambiado. `versions`: lo que sirve en cada consulta,
   *  con su ETag (la última se repite). Cuenta las veces que se lee un cuerpo. */
  function withEtag(...versions: [string, Analysis][]) {
    let calls = 0
    const asked: (string | null)[] = []
    let parsed = 0
    const fetchFn: Fetch = async (_url, init) => {
      const [etag, analysis] = versions[Math.min(calls++, versions.length - 1)]!
      const sent = new Headers(init?.headers).get('If-None-Match')
      asked.push(sent)
      if (sent === etag) return new Response(null, { status: 304, headers: { ETag: etag } })
      const response = respond(analysis)
      response.headers.set('ETag', etag)
      const json = response.json.bind(response)
      response.json = async () => {
        parsed += 1
        return json()
      }
      return response
    }
    return { fetchFn, asked: () => asked, parsed: () => parsed }
  }

  it('sin cambios (304) no vuelve a leer el análisis, y el cambio llega igual', async () => {
    const api = withEtag(['"a"', pending], ['"a"', pending], ['"a"', pending], ['"b"', done])
    const updates: string[] = []
    await followAnalysis('/a', (a) => updates.push(a.extras[0]?.status ?? ''), { fetchFn: api.fetchFn, intervalMs: 1 })
    expect(updates).toEqual(['pending', 'done'])
    expect(api.asked()).toEqual([null, '"a"', '"a"', '"a"'])
    expect(api.parsed()).toBe(2)
  })

  it('un servidor que no hace caso del ETag y devuelve lo mismo no avisa dos veces', async () => {
    let calls = 0
    const fetchFn: Fetch = async () => {
      const response = respond(calls++ < 2 ? pending : done)
      response.headers.set('ETag', calls <= 2 ? '"a"' : '"b"')
      return response
    }
    const updates: string[] = []
    await followAnalysis('/a', (a) => updates.push(a.extras[0]?.status ?? ''), { fetchFn, intervalMs: 1 })
    expect(updates).toEqual(['pending', 'done'])
  })
})
