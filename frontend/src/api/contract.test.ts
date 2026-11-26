import { execFileSync } from 'node:child_process'
import { mkdtempSync, readFileSync } from 'node:fs'
import { tmpdir } from 'node:os'
import path from 'node:path'
import { describe, expect, it } from 'vitest'

// Seam del contrato: los tipos en git son exactamente los que salen del OpenAPI en git.
// (Que el OpenAPI en git sea el de la API lo comprueba backend/tests/contract.)
describe('contrato', () => {
  it('regenerar los tipos desde openapi.json da lo mismo que hay en git', () => {
    const out = path.join(mkdtempSync(path.join(tmpdir(), 'types-')), 'schema.ts')
    const bin = path.resolve('node_modules/.bin/openapi-typescript')
    execFileSync(bin, ['src/api/openapi.json', '-o', out], { stdio: 'pipe' })
    const committed = readFileSync('src/api/schema.ts', 'utf8')
    expect(readFileSync(out, 'utf8'), 'El contrato ha cambiado: ejecuta `make types`').toBe(committed)
  })
})
