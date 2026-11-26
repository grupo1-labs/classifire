import { describe, expect, it } from 'vitest'

import { dtg, latLonText, mgrsText, utmText } from './coordinates'

// Piedralaves, el núcleo de la ficha de la maqueta del cliente final (capturas 02 y 12), con su punto del análisis de
// Ávila-Madrid. En UTM es (355.763,08; 4.464.209,81) m: la maqueta redondeaba el punto y daba 4.464.209.
const PIEDRALAVES: [number, number] = [-4.697563683590552, 40.31596423526065]

describe('las coordenadas de la ficha y del pie', () => {
  it('MGRS a 10 m, con la zona, la banda y el cuadrado de 100 km, truncado', () => {
    expect(mgrsText(...PIEDRALAVES)).toBe('30T UK 5576 6420')
  })

  it('UTM con la zona y la banda, al metro', () => {
    expect(utmText(...PIEDRALAVES)).toBe('30T 355.763 4.464.210')
  })

  it('latitud y longitud con cuatro decimales y el hemisferio', () => {
    expect(latLonText(...PIEDRALAVES)).toBe('40,3160° N  4,6976° O')
    expect(latLonText(2.5, -33.25)).toBe('33,2500° S  2,5000° E')
  })

  it('en la zona 29 (Huelva), con las letras de su juego', () => {
    // Niebla (Huelva), en la zona 29: easting 708.913 y northing 4.138.083.
    expect(mgrsText(-6.6787, 37.3618)).toMatch(/^29S Q[A-V] \d{4} \d{4}$/)
  })
})

describe('el grupo fecha-hora', () => {
  it('en UTC, con el mes en tres letras y el año en dos cifras', () => {
    expect(dtg(new Date('2026-07-26T11:15:00Z'))).toBe('261115Z JUL 26')
    expect(dtg(new Date('2026-10-16T02:19:27Z'))).toBe('160219Z OCT 26')
  })
})
