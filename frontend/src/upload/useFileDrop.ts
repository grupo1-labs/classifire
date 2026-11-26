import { useEffect, useRef, useState } from 'react'

const withFiles = (event: DragEvent) => [...(event.dataTransfer?.types ?? [])].includes('Files')

/** Soltar archivos en cualquier sitio de la app: mientras se arrastran encima, `true` (el velo «Suelta la True
 *  Color y la SWIR»); al soltarlos, `onFiles`. Lo que recoge la zona del desplegable no llega aquí (no deja subir el
 *  evento), pero el velo se quita igual: eso se hace en la captura, antes que nadie. Sin `enabled` (la web pública,
 *  ADR 0005), nada. */
export function useFileDrop(enabled: boolean, onFiles: (files: File[]) => void): boolean {
  const [dragging, setDragging] = useState(false)
  const latest = useRef(onFiles)
  latest.current = onFiles
  useEffect(() => {
    if (!enabled) return
    let depth = 0
    const enter = (e: DragEvent) => {
      if (!withFiles(e)) return
      depth++
      setDragging(true)
    }
    const leave = (e: DragEvent) => {
      if (!withFiles(e)) return
      depth = Math.max(0, depth - 1)
      if (depth === 0) setDragging(false)
    }
    const over = (e: DragEvent) => {
      if (withFiles(e)) e.preventDefault()
    }
    const reset = (e: DragEvent) => {
      if (!withFiles(e)) return
      depth = 0
      setDragging(false)
    }
    const drop = (e: DragEvent) => {
      if (!withFiles(e)) return
      e.preventDefault()
      const files = Array.from(e.dataTransfer?.files ?? [])
      if (files.length) latest.current(files)
    }
    window.addEventListener('dragenter', enter)
    window.addEventListener('dragleave', leave)
    window.addEventListener('dragover', over)
    window.addEventListener('drop', reset, true)
    window.addEventListener('drop', drop)
    return () => {
      window.removeEventListener('dragenter', enter)
      window.removeEventListener('dragleave', leave)
      window.removeEventListener('dragover', over)
      window.removeEventListener('drop', reset, true)
      window.removeEventListener('drop', drop)
    }
  }, [enabled])
  return dragging
}
