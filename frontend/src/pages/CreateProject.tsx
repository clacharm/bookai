import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  fetchTemplates,
  createProject,
  type TemplateInfo,
  type TemplateParamInfo,
} from '../lib/api'
import { LoadingBlock } from '../components/ui'
import { EpubImportPanel } from '../components/EpubImportPanel'

export default function CreateProject() {
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data: templates, isLoading } = useQuery<TemplateInfo[]>({
    queryKey: ['templates'],
    queryFn: fetchTemplates,
  })

  const [selected, setSelected] = useState<string>('')
  const [slug, setSlug] = useState('')
  const [params, setParams] = useState<Record<string, unknown>>({})
  const [creating, setCreating] = useState(false)
  const [errorMsg, setErrorMsg] = useState<string | null>(null)

  // Selection par defaut du premier template
  useEffect(() => {
    if (!selected && templates && templates.length > 0) {
      setSelected(templates[0]!.id)
    }
  }, [templates, selected])

  // Reset params quand on change de template
  useEffect(() => {
    if (!templates || !selected) return
    const tmpl = templates.find((t) => t.id === selected)
    if (!tmpl) return
    const defaults: Record<string, unknown> = {}
    for (const p of tmpl.params) {
      defaults[p.name] = p.default
    }
    setParams(defaults)
  }, [selected, templates])

  // Slug auto depuis le nom
  useEffect(() => {
    const name = params['name']
    if (typeof name === 'string' && name && !slug) {
      const auto = name
        .toLowerCase()
        .replace(/[^\w-]+/g, '-')
        .replace(/-+/g, '-')
        .replace(/^-|-$/g, '')
      setSlug(auto)
    }
  }, [params, slug])

  const tmpl = templates?.find((t) => t.id === selected)

  const submit = async () => {
    if (!tmpl) return
    if (!slug.match(/^[a-z0-9_-]+$/)) {
      setErrorMsg('Slug invalide : caracteres autorises [a-z0-9_-]+')
      return
    }
    setCreating(true)
    setErrorMsg(null)
    try {
      const r = await createProject({
        template_id: tmpl.id,
        slug,
        params,
      })
      qc.invalidateQueries({ queryKey: ['projects'] })
      // Distant non créé (gh non connecté, nom déjà pris...) : la vue Git permet de réessayer.
      navigate(r.remote && !r.remote.success ? `/projects/${r.slug}/git` : `/projects/${r.slug}`)
    } catch (e: unknown) {
      const err = e as {
        response?: { data?: { detail?: string } }
        message?: string
      }
      setErrorMsg(err.response?.data?.detail ?? err.message ?? 'Erreur')
    } finally {
      setCreating(false)
    }
  }

  if (isLoading) return <LoadingBlock />

  return (
    <div className="p-6 max-w-3xl mx-auto">
      <div className="mb-4 text-sm text-slate-500">
        <Link to="/projects" className="hover:underline">
          ← Dashboard
        </Link>
      </div>
      <h1 className="text-2xl font-bold mb-1">Nouveau projet</h1>
      <p className="text-sm text-slate-600 mb-6">
        Choisis un template, donne un nom et un slug, et bookai cree
        l'arborescence du projet dans <code>~/Mes_Livres/&lt;slug&gt;/</code>.
      </p>

      <EpubImportPanel />

      {errorMsg && (
        <div className="mb-4 p-3 rounded border border-red-300 bg-red-50 text-red-700 text-sm">
          {errorMsg}
        </div>
      )}

      <section className="space-y-4">
        <div>
          <label className="text-sm font-medium text-slate-700 mb-2 block">
            Template
          </label>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2">
            {templates?.map((t) => (
              <label
                key={t.id}
                className={
                  'p-3 rounded border cursor-pointer ' +
                  (selected === t.id
                    ? 'bg-blue-50 border-blue-400 ring-1 ring-blue-300'
                    : 'bg-white border-slate-200 hover:border-slate-400')
                }
              >
                <input
                  type="radio"
                  name="template"
                  value={t.id}
                  checked={selected === t.id}
                  onChange={() => setSelected(t.id)}
                  className="mr-2"
                />
                <span className="font-medium">{t.name}</span>
                <p className="text-xs text-slate-600 mt-1 ml-5">
                  {t.description}
                </p>
              </label>
            ))}
          </div>
        </div>

        {tmpl && (
          <div className="space-y-3 bg-white p-4 rounded border border-slate-200">
            <h3 className="font-medium">Paramètres</h3>
            {tmpl.params.map((p) => (
              <ParamField
                key={p.name}
                param={p}
                value={params[p.name]}
                onChange={(v) =>
                  setParams((prev) => ({ ...prev, [p.name]: v }))
                }
              />
            ))}

            <div className="pt-3 border-t border-slate-200">
              <label className="text-sm font-medium text-slate-700 block mb-1">
                Slug (répertoire)
              </label>
              <input
                type="text"
                value={slug}
                onChange={(e) => setSlug(e.target.value)}
                placeholder="mon-livre"
                className="w-full border border-slate-300 rounded px-3 py-1.5 font-mono text-sm"
              />
              <p className="text-xs text-slate-500 mt-1">
                Caracteres autorises : [a-z0-9_-]. Cree dans{' '}
                <code>~/Mes_Livres/{slug || '<slug>'}/</code>
              </p>
            </div>
          </div>
        )}

        <div className="flex justify-end gap-2 pt-2">
          <Link
            to="/projects"
            className="px-4 py-2 rounded bg-slate-100 hover:bg-slate-200 text-sm"
          >
            Annuler
          </Link>
          <button
            type="button"
            onClick={submit}
            disabled={creating || !slug || !tmpl}
            className={
              'px-4 py-2 rounded text-white text-sm font-medium ' +
              (creating || !slug || !tmpl
                ? 'bg-slate-300'
                : 'bg-blue-600 hover:bg-blue-700')
            }
          >
            {creating ? 'Création…' : '🆕 Créer le projet'}
          </button>
        </div>
      </section>
    </div>
  )
}

