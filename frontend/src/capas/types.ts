import type { Measure } from '@/api/types'
import type { LonLat } from '@/map/mercator'

/** Las capas precalculadas de un par oficial, en `public/capas/<slug>/`: lo que el análisis aún no trae. Las
 *  escribe `scripts/precalcular_capas_web.py`, fuera del contrato a propósito (ADR 0008): después de la final, cada
 *  una pasa a su extra. Precalculadas: la web lo dice donde explica las fuentes. */

/** Las cuatro esquinas de una imagen del mapa, en lon/lat: arriba a la izquierda, arriba a la derecha, abajo a la
 *  derecha y abajo a la izquierda, como las pide una fuente `image` de MapLibre. */
export type Corners = [LonLat, LonLat, LonLat, LonLat]

interface Lines<Properties> {
  type: 'FeatureCollection'
  features: {
    type: 'Feature'
    properties: Properties
    geometry: { type: 'LineString'; coordinates: LonLat[] } | { type: 'MultiLineString'; coordinates: LonLat[][] }
  }[]
}

// ── carreteras.json ──────────────────────────────────────────────────────────────────────────────────────────────

/** Por qué está afectada una carretera; puede tener varios, en este orden. */
export type RoadState = 'near_active_fire' | 'crosses_fire_perimeter' | 'in_burned_area'

/** Una carretera afectada: las vías de OSM con el mismo código (o, sin él, el mismo nombre), juntas. */
export interface AffectedRoad {
  ref: string | null
  name: string | null
  /** La clase `highway` de OSM sin `_link`: motorway, trunk, primary, secondary, tertiary o unclassified. */
  road_class: string
  states: RoadState[]
  /** Las veces que la corta el perímetro del incendio, y dónde (las 40 primeras). */
  crossings: number
  crossings_lonlat: LonLat[]
  /** Lo que recorre dentro del área quemada (alto y medio). */
  burned_length_m: number
  /** La distancia al fuego activo; null sin fuego activo. */
  active_fire_distance_m: number | null
  /** Donde va su escudo: en medio de su tramo afectado más largo. */
  label_lonlat: LonLat
  /** Lo afectado: lo cortado (`cut`) y lo que está en riesgo (`at_risk`), juntos. Con él se encuadra. */
  geometry: RoadLines
  /** Su recorrido, hasta 3 km alrededor del perímetro del incendio: en gris, para ver de dónde viene y adónde va. */
  course: RoadLines
  /** Lo que recorre del área quemada (alto y medio): cortada. */
  cut: RoadLines
  /** Lo que pasa a `near_active_fire_m` o menos del fuego activo, fuera del área quemada: en riesgo. */
  at_risk: RoadLines
}

type RoadLines = { type: 'MultiLineString'; coordinates: LonLat[][] }

export interface Roads {
  /** El `id` del análisis del que salen: si no es el que se ve, están desfasadas. */
  analysis_id: string
  /** La cita de OSM con su licencia (ODbL). */
  attribution: string
  /** Hasta qué distancia una carretera pasa «junto al fuego activo». */
  near_active_fire_m: number
  /** Primero las que pasan junto al fuego activo, por distancia; después, por clase y por lo que recorren dentro. */
  roads: AffectedRoad[]
  /** Los tramos afectados sin código ni nombre, solo contados. */
  unnamed: { segments: number; burned_length_m: number } | null
}

// ── viento.json ──────────────────────────────────────────────────────────────────────────────────────────────────

/** El viento en cada punto de su malla, en km/h hacia donde sopla: `u` al este y `v` al norte. */
export interface WindField {
  u: number[]
  v: number[]
}

/** El viento en una malla regular: los puntos van por filas de sur a norte (`lats`) y, en cada una, de oeste a este
 *  (`lons`); el punto (fila i, columna j) es el `i * lons.length + j`. Es el formato que leen las capas del viento. */
