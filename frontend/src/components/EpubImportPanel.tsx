import { useState } from 'react'
import { Link } from 'react-router'
import { useQueryClient } from '@tanstack/react-query'
import { api } from '../lib/api'
import { aiError } from '../lib/readingApi'
import { Button } from './ui'

/** Rapport renvoyé par POST /api/projects/import-epub. */
interface ImportReport {
  path: string
  title: string
  chapters: { file: string; title: string; matter: string }[]
  images: number
  converted_images: string[]
  figures: number
  tables: number
  code_blocks: number
  footnotes: number
  dropped: string[]
  warnings: string[]
}

const IMPORT_TIMEOUT_MS = 10 * 60 * 1000

/** Bloc « Importer un EPUB » de la page Nouveau projet : le fichier part tel quel dans le corps de la requête. */
export function EpubImportPanel() {
  const qc = useQueryClient()
  const [file, setFile] = useState<File | null>(null)
  const [slug, setSlug] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [done, setDone] = useState<{ slug: string; report: ImportReport } | null>(null)

  const choose = (f: File | null) => {
    setFile(f)
    setDone(null)
    setError(null)
    if (f && !slug) {
      setSlug(
        f.name
          .replace(/\.epub$/i, '')
          .normalize('NFKD')
          .replace(/[̀-ͯ]/g, '')
          .toLowerCase()
          .replace(/[^a-z0-9]+/g, '-')
          .replace(/^-|-$/g, '')
          .slice(0, 48),
      )
    }
  }

  const submit = async () => {
    if (!file) return
    setBusy(true)
    setError(null)
    try {
      const params = new URLSearchParams({ filename: file.name })
      if (slug) params.set('slug', slug)
      const r = await api.post(`/projects/import-epub?${params}`, file, {
        headers: { 'Content-Type': 'application/epub+zip' },
        timeout: IMPORT_TIMEOUT_MS,
      })
      setDone(r.data)
      qc.invalidateQueries({ queryKey: ['projects'] })
    } catch (e) {
      setError(aiError(e))
    } finally {
      setBusy(false)
    }
  }

  return (
    <section className="mb-8 p-4 rounded border border-slate-200 bg-slate-50">
      <h2 className="text-lg font-semibold mb-1">Importer un EPUB</h2>
      <p className="text-sm text-slate-600 mb-3">
        Le livre devient un projet LaTeX : chapitres, titres, notes, figures et légendes, tableaux, code, images
        (SVG, WebP, GIF convertis). Compilation avec LuaLaTeX ; un rapport liste ce qui a été écarté.
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <label className="text-sm">
          <span className="block font-medium text-slate-700 mb-1">Fichier .epub</span>
          <input
            type="file"
            accept=".epub,application/epub+zip"
            onChange={(e) => choose(e.target.files?.[0] ?? null)}
            className="text-sm"
          />
        </label>
        <label className="text-sm">
          <span className="block font-medium text-slate-700 mb-1">Slug (dossier)</span>
          <input
            value={slug}
            onChange={(e) => setSlug(e.target.value)}
            placeholder="tiré du titre"
            pattern="[a-z0-9_-]+"
            className="border border-slate-300 rounded px-2 py-1 text-sm font-mono"
          />
        </label>
        <Button variant="primary" onClick={submit} disabled={!file} loading={busy}>
          {busy ? 'Import en cours…' : 'Importer'}
        </Button>
      </div>
      {error && <p className="mt-3 text-sm text-red-700">{error}</p>}
      {done && (
        <div className="mt-3 text-sm space-y-1">
          <p className="text-green-700">
            « {done.report.title} » importé : {done.report.chapters.length} chapitres, {done.report.images} images (
            {done.report.converted_images.length} converties), {done.report.figures} figures, {done.report.tables}{' '}
            tableaux, {done.report.code_blocks} blocs de code, {done.report.footnotes} notes.{' '}
            <Link to={`/projects/${done.slug}`} className="underline">
              Ouvrir le projet
            </Link>
          </p>
          {done.report.dropped.length > 0 && (
            <p className="text-slate-600">Écarté : {done.report.dropped.join(' ; ')}</p>
          )}
          {done.report.warnings.map((w) => (
            <p key={w} className="text-amber-700">
              ⚠ {w}
            </p>
          ))}
        </div>
      )}
    </section>
  )
}
