import { readFileSync } from 'node:fs'

import { describe, expect, it } from 'vitest'

import { THEMES } from './theme'

// Mide los tokens de verdad: los lee de `index.css`, el mismo archivo que pinta la app.
const css = readFileSync(new URL('../index.css', import.meta.url), 'utf8')

/** Los tokens de un tema: el bloque cuyo selector nombra `[data-theme='<id>']`. */
function tokens(theme: string): Record<string, string> {
  const block = [...css.matchAll(/([^{}]+)\{([^{}]*)\}/g)].find(([, selector = '']) =>
    selector.includes(`[data-theme='${theme}']`),
  )
  if (!block) throw new Error(`index.css no tiene el tema ${theme}`)
  const declarations = [...(block[2] ?? '').matchAll(/(--[\w-]+)\s*:\s*([^;]+);/g)]
  return Object.fromEntries(declarations.map(([, k = '', v = '']) => [k, v.trim()]))
}

type Rgba = [number, number, number, number]

function parse(color: string): Rgba {
  const hex = /^#([0-9a-f]{6})$/i.exec(color)?.[1]
  if (hex) {
    const n = parseInt(hex, 16)
    return [(n >> 16) & 255, (n >> 8) & 255, n & 255, 1]
  }
  const rgba = /^rgba\(([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)\)$/.exec(color)
  if (rgba) return [Number(rgba[1]), Number(rgba[2]), Number(rgba[3]), Number(rgba[4])]
  throw new Error(`Color que la prueba no sabe leer: ${color}`)
}

/** `top` pintado encima de `bottom`, opaco. */
function over([r, g, b, a]: Rgba, [R, G, B]: Rgba): Rgba {
  return [r * a + R * (1 - a), g * a + G * (1 - a), b * a + B * (1 - a), 1]
}

/** Luminancia relativa de WCAG 2.x. */
function luminance([r, g, b]: Rgba): number {
  const lin = (c: number) => {
    const s = c / 255
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)
}

function ratio(a: Rgba, b: Rgba): number {
  const [la, lb] = [luminance(a), luminance(b)]
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}

/** Cada texto sobre cada fondo donde aparece. Un fondo translúcido se mide sobre `--paper`. */
const PAIRS: [text: string, background: string][] = [
  ['--ink', '--paper'],
  ['--ink', '--card'],
  ['--ink', '--card-2'],
  ...['--muted', '--accent', '--warning', '--danger', '--ok'].flatMap((text): [string, string][] => [
    [text, '--paper'],
    [text, '--card'],
    [text, '--card-2'],
  ]),
  ['--on-accent', '--accent-fill'],
  ['--head-ink', '--head-bg'],
  ['--head-muted', '--head-bg'],
  ['--head-accent', '--head-bg'],
  // La hora de la imagen y su edad, en su tarjeta de la cabecera.
  ['--head-ink', '--head-card'],
  ['--head-muted', '--head-card'],
  ['--head-warning', '--head-card'],
  ['--estado-ink', '--estado-bg'],
  ['--head-ink', '--estado-bg'],
  ['--overlay-ink', '--overlay-bg'],
  ['--overlay-muted', '--overlay-bg'],
  // La pantalla de B: los paneles de cristal sobre el mapa, y las notas tenues (`--dim`).
  ['--ink', '--glass'],
  ['--muted', '--glass'],
  ['--dim', '--glass'],
  ['--dim', '--paper'],
  ['--dim', '--card'],
]

describe.each(THEMES.map((t) => t.id))('el tema %s', (theme) => {
  const t = tokens(theme)
  const token = (name: string) => {
    const value = t[name]
    if (value === undefined) throw new Error(`Al tema ${theme} le falta ${name}`)
    return parse(value)
  }
  const color = (name: string) => over(token(name), token('--paper'))

  it.each(PAIRS)('%s sobre %s pasa WCAG AA (≥ 4,5:1)', (text, background) => {
    expect(ratio(color(text), color(background))).toBeGreaterThanOrEqual(4.5)
  })
})

describe('el tema por defecto', () => {
  it('es Grafito de mando, también sin `data-theme`', () => {
    expect(THEMES[0]).toMatchObject({ id: 'grafito', label: 'Grafito de mando' })
    expect(css).toMatch(/:root,\s*\[data-theme='grafito'\]\s*\{/)
  })
})
