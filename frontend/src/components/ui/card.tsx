import * as React from 'react'

import { cn } from '@/lib/utils'

/** Una tarjeta del panel: fondo `--card` sobre `--paper`, sin borde y con las esquinas cortadas. */
export function Card({ className, ...props }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn('chamfer bg-card px-3.5 pt-3 pb-3.5 text-card-foreground', className)} {...props} />
}

export function CardTitle({ className, ...props }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h2 className={cn('mb-2 eyebrow text-muted-foreground', className)} {...props} />
}