export interface WindGrid {
  lats: number[]
  lons: number[]
  /** Grados entre dos puntos, en latitud y en longitud. */
  paso: number
  fuente: string
  /** La hora del viento, en UTC: HH:MM. */
  utc: string
  /** A 10 m: el que empuja el fuego. */
  suelo: WindField
  /** A 850 hPa, unos 1.500 m: el que lleva el humo. */
  alto: WindField
}

/** El viento a la hora de la imagen, en una malla de 0,2° alrededor de su huella (ECMWF IFS, de Open-Meteo). */
export interface Wind extends WindGrid {
  analysis_id: string
}

// ── propagacion.json ─────────────────────────────────────────────────────────────────────────────────────────────

/** Un valor con la k central de R04 y los extremos de su sensibilidad: el área nueva nunca va con una cifra sola. */
export interface KRange {
  low: number
  central: number
  high: number
}

/** La propagación potencial desde el fuego activo del par (`wildfire.spread`): una reconstrucción modelada
 *  con el viento, la pendiente y el combustible de ese día y sin la extinción. No es un pronóstico. Las horas van
 *  como texto en las claves: `new_area_ha['3']`. */
export interface Propagation {
  analysis_id: string
  /** La zona de datos de `data/external/propagacion/` con que se calculó. */
  zone: string
  /** El combustible: el Mapa Forestal ("mfe") o el plan B de R04 ("worldcover"), en el que el fuego corre más. */
  fuel_source: 'mfe' | 'worldcover'
  /** La cita de las fuentes del combustible, el relieve y la meteorología. */
  attribution: string
  /** Desde cuándo: la hora de la imagen, en ISO con zona. */
  start_utc: string
  seconds: number
  /** Las horas modeladas desde la imagen: 3, 6, 12 y 24. */
  hours: number[]
  k: KRange
  /** El fuego llega al borde de la zona de datos y se corta: hay que decirlo. */
  reaches_edge: boolean
  /** El área nueva hasta cada hora, en ha. */
  new_area_ha: Record<string, KRange>
  /** Hasta dónde llega a cada hora, con la k central. */
  isochrones: Lines<{ hours: number }>
  /** Las bandas de llegada en imágenes, una por hora con lo que llega hasta ella (0–3, 3–6, 6–12 y 12–24 h, de rojo a
   *  amarillo), sobre la malla de 100 m de la zona. Rutas desde la web. */
  bands: { corners_lonlat: Corners; images: Record<string, string> }
  /** Cada núcleo cercano del análisis: los minutos desde la imagen hasta que llega el fuego (0 si ya ardía; null si
   *  no llega en el tiempo modelado). Lo que pasa de las horas de un paso no ha llegado aún en él. */
  settlements: { name: string; lonlat: LonLat; arrival_min: number | null }[]
  /** El viento a cada hora modelada, en la malla de la zona: a 10 m, el mismo que usa el modelo. */
  wind: Record<string, WindGrid>
  /** Frente a lo que delineó Copernicus EMS al día siguiente, dentro de la caja de sus delineaciones; null si no
   *  hay. */
  ems_contrast: {
    products: string[]
    ems_new_ha: number
    model_ha: number
    recall: number
    precision: number
    jaccard: number
  } | null
}

// ── tiempo/tiempo.json ───────────────────────────────────────────────────────────────────────────────────────────

/** Un día anterior del mismo incendio: nuestro análisis de esa escena Sentinel-2. */
export interface TimelineDay {
  /** AAAA-MM-DD */
  date: string
  measures: { burned_area: Measure; active_fire: Measure; smoke: Measure }
  /** Su True Color y sus capas en imágenes, todas con las esquinas de la línea de tiempo. Rutas desde la web. */
  images: { true_color: string; burned_area: string; active_fire: string; smoke: string }
  /** El viento a las 11 UTC. */
  wind: WindGrid
}

/** Los días anteriores del incendio del par, en orden (solo Ávila-Madrid: de la maqueta v23). */
export interface Timeline {
  source: string
  corners_lonlat: Corners
  days: TimelineDay[]
  /** El borde de lo quemado (`perimeter`) y el frente activo (`active_front`) de cada día. */
  lines: Lines<{ kind: 'perimeter' | 'active_front'; date: string }>
}
