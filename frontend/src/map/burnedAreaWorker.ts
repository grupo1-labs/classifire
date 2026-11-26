/** El worker que pinta la imagen del área quemada (`burnedAreaImage.ts`) fuera del hilo principal. */
import { type BurnedAreaJob, paintBurnedArea } from './burnedAreaImage'

self.onmessage = (event: MessageEvent<BurnedAreaJob>) => {
  const data = paintBurnedArea(event.data)
  self.postMessage(data, { transfer: [data.buffer] })
}
