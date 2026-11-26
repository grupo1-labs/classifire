import { readdirSync } from 'node:fs'
import { describe, expect, it } from 'vitest'
import { appProxy } from '../../vite.config'

/** Las carpetas que la app sirve desde su raíz: las de `frontend/public/` y las piezas compiladas (`assets`). */
const appFolders = [
  'assets',
  ...readdirSync(new URL('../../../frontend/public/', import.meta.url), { withFileTypes: true })
    .filter((entry) => entry.isDirectory())
    .map((entry) => entry.name),
]

const proxied = (url: string) => Object.keys(appProxy).some((pattern) => new RegExp(pattern).test(url))

describe('el proxy de la app', () => {
  // sin esto, la app de la transición pide /capas/… a la presentación y salen sin carreteras ni viento
  it('manda a la app todo lo que la app pide desde su raíz', () => {
    for (const folder of appFolders) expect(proxied(`/${folder}/x`), folder).toBe(true)
  })

  it('deja a la presentación sus propias carpetas', () => {
    for (const folder of ['deck', 'textures', 'models', 'fiarse', 'fires']) expect(proxied(`/${folder}/x`), folder).toBe(false)
  })
})
