/** El par que se va a subir; un hueco vacío es `undefined`. */
export interface Pair {
  trueColor?: File
  swir?: File
}

type Role = 'trueColor' | 'swir'

/** Lo que dice el nombre del archivo: SWIR si dice swir, True Color si dice true color, truecolor o tc (como
 *  palabra suelta, p. ej., `escena_TC.png`), o nada. */
function roleFromName(name: string): Role | undefined {
  const words = name.toLowerCase().replace(/\.[a-z0-9]+$/, '').replace(/[^a-z0-9]+/g, ' ')
  if (words.includes('swir')) return 'swir'
  if (/true ?colou?r/.test(words) || words.split(' ').includes('tc')) return 'trueColor'
  return undefined
}

/** Asigna los archivos soltados o elegidos a True Color y a SWIR por su nombre. Con dos, si el nombre no lo
 *  decide, el primero va a True Color. Con uno, va a su hueco por el nombre o al primero libre de `current`, y
 *  el otro se queda. Sin ninguno, nada cambia. De más de dos, solo cuentan los dos primeros. */
export function assignPair(files: File[], current: Pair = {}): Pair {
  const [a, b] = files
  if (!a) return current
  if (!b) {
    const role = roleFromName(a.name) ?? (!current.trueColor ? 'trueColor' : !current.swir ? 'swir' : 'trueColor')
    return { ...current, [role]: a }
  }
  const [ra, rb] = [roleFromName(a.name), roleFromName(b.name)]
  const swapped = (ra === 'swir' && rb !== 'swir') || (rb === 'trueColor' && ra !== 'trueColor')
  return swapped ? { trueColor: b, swir: a } : { trueColor: a, swir: b }
}

/** Lo que se va a subir: el par o, en su lugar, las bandas en bruto (un GeoTIFF multibanda o un archivo por
 *  banda), que la API reconoce por su descripción o por su nombre. */
export interface Upload extends Pair {
  bands?: File[]
}

const isTiff = (name: string) => /\.tiff?$/i.test(name)
const isJp2 = (name: string) => /\.jp2$/i.test(name)

/** Son bandas si hay algún JP2, si son más de dos o si algún TIFF no dice en el nombre si es la True Color o
 *  la SWIR (p. ej., `bandas.tif`). Un par PNG, JPG o GeoTIFF con su papel en el nombre sigue siendo un par. */
function looksLikeBands(files: File[]): boolean {
  if (!files.every((f) => isTiff(f.name) || isJp2(f.name))) return false
  return files.length > 2 || files.some((f) => isJp2(f.name) || !roleFromName(f.name))
}

/** Asigna lo soltado o elegido: las bandas se suman a las que ya había (sin repetir nombre); lo demás va al
 *  par como en `assignPair` y quita las bandas. */
export function assignUpload(files: File[], current: Upload = {}): Upload {
  if (!files.length) return current
  if (looksLikeBands(files)) {
    const bands = [...(current.bands ?? [])]
    for (const f of files) if (!bands.some((b) => b.name === f.name)) bands.push(f)
    return { bands }
  }
  return assignPair(files, { trueColor: current.trueColor, swir: current.swir })
}
