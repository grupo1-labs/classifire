import type { Fetch } from '@/data/source'

import type { Propagation, Roads, Timeline, Wind } from './types'

/** Las capas precalculadas de un par; null las que no tiene. */
export interface PrecomputedLayers {
  roads: Roads | null
  wind: Wind | null
  propagation: Propagation | null
  timeline: Timeline | null
}

/** Dónde sirve la web cada capa precalculada de un par (`public/capas/<slug>/`), en directo y en la web estática. */
export function precomputedLayerUrls(slug: string): Record<keyof PrecomputedLayers, string> {
  const base = `${import.meta.env.BASE_URL}capas/${slug}/`
  return {
    roads: `${base}carreteras.json`,
    wind: `${base}viento.json`,
    propagation: `${base}propagacion.json`,
    timeline: `${base}tiempo/tiempo.json`,
  }
}

/** Lo que da `read` con el JSON de `url`, o null: el par no tiene esa capa. Ni el 404, ni la página de la web que el
 *  servidor de desarrollo da por lo que no existe, ni la red caída, ni un archivo de otra forma rompen la web: la capa
 *  no sale. */
async function loadJson<T>(url: string, fetchFn: Fetch, read: (body: Partial<T>) => T | null): Promise<T | null> {
  try {
    const response = await fetchFn(url, { cache: 'no-cache' })
    if (!response.ok) return null
    const body = (await response.json()) as Partial<T> | null
    return body !== null && typeof body === 'object' ? read(body) : null
  } catch {
    return null
  }
}

/** Las imágenes que el JSON de `url` nombra a su lado, con su ruta desde la web. */
function nextTo<K extends string>(url: string, images: Record<K, string>): Record<K, string> {
  const folder = url.slice(0, url.lastIndexOf('/') + 1)
  return Object.fromEntries(Object.entries<string>(images).map(([key, name]) => [key, `${folder}${name}`])) as Record<
    K,
    string
  >
}

export function loadRoads(url: string, fetchFn: Fetch = fetch): Promise<Roads | null> {
  return loadJson<Roads>(url, fetchFn, (body) => (Array.isArray(body.roads) ? (body as Roads) : null))
}

export function loadWind(url: string, fetchFn: Fetch = fetch): Promise<Wind | null> {
  return loadJson<Wind>(url, fetchFn, (body) =>
    Array.isArray(body.lats) && body.suelo !== undefined ? (body as Wind) : null,
  )
}

export function loadPropagation(url: string, fetchFn: Fetch = fetch): Promise<Propagation | null> {
  return loadJson<Propagation>(url, fetchFn, (body) => {
    const p = body as Propagation
    return Array.isArray(p.settlements) ? { ...p, bands: { ...p.bands, images: nextTo(url, p.bands.images) } } : null
  })
}

export function loadTimeline(url: string, fetchFn: Fetch = fetch): Promise<Timeline | null> {
  return loadJson<Timeline>(url, fetchFn, (body) => {
    const t = body as Timeline
    if (!Array.isArray(t.days)) return null
    return { ...t, days: t.days.map((day) => ({ ...day, images: nextTo(url, day.images) })) }
  })
}

/** Las cuatro capas precalculadas del par de la galería `slug`, a la vez. */
export async function loadPrecomputedLayers(slug: string, fetchFn: Fetch = fetch): Promise<PrecomputedLayers> {
  const urls = precomputedLayerUrls(slug)
  const [roads, wind, propagation, timeline] = await Promise.all([
    loadRoads(urls.roads, fetchFn),
    loadWind(urls.wind, fetchFn),
    loadPropagation(urls.propagation, fetchFn),
    loadTimeline(urls.timeline, fetchFn),
  ])
  return { roads, wind, propagation, timeline }
}
