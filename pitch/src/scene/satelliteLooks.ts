import {
  BackSide,
  Euler,
  Mesh,
  MeshStandardMaterial,
  PMREMGenerator,
  Quaternion,
  Scene,
  ShaderMaterial,
  SphereGeometry,
  Vector3,
  type Material,
  type Object3D,
  type Texture,
  type WebGLRenderer,
} from 'three'
import { EARTH_CENTER } from './coords'

// Cómo se ve el satélite del GLB (pitch/scripts/sentinel2.py): sus materiales vienen de Blender, y aquí se les
// da la luz que lo rodea en órbita, que Blender no exporta.

/**
 * La luz que rodea al satélite, para los metales: abajo, la Tierra iluminada, más clara hacia el
 * horizonte; arriba, el espacio negro. A 786 km el horizonte cae 27° bajo la horizontal. Sin ella, la
 * lámina de oro, que es metal, se vería negra salvo en el brillo del Sol. "Abajo" es −Z: se gira con
 * el satélite (`envMapRotation`).
 */
function earthEnvironment(renderer: WebGLRenderer): Texture {
  const scene = new Scene()
  const material = new ShaderMaterial({
    side: BackSide,
    vertexShader: /* glsl */ `
      #include <common>
      #include <logdepthbuf_pars_vertex>
      varying vec3 vDirection;
      void main() {
        vDirection = normalize(position);
        gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
        #include <logdepthbuf_vertex>
      }
    `,
    fragmentShader: /* glsl */ `
      #include <common>
      #include <logdepthbuf_pars_fragment>
      varying vec3 vDirection;
      void main() {
        #include <logdepthbuf_fragment>
        float z = vDirection.z;
        float horizon = -0.45;
        vec3 earth = mix(vec3(0.07, 0.12, 0.2), vec3(0.3, 0.38, 0.5), smoothstep(-1.0, horizon, z));
        vec3 limb = vec3(0.25, 0.45, 0.85) * (1.0 - smoothstep(horizon, horizon + 0.06, z));
        gl_FragColor = vec4(z < horizon ? earth : limb, 1.0);
      }
    `,
  })
  scene.add(new Mesh(new SphereGeometry(1, 64, 32), material))
  const generator = new PMREMGenerator(renderer)
  const texture = generator.fromScene(scene, 0.02).texture
  generator.dispose()
  material.dispose()
  return texture
}

export interface SatelliteModel {
  /** Los materiales del modelo, para girar su luz con el satélite. */
  materials: MeshStandardMaterial[]
  /** El ala: gira sobre su eje (Y), el del SADM, para mirar al Sol. */
  wing: Object3D
  /** Dónde mira el MSI: el centro de su rendija, en los ejes del satélite. */
  eye: Vector3
  /** La luz de la Tierra, para liberarla. */
  environment: Texture
}

/** Prepara el modelo del GLB: la luz de la Tierra en sus materiales, el ala y el ojo del MSI. */
export function dressSatellite(model: Object3D, renderer: WebGLRenderer): SatelliteModel {
  const environment = earthEnvironment(renderer)
  const materials = new Set<MeshStandardMaterial>()
  model.traverse((object) => {
    if (!(object instanceof Mesh)) return
    for (const material of [object.material as Material | Material[]].flat()) {
      if (material instanceof MeshStandardMaterial) materials.add(material)
    }
  })
  for (const material of materials) material.envMap = environment
  const wing = model.getObjectByName('ala')
  const eye = model.getObjectByName('msi_ojo')
  if (!wing || !eye) throw new Error('Al modelo de Sentinel-2 le falta el ala o el ojo del MSI (pitch/scripts/sentinel2.py)')
  model.updateWorldMatrix(true, true)
  // en los ejes del modelo, aunque ya cuelgue del satélite (al recargar en caliente)
  return { materials: [...materials], wing, eye: model.worldToLocal(eye.getWorldPosition(new Vector3())), environment }
}

const ZENITH = new Vector3(0, 0, 1)
const up = new Vector3()
const turn = new Quaternion()
const euler = new Euler()

/** Gira la luz de la Tierra con la vertical del satélite en `position`: la Tierra, abajo (−Z), queda bajo él. */
export function turnEarthLight(model: SatelliteModel, position: Vector3) {
  euler.setFromQuaternion(turn.setFromUnitVectors(ZENITH, up.copy(position).sub(EARTH_CENTER).normalize()))
  for (const material of model.materials) material.envMapRotation.copy(euler)
}
