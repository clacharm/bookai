/** U4 (v0.16) : touche clavier, pour documenter les raccourcis. */
export function Kbd({ children }: { children: string }) {
  return (
    <kbd className="inline-block min-w-[1.4em] text-center bg-slate-200 text-slate-700 border border-slate-300 border-b-2 rounded px-1 leading-5 font-mono text-[11px]">
      {children}
    </kbd>
  )
}
