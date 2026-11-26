import { components } from '@/api/openapi.json'

// Los metros por píxel que admite la API: el rango de `scale_m` en su OpenAPI (`make types`), sin copiarlo.
const { minimum, maximum } = components.schemas.Body_create_analysis.properties.scale_m
// El mismo texto que la API, la CLI y la carga.
const OUT_OF_RANGE = `Los metros por píxel deben ser un número entre ${asApi(minimum)} y ${asApi(maximum)}.`

/** Un número como lo escribe la API: coma decimal y sin separador de miles (1000, 0,5). */
function asApi(value: number): string {
  return String(value).replace('.', ',')
}

/** Lee los metros por píxel del formulario: vacío = sin escala; admite coma decimal. */
export function parseScale(text: string): { value?: number; error?: string } {
  const trimmed = text.trim()
  if (trimmed === '') return {}
  const value = Number(trimmed.replace(',', '.'))
  if (!(value >= minimum && value <= maximum)) return { error: OUT_OF_RANGE } // NaN tampoco pasa
  return { value }
}
