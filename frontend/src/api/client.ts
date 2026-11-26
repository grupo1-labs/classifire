import type { Analysis } from './types'

/** Un análisis cargado junto con la URL de su JSON, contra la que se resuelven sus rutas relativas. */
export interface LoadedAnalysis {
  analysis: Analysis
  url: string
}

export class ApiError extends Error {}

/** URL del JSON de un análisis hecho en directo. Sus imágenes están en la misma carpeta. */
export function liveAnalysisUrl(id: string): string {
  return `/api/analyses/${id}/analysis.json`
}

/** Resuelve una ruta relativa del análisis (p. ej., `true_color.png`) contra la URL de su JSON. */
export function resolveAsset(analysisUrl: string, path: string): string {
  const base = new URL(analysisUrl, 'http://x')
  const resolved = new URL(path, base)
  return analysisUrl.startsWith('http') ? resolved.href : resolved.pathname
}

/** El mensaje de un error de la API: el texto de un 422 nuestro o los fallos de validación de FastAPI. */
export async function errorMessage(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown }
    if (typeof body.detail === 'string') return body.detail
    if (Array.isArray(body.detail)) {
      const fields = body.detail.map((d: { loc?: unknown[]; msg?: string }) => `${String(d.loc?.at(-1) ?? '')}: ${d.msg ?? ''}`)
      return `Datos no válidos (${fields.join('; ')}).`
    }
  } catch {
    // sin cuerpo JSON
  }
  return `La API respondió ${response.status}.`
}

/** Si el error es que se canceló la petición (`AbortController`), y no un fallo que haya que enseñar. */
export function isAbort(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

/** `fields`: los demás campos del formulario, p. ej., `['external_sources', 'all']` o la fecha. Con `signal`
 *  cancelado, falla con un `AbortError` (ver `isAbort`) aunque la respuesta ya haya llegado. */
export async function createAnalysis(
  trueColor: File,
  swir: File,
  scaleM?: number,
  fields: [string, string][] = [],
  signal?: AbortSignal,
): Promise<LoadedAnalysis> {
  const form = new FormData()
  form.append('true_color', trueColor)
  form.append('swir', swir)
  return postAnalysis(form, scaleM, fields, signal)
}

/** Como `createAnalysis`, con las bandas en bruto en vez del par: un campo `files` por archivo. */
export async function createBandsAnalysis(
  bands: File[],
  scaleM?: number,
  fields: [string, string][] = [],
  signal?: AbortSignal,
): Promise<LoadedAnalysis> {
  const form = new FormData()
  for (const band of bands) form.append('files', band)
  return postAnalysis(form, scaleM, fields, signal)
}

async function postAnalysis(
  form: FormData,
  scaleM: number | undefined,
  fields: [string, string][],
  signal?: AbortSignal,
): Promise<LoadedAnalysis> {
  if (scaleM !== undefined) form.append('scale_m', String(scaleM))
  for (const [name, value] of fields) form.append(name, value)
  const response = await fetch('/api/analyses', { method: 'POST', body: form, signal })
  signal?.throwIfAborted()
  if (!response.ok) throw new ApiError(await errorMessage(response))
  const analysis = (await response.json()) as Analysis
  signal?.throwIfAborted()
  return { analysis, url: liveAnalysisUrl(analysis.id) }
}
