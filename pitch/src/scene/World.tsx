import { Bloom, EffectComposer, ToneMapping } from '@react-three/postprocessing'
import { FollowApp } from '../app/appCamera'
import { useFrame } from '@react-three/fiber'
import { BlendFunction, ToneMappingMode, type ToneMappingEffect } from 'postprocessing'
import { useMemo, useRef } from 'react'
import { Clouds } from './Clouds'
import { SUN_DIRECTION, SUN_INTENSITY } from './coords'
import { CoverOrbit } from './CoverOrbit'
import { Earth } from './Earth'
import { Haze } from './Haze'
import { Smoke } from './Smoke'
import { useSmokeField } from './smokeField'
import { SkyMap, Stars } from './Stars'
import { Surroundings, Terrain, WestPatch } from './Terrain'
import { MapLayers } from './MapLayers'
import { Sentinel2 } from './Sentinel2'
import { Sweep, createSweep } from './sweep'
import { ThreeFires } from './ThreeFires'

const SUN_POSITION = SUN_DIRECTION.clone().multiplyScalar(100_000)

/**
 * Las muestras del MSAA del posproceso: suavizan los bordes de la geometría (el limbo de la Tierra, el satélite, el
 * relieve en oblicuo). Con `?msaa=0` no hay, para medir en el portátil cuánto gana: se nota en esos
 * bordes. Sin el parámetro, 4.
 */
function multisampling(): number {
  return new URLSearchParams(location.search).get('msaa') === '0' ? 0 : 4
}

/**
 * Todo lo que hay en la escena. Va siempre montado: las diapositivas solo mueven la cámara y los relojes.
 * No lee el mazo, para no volver a renderizarse al cambiar de diapositiva: lo que depende de ella lo leen
 * los hijos en cada fotograma.
 */
export function World() {
  const smoke = useSmokeField()
  const sweep = useMemo(createSweep, [])
  const toneMapping = useRef<ToneMappingEffect>(null)
  // al encajar con la app, sin el tono AgX: el suelo pinta la imagen tal cual, como su visor
  useFrame(() => {
    if (toneMapping.current) toneMapping.current.blendMode.opacity.value = 1 - sweep.uApp.value
  })
  return (
    <>
      <color attach="background" args={['#000000']} />
      <directionalLight position={SUN_POSITION} intensity={SUN_INTENSITY} />
      {/* Luz que sube de la Tierra: ilumina lo que mira hacia abajo, como el satélite (luz_terrestre()). */}
      <hemisphereLight args={['#000000', '#5a7da0', 0.8]} />
      <Sweep uniforms={sweep} />
      <Haze />
      <SkyMap />
      <Stars />
      <Earth />
      <Clouds />
      <Surroundings smoke={smoke} sweep={sweep} />
      <WestPatch smoke={smoke} sweep={sweep} />
      <Terrain smoke={smoke} sweep={sweep} />
      <Smoke field={smoke} sweep={sweep} />
      <MapLayers />
      <Sentinel2 />
      <CoverOrbit />
      <ThreeFires />
      {/* la cámara de la app, para volver de ella desde donde la dejó el ponente */}
      <FollowApp />
      {/* Como el render de Blender de la 3D-02: bloom suave y AgX. Con NORMAL, la opacidad mezcla la escena con su
          tono y así se apaga al encajar con la app; con SRC, la de por defecto, la opacidad no cuenta. */}
      <EffectComposer multisampling={multisampling()}>
        <Bloom mipmapBlur luminanceThreshold={1} intensity={0.6} />
        <ToneMapping ref={toneMapping} mode={ToneMappingMode.AGX} blendFunction={BlendFunction.NORMAL} />
      </EffectComposer>
    </>
  )
}