function ParamField({
  param: p,
  value,
  onChange,
}: {
  param: TemplateParamInfo
  value: unknown
  onChange: (v: unknown) => void
}) {
  if (p.type === 'bool') {
    return (
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={!!value}
          onChange={(e) => onChange(e.target.checked)}
        />
        <span>{p.label}</span>
        {p.description && (
          <span className="text-xs text-slate-500">— {p.description}</span>
        )}
      </label>
    )
  }
  if (p.type === 'select') {
    return (
      <div>
        <label className="text-sm font-medium text-slate-700 block mb-1">
          {p.label}
        </label>
        <select
          value={String(value ?? p.default)}
          onChange={(e) => onChange(e.target.value)}
          className="border border-slate-300 rounded px-2 py-1 text-sm"
        >
          {(p.choices ?? []).map((c) => (
            <option key={c} value={c}>
              {c}
            </option>
          ))}
        </select>
        {p.description && (
          <p className="text-xs text-slate-500 mt-1">{p.description}</p>
        )}
      </div>
    )
  }
  if (p.type === 'int') {
    return (
      <div>
        <label className="text-sm font-medium text-slate-700 block mb-1">
          {p.label}
        </label>
        <input
          type="number"
          min={p.min_value ?? undefined}
          max={p.max_value ?? undefined}
          value={typeof value === 'number' ? value : Number(p.default)}
          onChange={(e) => {
            const v = Number(e.target.value)
            onChange(Number.isNaN(v) ? p.default : v)
          }}
          className="w-24 border border-slate-300 rounded px-2 py-1 text-sm"
        />
        {p.description && (
          <p className="text-xs text-slate-500 mt-1">{p.description}</p>
        )}
      </div>
    )
  }
  // string
  return (
    <div>
      <label className="text-sm font-medium text-slate-700 block mb-1">
        {p.label}
      </label>
      <input
        type="text"
        value={typeof value === 'string' ? value : ''}
        onChange={(e) => onChange(e.target.value)}
        className="w-full border border-slate-300 rounded px-3 py-1.5 text-sm"
      />
      {p.description && (
        <p className="text-xs text-slate-500 mt-1">{p.description}</p>
      )}
    </div>
  )
}
