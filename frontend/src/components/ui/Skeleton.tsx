/** U4 (v0.16) : squelettes de chargement (barres grises animées). */

export function Skeleton({ className = 'h-4 w-full' }: { className?: string }) {
  return <div className={`ui-skeleton rounded ${className}`} aria-hidden="true" />
}

/** Squelette d'une carte de projet / liste : titre + deux lignes. */
export function SkeletonCard({ lines = 2 }: { lines?: number }) {
  return (
    <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3" aria-hidden="true">
      <Skeleton className="h-5 w-2/3" />
      {Array.from({ length: lines }).map((_, i) => (
        <Skeleton key={i} className={`h-3 ${i % 2 ? 'w-1/2' : 'w-5/6'}`} />
      ))}
    </div>
  )
}
