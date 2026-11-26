import { useTexture } from '@react-three/drei'
import { useFrame } from '@react-three/fiber'
import { useMemo } from 'react'
import { MathUtils, Mesh, Vector3, Vector4, type Camera } from 'three'
import { appFit } from './appFit'
import { APP_GROUND } from './appView'
import { SCENE, SCENE_FEATHER, SURROUNDINGS, SURROUNDINGS_FEATHER, WEST_PATCH, altitude } from './coords'
import { GROUND_FADE } from './cover'
import { NOTHING_UNDER, flameVisibility, flatteningPlane, groundMaterial } from './ground'
import { paintedMap, feather } from './maps'
import { useRelief, type HeightAt } from './relief'
import type { SmokeField } from './smokeField'
import type { SweepUniforms } from './sweep'

/** Lo que comparten los trozos de suelo: el penacho (su sombra y las llamas) y el barrido. */
interface GroundProps {
  smoke: SmokeField
  sweep: SweepUniforms
}

const forward = new Vector3()

/**
 * Lo que la escena tapa del todo: sin su borde fundido (`SCENE_FEATHER`) y con 2 km de margen (de lejos, su máscara se
 * lee de un mipmap, algo más borrosa, y en oblicuo la escena, 50 m más alta, cae un poco más allá). Con `?recorte=1`,
 * debajo el entorno no se pinta: cuesta menos, pero cambia la imagen donde el relieve es abrupto, porque
 * la malla del entorno, más gruesa, asoma ahí por encima de la de la escena y se ve su imagen de 80 m. Sin el
 * parámetro, como siempre.
 */
const SCENE_SOLID = new Vector4(
  -SCENE.width * (0.5 - SCENE_FEATHER.u) + 20,
  -SCENE.height * (0.5 - SCENE_FEATHER.v) + 20,
  SCENE.width * (0.5 - SCENE_FEATHER.u) - 20,
  SCENE.height * (0.5 - SCENE_FEATHER.v) - 20,
)

/**
 * La malla de un trozo de suelo, creada en código para que nazca con su forma aplanada (ver `flatteningPlane`) y, si
 * la transición acaba en la vista 3D, con la del mapa de la app.
 */
function withMesh(geometry: ReturnType<typeof flatteningPlane>, heightAt: HeightAt, parts: ReturnType<typeof groundMaterial>) {
  return { ...parts, mesh: new Mesh(appFit.shape(geometry, heightAt), parts.material) }
}

/**
 * El suelo se apaga al alejarse (desde el espacio basta con la textura de la NASA y así no compiten) y
 * las llamas, al mirar en vertical. En la transición a la app encaja con ella (`uApp`).
 */
function follow({ mesh, material, uniforms }: ReturnType<typeof groundMaterial> & { mesh: Mesh }, camera: Camera) {
  appFit.fit(mesh, uniforms.uApp.value)
  material.opacity = 1 - MathUtils.smoothstep(altitude(camera.position), GROUND_FADE.from, GROUND_FADE.to)
  material.visible = material.opacity > 0
  uniforms.uFlameVisibility.value = flameVisibility(camera.getWorldDirection(forward).z)
}

/**
 * La escena del 26 jul (la pasada del par oficial), en su sitio de la Tierra, sin humo y a 20 m/px, con
 * las llamas sobre los frentes activos. Lo que ya ha visto la línea de barrido sale en su SWIR, también a
 * 20 m. El True Color solo se ve en la transición a la app.
 */
export function Terrain({ smoke, sweep }: GroundProps) {
  const { map, clear, swir } = useTexture({
    map: '/textures/escena-20m.jpg',
    clear: '/textures/escena-sin-humo.jpg',
    swir: '/textures/escena-swir-20m.jpg',
  })
  const heightAt = useRelief()
  const parts = useMemo(() => {
    const alpha = paintedMap(512, 340, (u, v) => feather(u, v, SCENE_FEATHER.u, SCENE_FEATHER.v))
    // vértices cada 300 m: la escena es lo que se ve más de cerca
    const geometry = flatteningPlane(SCENE.width, SCENE.height, 0, 0, APP_GROUND, 3, heightAt)
    return withMesh(geometry, heightAt, groundMaterial({ map, clear, swir, alpha, flames: smoke.flames }, smoke, sweep))
  }, [map, clear, swir, heightAt, smoke, sweep])
  useFrame(({ camera }) => follow(parts, camera))
  return <primitive object={parts.mesh} renderOrder={2} />
}

