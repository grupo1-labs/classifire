/** El nombre del incendio en la barra de arriba y en el parte: el del par («Incendio de Niebla») y, debajo,
 *  «junto a» un núcleo de 1.000 habitantes o más y la provincia (IDEA, «De la maqueta a la app»). El nombre y la
 *  provincia salen del título del resultado en la galería («Niebla (Huelva), 8 ago 2026»); el núcleo, de la zona
 *  principal del incendio. */
import type { Analysis } from '@/api/types'
import type { GalleryEntry } from '@/gallery/entries'
import { detectsFire, fireZones } from '@/map/zones'

export interface IncidentName {
  title: string
  /** «junto a Piedralaves · Huelva», «par subido» o null. */
  subtitle: string | null
  province: string | null
}

/** Un núcleo con estos habitantes orienta: «junto a» una urbanización de 30 vecinos, no. */
const TOWN_POPULATION = 1000

export function incidentName(analysis: Analysis, entry: GalleryEntry | undefined): IncidentName {
  const name = entry?.title.split(',')[0]?.trim() ?? null
  const place = name?.replace(/\s*\(.*\)\s*$/, '') ?? null
  const province = name?.match(/\((.+)\)/)?.[1] ?? null
  const fire = detectsFire(analysis)
  // Dos sitios en un nombre («Ávila-Madrid») no llevan «de».
  const title = fire
    ? place
      ? `Incendio ${place.includes('-') ? '' : 'de '}${place}`
      : 'Incendio'
    : `Sin incendio detectado${place ? ` en ${place}` : ''}`
  const namedAfter = fire ? (fireZones(analysis)[0]?.namedAfter ?? null) : null
  const town = analysis.nearby?.settlements.find((s) => s.name === namedAfter)
  const near = town && (town.population ?? 0) >= TOWN_POPULATION ? `junto a ${town.name}` : null
  const parts = [near, entry ? province : 'par subido'].filter(Boolean)
  return { title, subtitle: parts.length ? parts.join(' · ') : null, province }
}
