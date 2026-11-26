import qrUrl from '@docs/qr-classifire.svg'

/** El QR de la versión pública, para la portada y el cierre. */
export function Qr() {
  return (
    <figure className="flex flex-col items-center gap-2">
      <img src={qrUrl} alt="QR de la versión pública" className="size-32" />
      <figcaption className="num text-sm text-ink">classifire.eu</figcaption>
    </figure>
  )
}