/**
 * Al oeste de la escena, un trozo sin humo a 20 m (`WEST_PATCH`): en el problema el encuadre se sale
 * por ahí y el entorno, a 80 m, se vería pixelado. Se funde con el entorno por el oeste, el norte y el
 * sur; por el este queda bajo el borde fundido de la escena. No tiene SWIR: donde la línea de barrido
 * ya ha pasado se desvanece y deja ver el SWIR del entorno.
 */
export function WestPatch({ smoke, sweep }: GroundProps) {
  const clear = useTexture('/textures/oeste-sin-humo.jpg')
  const heightAt = useRelief()
  const parts = useMemo(() => {
    const ramp = (x: number, width: number) => MathUtils.clamp(x / width, 0, 1)
    const alpha = paintedMap(128, 310, (u, v) => ramp(u, 0.15) * ramp(v, SCENE_FEATHER.v) * ramp(1 - v, SCENE_FEATHER.v))
    // vértices cada 300 m, como la escena; entre el entorno (lift 1) y la escena (lift 1,5)
    const geometry = flatteningPlane(WEST_PATCH.width, WEST_PATCH.height, WEST_PATCH.center.x, WEST_PATCH.center.y, 1.25, 3, heightAt)
    return withMesh(geometry, heightAt, groundMaterial({ map: clear, clear, alpha }, smoke, sweep))
  }, [clear, heightAt, smoke, sweep])
  useFrame(({ camera }) => {
    follow(parts, camera)
    // no tiene imagen real: al encajar con la vista 3D se va y deja la del entorno
    parts.material.opacity *= appFit.withoutRealImage(parts.uniforms.uApp.value)
    parts.material.visible = parts.material.opacity > 0
  })
  return <primitive object={parts.mesh} renderOrder={1} />
}

/**
 * Alrededor de la escena, Sentinel-2 de la misma pasada a 80 m/px: así no se salta de 20 m/px a los
 * 1,85 km/px de la NASA. Se funde con el globo por los bordes y donde la pasada no tiene dato. Lo que
 * ya ha visto la línea de barrido sale en su SWIR.
 */
export function Surroundings({ smoke, sweep }: GroundProps) {
  const { map, clear, swir, coverage } = useTexture({
    map: '/textures/entorno-26jul.jpg',
    clear: '/textures/entorno-26jul-sin-humo.jpg',
    swir: '/textures/entorno-26jul-swir.jpg',
    coverage: '/textures/entorno-26jul-datos.png',
  })
  const heightAt = useRelief()
  const parts = useMemo(() => {
    // vértices cada 600 m
    const geometry = flatteningPlane(SURROUNDINGS.width, SURROUNDINGS.height, SURROUNDINGS.center.x, SURROUNDINGS.center.y, 1, 6, heightAt)
    // el borde del rectángulo y el de la pasada se funden igual: un 8 % del lado (SURROUNDINGS_FEATHER)
    const image = coverage.image as CanvasImageSource & { width: number; height: number }
    const canvas = document.createElement('canvas')
    canvas.width = image.width
    canvas.height = image.height
    const ctx = canvas.getContext('2d', { willReadFrequently: true })
    if (!ctx) throw new Error('Sin canvas 2D')
    ctx.filter = `blur(${Math.round(image.width * 0.02)}px)`
    ctx.drawImage(image, 0, 0)
    const { data } = ctx.getImageData(0, 0, image.width, image.height)
    const hasData = (u: number, v: number) =>
      data[4 * (Math.min(image.height - 1, Math.floor((1 - v) * image.height)) * image.width + Math.min(image.width - 1, Math.floor(u * image.width)))]! / 255
    const alpha = paintedMap(512, 412, (u, v) => feather(u, v, SURROUNDINGS_FEATHER, SURROUNDINGS_FEATHER) * MathUtils.smoothstep(hasData(u, v), 0.5, 0.95))
    const under = new URLSearchParams(location.search).get('recorte') === '1' ? SCENE_SOLID : undefined
    return { ...withMesh(geometry, heightAt, groundMaterial({ map, clear, swir, alpha, under }, smoke, sweep)), under: under ?? NOTHING_UNDER }
  }, [map, clear, swir, coverage, heightAt, smoke, sweep])
  useFrame(({ camera }) => {
    follow(parts, camera)
    parts.uniforms.uUnder.value = appFit.hidesUnderScene(parts.uniforms.uApp.value) ? SCENE_SOLID : parts.under
  })
  return <primitive object={parts.mesh} renderOrder={0} />
}
