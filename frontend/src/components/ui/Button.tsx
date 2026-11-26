import type { ButtonHTMLAttributes } from 'react'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'

const VARIANTS: Record<Variant, string> = {
  // v1.6 (IDEA-003): primary and secondary sit on a small edge and press down, like a key
  primary: 'chunky bg-accent text-accent-ink hover:bg-accent-hover',
  secondary:
    'chunky bg-surface-2 text-ink hover:bg-surface-3 [--chunky-edge:var(--color-surface-3)]',
  ghost: 'bg-transparent text-ink hover:bg-surface-2',
  danger: 'bg-transparent text-danger hover:bg-danger-soft',
}

export type ButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant }

/** The one button. Fill on a small edge, press feedback, visible focus ring (index.css). */
export function Button({ variant = 'primary', className = '', ...props }: ButtonProps) {
  return (
    <button
      className={`pressable inline-flex h-10 items-center justify-center gap-2 rounded-md px-4 text-sm font-semibold disabled:cursor-not-allowed disabled:opacity-50 ${VARIANTS[variant]} ${className}`}
      {...props}
    />
  )
}
