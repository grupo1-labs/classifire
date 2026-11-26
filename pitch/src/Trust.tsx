import type { ReactNode } from 'react'

// La capa HTML de «¿Por qué fiarse?», tras la demo: dos bloques con poco texto y las imágenes delante, en la mitad
// izquierda. A la derecha, la Península con los tres pares oficiales (scene/ThreeFires.tsx): ellas dicen
// lo que decía el bloque «Generaliza». Solo lo observado: ni la propagación, ni la cicatriz antigua, ni las nubes.

/** Las miniaturas, recortes de 3:2 (`scripts/fiarse.py`), con filo recto, como las imágenes del reto de Sentinel-2. */
const PICTURE = 'aspect-[3/2] border border-rule-2 object-cover'

/** Una miniatura del par oficial (`scripts/fiarse.py`, en `public/fiarse/`). */
function Thumb({ src, label }: { src: string; label: string }) {
  return (
    <figure className="min-w-0 flex-1">
      <img src={src} alt={label} className={`${PICTURE} w-full`} />
      <figcaption className="caps mt-2 text-ink">{label}</figcaption>
    </figure>
  )
}

function Block({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="caps text-sm text-accent">{title}</h3>
      <div className="mt-3">{children}</div>
    </section>
  )
}

function Figure({ value, label }: { value: string; label: string }) {
  return (
    <p className="max-w-56">
      <span className="num block text-3xl whitespace-nowrap text-accent">{value}</span>
      <span className="text-sm text-ink/85">{label}</span>
    </p>
  )
}

export function Trust() {
  return (
    <div className="absolute inset-y-0 left-0 flex w-1/2 flex-col justify-between bg-linear-to-r from-black/75 via-black/55 to-transparent py-14 pl-20">
      <h2 className="font-label text-6xl">¿Por qué fiarse?</h2>

      <Block title="Descarta los falsos positivos">
        <div className="flex gap-3">
          <Thumb src="/fiarse/agua-swir.jpg" label="Agua" />
          <Thumb src="/fiarse/ciudad-swir.jpg" label="Zona urbana" />
          {/* el humo, el mismo recorte en los dos: lo que tapa la True Color lo ve el SWIR */}
          <figure className="min-w-0 flex-[2]">
            <div className="flex gap-1">
              <img src="/fiarse/humo-tc.jpg" alt="Humo en True Color" className={`${PICTURE} w-1/2`} />
              <img src="/fiarse/humo-swir.jpg" alt="El mismo humo en SWIR" className={`${PICTURE} w-1/2`} />
            </div>
            <figcaption className="caps mt-2 text-ink">
              Humo <span className="text-muted">· True Color y SWIR</span>
            </figcaption>
          </figure>
        </div>
      </Block>

      <Block title="Se mide">
        <div className="flex items-baseline gap-8">
          <Figure value="90–95 %" label="del área quemada que marcamos, confirmada por Copernicus EMS" />
          <Figure value="< 10 s" label="por par, hasta el área quemada y el fuego activo" />
          <Figure value="Sin conexión" label="todo corre en local" />
        </div>
        <p className="mt-2 text-sm text-ink/70">
          Ávila-Madrid y La Mierla, en la zona cartografiada por EMS. Umbrales ajustados con Ávila-Madrid: es coherencia, no una
          validación independiente.
        </p>
      </Block>

      <p className="text-lg text-ink/85">
        JPEG, PNG, GeoTIFF o bandas sueltas: todo entra como la misma escena, y los detectores no dependen del formato.
      </p>
    </div>
  )
}
