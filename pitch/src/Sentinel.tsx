import { CHALLENGE } from './challenge'

// La capa HTML de la diapositiva de Sentinel-2: qué ve el satélite y las dos imágenes del reto, en
// plano. A la derecha va el satélite con su franja (scene/Sentinel2.tsx).

function Picture({ src, label }: { src: string; label: string }) {
  return (
    <figure className="flex-1">
      <img src={src} alt={label} className="aspect-[3/2] w-full border border-rule-2 object-cover" />
      <figcaption className="caps mt-2 text-ink">{label}</figcaption>
    </figure>
  )
}

export function Sentinel() {
  return (
    <div className="absolute inset-y-0 left-0 flex w-1/2 flex-col justify-between bg-linear-to-r from-black/60 via-black/30 to-transparent p-20 pr-0">
      <div>
        <p className="caps text-ink/80">
          Copernicus Sentinel-2A · a <span className="num">786 km</span>
        </p>
        <h2 className="mt-3 font-serif text-6xl leading-tight">Ve el suelo línea a línea</h2>
        <p className="mt-6 max-w-lg text-2xl">
          Barre una franja de <span className="text-accent">290 km</span> a 6,7 km/s, en 13 bandas: del visible al
          infrarrojo de onda corta (SWIR).
        </p>
      </div>
      <div className="hud max-w-lg p-4">
        <p className="flex items-baseline justify-between gap-4">
          <span className="caps">Las dos imágenes del reto</span>
          <span className="eyebrow">
            {CHALLENGE.place} · <span className="num">{CHALLENGE.date}</span>
          </span>
        </p>
        <div className="mt-3 flex gap-4">
          <Picture src={CHALLENGE.trueColor} label="True Color" />
          <Picture src={CHALLENGE.swir} label="SWIR" />
        </div>
      </div>
    </div>
  )
}
