import type { VolumeInfo } from '../lib/api'

export function VolumesTable({ volumes }: { volumes: VolumeInfo[] }) {
  if (volumes.length === 0) {
    return <p className="text-sm text-slate-500">Pas de volumes.</p>
  }
  return (
    <table className="w-full text-sm">
      <thead className="text-xs text-slate-500 uppercase">
        <tr>
          <th className="text-left py-2 font-medium">Volume</th>
          <th className="text-right py-2 font-medium">Fichiers .tex</th>
          <th className="text-center py-2 font-medium">Présent</th>
        </tr>
      </thead>
      <tbody>
        {volumes.map((v) => (
          <tr key={v.name} className="border-t border-slate-200">
            <td className="py-2 font-mono text-slate-700">{v.name}</td>
            <td className="py-2 text-right text-slate-600">{v.tex_count}</td>
            <td className="py-2 text-center">
              {v.present ? (
                <span className="text-green-600">✓</span>
              ) : (
                <span className="text-red-600">✗</span>
              )}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
