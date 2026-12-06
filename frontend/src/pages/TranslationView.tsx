import { useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router'
import { PageHeader, Button, LoadingBlock } from '../components/ui'
import { UnitRowView, type ModelOption, type ReviewProps } from '../components/TranslationUnitEditor'
import { ParallelReader } from '../components/ParallelReader'
import { aiError } from '../lib/readingApi'
import {
  buildTranslation,
  ceilingFor,
  compareEstimates,
  fetchLiveModels,
  fetchTranslationModels,
  fetchTranslationStatus,
  fetchUnits,
  startTranslation,
  stopTranslation,
  saveGlossary,
  saveStyle,
  type EstimateRow,
  type RunResult,
  type Untranslated,
  usd,
} from '../lib/translationApi'
import { openPdf } from '../lib/api'

const LANGS = [
  ['fr', 'Français'],
  ['en', 'Anglais'],
  ['de', 'Allemand'],
  ['es', 'Espagnol'],
  ['it', 'Italien'],
] as const

const tokens = (n: number | undefined) => (n ?? 0).toLocaleString('fr')

const priceText = (input: number | null | undefined, output: number | null | undefined) =>
  input != null && output != null ? `${input} $ / ${output} $ par Mtok` : 'tarif inconnu'

/** Traduction du projet : modèle (profil + modèle au choix, avec liens), comparatif des coûts et plafond,
 *  glossaire et style, traduction par chapitre, revue côte à côte, copie traduite. */
export default function TranslationView() {
  const { slug } = useParams<{ slug: string }>()
  const qc = useQueryClient()
  const [lang, setLang] = useState('fr')
  const [profileId, setProfileId] = useState('')
  const [model, setModel] = useState('')
  const [fallbacks, setFallbacks] = useState<string[]>([])
  const [ceiling, setCeiling] = useState('')
  const [mark, setMark] = useState<Untranslated | null>(null)
  const [prices, setPrices] = useState({ input: '', output: '' })
  const [selected, setSelected] = useState<string[]>([])
  const [comparison, setComparison] = useState<{ basis: string; rows: EstimateRow[] } | null>(null)
  const [runEstimate, setRunEstimate] = useState<number | null>(null)
  const [busy, setBusy] = useState<string | null>(null)
  const [message, setMessage] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reviewFile, setReviewFile] = useState<string | null>(null)
  const [reviewMode, setReviewMode] = useState<'lecture' | 'liste'>(() => {
    try {
      return localStorage.getItem('bookai.translation.review') === 'liste' ? 'liste' : 'lecture'
    } catch {
      return 'lecture'
    }
  })
  const chooseMode = (mode: 'lecture' | 'liste') => {
    setReviewMode(mode)
    try {
      localStorage.setItem('bookai.translation.review', mode)
    } catch {
      // stockage indisponible : le choix vaut pour cette visite
    }
  }

  const models = useQuery({ queryKey: ['translation-models'], queryFn: fetchTranslationModels })
  const status = useQuery({
    queryKey: ['translation', slug, lang],
    queryFn: () => fetchTranslationStatus(slug!, lang),
    enabled: !!slug,
    // pendant une traduction (tâche de fond) : avancement relu toutes les 1,5 s
    refetchInterval: (q) => (q.state.data?.job?.state === 'en cours' ? 1500 : false),
  })
  const profiles = useMemo(() => models.data?.profiles ?? [], [models.data])
  const profile = profiles.find((p) => p.id === profileId)
  const live = useQuery({
    queryKey: ['translation-live-models', profileId],
    queryFn: () => fetchLiveModels(profileId),
    enabled: !!profile && profile.key_set,
    retry: false,
    staleTime: 5 * 60 * 1000,
  })
  useEffect(() => {
    if (!profileId && profiles.length) setProfileId((profiles.find((p) => p.key_set && p.model) ?? profiles[0]!).id)
  }, [profiles, profileId])
  useEffect(() => {
    setModel(profile?.model ?? '')
  }, [profile?.id, profile?.model])

  const options = useMemo<ModelOption[]>(() => {
    const out: ModelOption[] = []
    const add = (o: ModelOption) => {
      if (o.id && !out.some((x) => x.id === o.id)) out.push(o)
    }
    if (profile?.provider === 'anthropic') {
      for (const m of models.data?.claude ?? []) add({ id: m.model, label: m.label, price: priceText(m.input_price, m.output_price) })
    }
    if (profile?.model) add({ id: profile.model, label: profile.model, price: priceText(profile.input_price, profile.output_price) })
    for (const m of live.data?.models ?? []) add({ id: m.id, label: m.label || m.id, price: priceText(m.input_price, m.output_price) })
    return out
  }, [profile, models.data, live.data])

  const files = useMemo(() => (selected.length ? [...selected].sort() : null), [selected])
  const option = options.find((o) => o.id === model)
  /** Modèle payant hors barème : l'auteur saisit ses tarifs (jamais d'estimation à 0 $ par défaut). */
  const needsPrices = profile?.provider !== 'ollama' && !!option && option.price === 'tarif inconnu'
  const given =
    needsPrices && prices.input !== '' && prices.output !== ''
      ? { input_price: Number(prices.input), output_price: Number(prices.output) }
      : {}
  /** Ce sur quoi porte une estimation : profil, langue, sélection, tarifs saisis (le modèle se choisit dans le tableau). */
  const basis = `${profileId}|${lang}|${files?.join(',') ?? '*'}|${JSON.stringify(given)}`
  const rows = comparison?.basis === basis ? comparison.rows : null
  const current = rows?.find((r) => r.model === model && !r.error) ?? null
  const ceilingValue = Number(ceiling.replace(',', '.'))
  const ceilingOk = ceiling.trim() !== '' && Number.isFinite(ceilingValue) && ceilingValue >= 0
  const canRun = !!current && (current.units ?? 0) > 0 && ceilingOk && busy === null
  const fallbackModels = models.data?.claude.find((c) => c.model === model)?.fallbacks ?? []
  const labelOf = (id: string) => options.find((o) => o.id === id)?.label ?? id

  const choose = (id: string, from: EstimateRow[] | null = rows) => {
    setModel(id)
    const row = from?.find((r) => r.model === id && !r.error)
    setCeiling(row ? String(row.local ? 0 : ceilingFor(row.usd ?? 0)) : '')
  }

  const act = async (name: string, fn: () => Promise<void>) => {
    setBusy(name)
    setError(null)
    setMessage(null)
    try {
      await fn()
    } catch (e) {
      setError(aiError(e))
    } finally {
      setBusy(null)
      qc.invalidateQueries({ queryKey: ['translation', slug, lang] })
      qc.invalidateQueries({ queryKey: ['translation-document', slug, lang] })
      qc.invalidateQueries({ queryKey: ['translation-units', slug, lang] })
    }
  }

  // fin d'une traduction en tâche de fond : la revue et la lecture relisent les paragraphes enregistrés
  const jobState = status.data?.job?.state
  const wasRunning = useRef(false)
  useEffect(() => {
    const now = jobState === 'en cours'
    if (wasRunning.current && !now) {
      qc.invalidateQueries({ queryKey: ['translation-document', slug, lang] })
      qc.invalidateQueries({ queryKey: ['translation-units', slug, lang] })
    }
    wasRunning.current = now
  }, [jobState, qc, slug, lang])

  if (!slug) return null
  if (status.isLoading || models.isLoading) return <LoadingBlock />
  const st = status.data
  const running = st?.job?.state === 'en cours'
  // Chapitre lu : celui choisi, sinon le premier qui a déjà des traductions, sinon le premier.
  const reading = reviewFile ?? st?.files.find((f) => f.done > 0)?.file ?? st?.files[0]?.file ?? null
  const total = st?.files.reduce((a, f) => a + f.units, 0) ?? 0
  const done = st?.files.reduce((a, f) => a + f.done, 0) ?? 0
  const links = profile ? models.data?.providers[profile.provider] : undefined

  return (
    <div className="p-6 max-w-6xl mx-auto">
      <PageHeader
        back={{ to: `/projects/${slug}`, label: slug }}
        title="Traduction"
        subtitle={
          <>
            {st?.source_lang} → {lang} · {done}/{total} paragraphes traduits · dépensé {usd(st?.spent_usd ?? 0)} ·{' '}
            <code>{st?.main}</code> → <code>{st?.pdf}</code>, à côté de <code>{st?.original_pdf}</code>
          </>
        }
        actions={
          <>
            <select value={lang} onChange={(e) => setLang(e.target.value)} className="border rounded px-2 py-1 text-sm">
              {LANGS.map(([code, label]) => (
                <option key={code} value={code}>
                  {label}
                </option>
              ))}
            </select>
            <select
              aria-label="Paragraphes non traduits"
              title="Paragraphes pas encore traduits : laissés dans la langue d'origine, avec cette marque"
              value={mark ?? st?.untranslated ?? 'couleur'}
              onChange={(e) => setMark(e.target.value as Untranslated)}
              className="border rounded px-2 py-1 text-sm"
            >
              <option value="couleur">Non traduit : en couleur</option>
              <option value="marge">Non traduit : « VO » en marge</option>
              <option value="aucun">Non traduit : sans marque</option>
            </select>
            <Button
              variant="dark"
              loading={busy === 'build'}
              onClick={() =>
                act('build', async () => {
                  const r = await buildTranslation(slug, lang, { compile: true, untranslated: mark ?? undefined })
                  const head = r.compiled
                    ? `${r.pdf} compilé (${r.duration_seconds.toFixed(0)} s)`
                    : `Compilation de ${r.main} échouée`
                  setMessage(
                    `${head} : ${r.translated} paragraphes traduits, ${r.missing} encore dans la langue d'origine` +
                      (r.warnings.length ? ` — ${r.warnings.join(' ; ')}` : ''),
                  )
                  if (!r.compiled && r.log_tail) setError(r.log_tail)
                  qc.invalidateQueries({ queryKey: ['projects'] })
                  qc.invalidateQueries({ queryKey: ['project', slug] })
                })
              }
            >
              Générer et compiler {st?.pdf}
            </Button>
            {st?.pdf_exists && (
              <Button onClick={() => void openPdf(slug, st.pdf)} title="Ouvrir le PDF traduit">
                📄 {st.pdf}
              </Button>
            )}
            <Button to={`/projects/${slug}/translate/compare?lang=${encodeURIComponent(lang)}`} variant="primary">
              Comparer les PDF
            </Button>
          </>
        }
      />
      {st?.old_copy && (
        <div className="mb-3 p-2 rounded border border-amber-300 bg-amber-50 text-amber-800 text-xs">
          La traduction est maintenant dans le projet ({st.main}, traduction/{lang}/). L'ancienne copie séparée{' '}
          <code>{st.old_copy}</code> n'est plus mise à jour : elle est conservée, supprimez-la si elle ne sert plus.
        </div>
      )}
      {error && <div className="mb-3 p-3 rounded border border-red-300 bg-red-50 text-red-700 text-sm">{error}</div>}
      {message && <div className="mb-3 p-3 rounded border border-green-300 bg-green-50 text-green-800 text-sm">{message}</div>}

      <div className="grid gap-4 lg:grid-cols-2 mb-6">
        <section className="p-4 rounded border border-slate-200" aria-label="Modèle et coût">
          <h2 className="font-semibold mb-2">Modèle et coût</h2>
          <div className="grid grid-cols-[auto_1fr] gap-x-2 gap-y-1.5 items-center text-sm mb-2">
            <label htmlFor="tr-profile" className="text-slate-600">
              Profil
            </label>
            <div className="flex flex-wrap gap-2 items-center">
              <select
                id="tr-profile"
                value={profileId}
                onChange={(e) => setProfileId(e.target.value)}
                className="border rounded px-2 py-1"
              >
                {profiles.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.label}
                    {p.key_set ? '' : ' (sans clé)'}
                  </option>
                ))}
              </select>
              <Link to="/settings" className="underline text-slate-600">
                Réglages → IA
              </Link>
              {links?.keys && (
                <a href={links.keys} target="_blank" rel="noreferrer" className="underline text-slate-600">
                  clés
                </a>
              )}
              {links?.pricing && (
                <a href={links.pricing} target="_blank" rel="noreferrer" className="underline text-slate-600">
                  tarifs
                </a>
              )}
              {links?.models && (
                <a href={links.models} target="_blank" rel="noreferrer" className="underline text-slate-600">
                  modèles
                </a>
              )}
            </div>
            <label htmlFor="tr-model" className="text-slate-600">
              Modèle
            </label>
            <select id="tr-model" value={model} onChange={(e) => choose(e.target.value)} className="border rounded px-2 py-1">
              {options.map((o) => (
                <option key={o.id} value={o.id}>
                  {o.label} — {o.price}
                  {o.id === profile?.model ? ' (profil)' : ''}
                </option>
              ))}
            </select>
          </div>
          {needsPrices && (
            <div className="flex flex-wrap items-center gap-1 text-xs mb-2">
              <span className="text-amber-700">Tarif inconnu pour ce modèle : saisissez-le ($ par million de tokens)</span>
              <input
                aria-label="Tarif entrée"
                type="number"
                min={0}
                step={0.01}
                value={prices.input}
                onChange={(e) => setPrices((p) => ({ ...p, input: e.target.value }))}
                placeholder="entrée"
                className="w-20 border rounded px-1"
              />
              <input
                aria-label="Tarif sortie"
                type="number"
                min={0}
                step={0.01}
                value={prices.output}
                onChange={(e) => setPrices((p) => ({ ...p, output: e.target.value }))}
                placeholder="sortie"
                className="w-20 border rounded px-1"
              />
            </div>
          )}
          <p className="text-xs text-slate-500 mb-2">
            {profile?.provider === 'ollama'
              ? 'Local et gratuit : rien ne quitte cet ordinateur.'
              : `Même clé que le profil « ${profile?.label ?? ''} ».`}{' '}
            {live.isError && `Liste des modèles de la clé indisponible : ${aiError(live.error)}.`}
            {fallbackModels.length > 0 && ` Si le modèle refuse un passage : ${fallbackModels.map(labelOf).join(', ')}.`}
          </p>

          <div className="flex flex-wrap items-center gap-2 mb-2">
            <Button
              loading={busy === 'estimate'}
              disabled={!profileId || !model}
              onClick={() =>
                act('estimate', async () => {
                  const r = await compareEstimates(slug, { lang, profile_id: profileId, model, files, ...given })
                  setComparison({ basis, rows: r.estimates })
                  choose(model, r.estimates)
                })
              }
            >
              Estimer
            </Button>
            <span className="text-xs text-slate-500">
              {files ? `${files.length} fichier(s) choisi(s) ci-dessous` : 'tout le livre (cochez des chapitres pour réduire)'}
            </span>
          </div>
          {rows && (
            <table className="w-full text-xs border-collapse mb-2">
              <thead>
                <tr className="text-left text-slate-500 border-b">
                  <th className="py-1">Modèle</th>
                  <th className="text-right">Entrée</th>
                  <th className="text-right">Sortie</th>
                  <th className="text-right">Coût estimé</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr
                    key={r.model}
                    className={`border-b border-slate-100 ${r.model === model ? 'bg-blue-50' : ''} ${r.error ? '' : 'cursor-pointer'}`}
                    onClick={() => !r.error && choose(r.model)}
                  >
                    <td className="py-1">
                      <label className="flex items-center gap-1">
                        <input
                          type="radio"
                          name="tr-model-choice"
                          checked={r.model === model}
                          disabled={!!r.error}
                          onChange={() => choose(r.model)}
                        />
                        {r.label}
                        {r.current && <span className="text-slate-400"> (profil)</span>}
                      </label>
                    </td>
                    {r.error ? (
                      <td colSpan={3} className="text-amber-700">
                        {r.error}
                      </td>
                    ) : (
                      <>
                        <td className="text-right tabular-nums">{tokens(r.input_tokens)}</td>
                        <td className="text-right tabular-nums">~{tokens(r.output_tokens)}</td>
                        <td className="text-right tabular-nums font-medium">{r.local ? 'gratuit' : usd(r.usd ?? 0)}</td>
                      </>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {rows && rows[0] && !rows[0].error && (
            <p className="text-xs text-slate-500 mb-2">
              {rows[0].units} paragraphes restants ({rows[0].words} mots), {rows[0].batches} lot(s). Tokens comptés
              largement : le coût réel est en général plus bas.
            </p>
          )}
          <div className="flex flex-wrap items-center gap-2">
            <label className="text-sm" htmlFor="tr-ceiling">
              Plafond
            </label>
            <input
              id="tr-ceiling"
              type="number"
              min={0}
              step={0.01}
              value={ceiling}
              onChange={(e) => setCeiling(e.target.value)}
              placeholder="estimer d'abord"
              className="w-24 border rounded px-1 py-0.5 text-sm"
            />
            <span className="text-sm">$</span>
            <Button
              variant="primary"
              loading={busy === 'run'}
              disabled={!canRun || running}
              title={canRun ? undefined : 'Estimez le coût pour ce modèle et cette sélection, puis fixez un plafond'}
              onClick={() =>
                act('run', async () => {
                  await startTranslation(slug, {
                    lang,
                    profile_id: profileId,
                    model,
                    ...given,
                    files,
                    max_usd: ceilingValue,
                    fallbacks,
                  })
                  setRunEstimate(current?.usd ?? null)
                  setComparison(null)
                })
              }
            >
              Traduire
            </Button>
            {current && ceilingOk && !current.local && ceilingValue < (current.usd ?? 0) && (
              <span className="text-xs text-amber-700">plafond sous l'estimation : arrêt au plafond</span>
            )}
          </div>
          <RunPanel
            job={running ? (st?.job ?? null) : null}
            last={st?.last_run ?? null}
            estimated={runEstimate}
            labelOf={labelOf}
            onStop={() => act('stop', async () => void (await stopTranslation(slug, lang)))}
            stopping={busy === 'stop'}
          />
          {profiles.length > 1 && (
            <details className="text-xs text-slate-600 mt-2">
              <summary className="cursor-pointer">Autres profils en repli</summary>
              {profiles
                .filter((p) => p.id !== profileId)
                .map((p) => (
                  <label key={p.id} className="mr-3 whitespace-nowrap">
                    <input
                      type="checkbox"
                      checked={fallbacks.includes(p.id)}
                      onChange={(e) =>
                        setFallbacks((f) => (e.target.checked ? [...f, p.id] : f.filter((x) => x !== p.id)))
                      }
                    />{' '}
                    {p.label}
                  </label>
                ))}
            </details>
          )}
          <details className="text-xs text-slate-600 mt-2">
            <summary className="cursor-pointer">Modèles conseillés</summary>
            <ul className="mt-1 space-y-0.5">
              {models.data?.claude.map((m) => (
                <li key={m.model}>
                  <b>{m.label}</b> ({m.model}) : {m.note}
                  {m.input_price != null && ` — ${m.input_price} $ / ${m.output_price} $ par Mtok (${m.prices_date})`}
                </li>
              ))}
              {models.data?.local.map((m) => (
                <li key={m.model}>
                  <b>{m.label}</b> (Ollama, {m.size_gb} Go) :{' '}
                  <a href={m.link} target="_blank" rel="noreferrer" className="underline">
                    {m.model}
                  </a>
                </li>
              ))}
              {models.data?.providers.ollama?.models && (
                <li>
                  Autres modèles locaux :{' '}
                  <a href={models.data.providers.ollama.models} target="_blank" rel="noreferrer" className="underline">
                    bibliothèque Ollama
                  </a>
                </li>
              )}
            </ul>
          </details>
        </section>
        <GlossaryStyle
          glossary={st?.glossary ?? ''}
          style={st?.style ?? ''}
          onSave={(g, s) =>
            act('save', async () => {
              await saveGlossary(slug, lang, g)
              await saveStyle(slug, lang, s)
              setMessage('Glossaire et fiche de style enregistrés')
            })
          }
          saving={busy === 'save'}
        />
      </div>

      <section className="mb-6">
        <div className="flex flex-wrap items-center gap-2 mb-2">
          <h2 className="font-semibold mr-2">Chapitres</h2>
          <span className="text-xs text-slate-500">
            Cochez les chapitres à traduire (aucun : tout le livre), puis « Estimer » dans « Modèle et coût ».
          </span>
        </div>
        <table className="w-full text-sm border-collapse">
          <thead>
            <tr className="text-left text-slate-500 border-b">
              <th className="py-1 w-8"></th>
              <th>Fichier</th>
              <th className="text-right">Mots</th>
              <th className="w-1/3">Avancement</th>
              <th></th>
            </tr>
          </thead>
          <tbody>
            {st?.files.map((f) => (
              <tr key={f.file} className="border-b border-slate-100">
                <td className="py-1">
                  <input
                    type="checkbox"
                    aria-label={`Choisir ${f.file}`}
                    checked={selected.includes(f.file)}
                    onChange={(e) =>
                      setSelected((s) => (e.target.checked ? [...s, f.file] : s.filter((x) => x !== f.file)))
                    }
                  />
                </td>
                <td className="font-mono text-xs">{f.file}</td>
                <td className="text-right tabular-nums">{f.words}</td>
                <td>
                  <div className="flex items-center gap-2">
                    <div className="h-2 flex-1 bg-slate-100 rounded overflow-hidden">
                      <div className="h-2 bg-green-500" style={{ width: `${(100 * f.done) / Math.max(1, f.units)}%` }} />
                    </div>
                    <span className="text-xs tabular-nums whitespace-nowrap">
                      {f.done}/{f.units}
                      {f.relu ? ` · ${f.relu} relus` : ''}
                      {f.a_revoir ? ` · ${f.a_revoir} à revoir` : ''}
                    </span>
                  </div>
                </td>
                <td className="text-right">
                  <Button
                    size="xs"
                    variant={reading === f.file ? 'dark' : 'ghost'}
                    onClick={() => setReviewFile(f.file)}
                  >
                    Lire
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>

      {reading && (
        <section className="mb-6">
          <div className="flex items-center gap-2 mb-2" role="tablist" aria-label="Affichage de la revue">
            <h2 className="font-semibold mr-2">Revue</h2>
            {(
              [
                ['lecture', 'Lecture côte à côte'],
                ['liste', 'Liste des paragraphes'],
              ] as const
            ).map(([mode, label]) => (
              <Button
                key={mode}
                size="xs"
                role="tab"
                aria-selected={reviewMode === mode}
                variant={reviewMode === mode ? 'dark' : 'secondary'}
                onClick={() => chooseMode(mode)}
              >
                {label}
              </Button>
            ))}
            <Button size="xs" variant="ghost" to={`/projects/${slug}/translate/compare?lang=${encodeURIComponent(lang)}`}>
              PDF côte à côte
            </Button>
          </div>
          {reviewMode === 'lecture' ? (
            <ParallelReader
              slug={slug}
              lang={lang}
              file={reading}
              files={st?.files ?? []}
              onFile={setReviewFile}
              profileId={profileId}
              model={model}
              prices={given}
              options={options}
              sourceLang={st?.source_lang ?? 'en'}
              sites={models.data?.sites ?? {}}
              onChanged={() => qc.invalidateQueries({ queryKey: ['translation', slug, lang] })}
            />
          ) : (
            <Review
              slug={slug}
              lang={lang}
              file={reading}
              profileId={profileId}
              model={model}
              prices={given}
              options={options}
              sourceLang={st?.source_lang ?? 'en'}
              sites={models.data?.sites ?? {}}
              onChanged={() => qc.invalidateQueries({ queryKey: ['translation', slug, lang] })}
            />
          )}
        </section>
      )}
    </div>
  )
}

function GlossaryStyle(props: {
  glossary: string
  style: string
  saving: boolean
  onSave: (glossary: string, style: string) => void
}) {
  const [g, setG] = useState(props.glossary)
  const [s, setS] = useState(props.style)
  useEffect(() => setG(props.glossary), [props.glossary])
  useEffect(() => setS(props.style), [props.style])
  return (
    <section className="p-4 rounded border border-slate-200">
      <h2 className="font-semibold mb-2">Glossaire et fiche de style</h2>
      <p className="text-xs text-slate-500 mb-1">
        Priorité : glossaire, puis fiche de style, puis choix du modèle. Seuls les termes présents dans un lot sont envoyés.
      </p>
      <textarea
        value={g}
        onChange={(e) => setG(e.target.value)}
        rows={6}
        className="w-full font-mono text-xs border rounded p-1 mb-2"
        aria-label="Glossaire (TOML)"
      />
      <textarea
        value={s}
        onChange={(e) => setS(e.target.value)}
        rows={5}
        className="w-full font-mono text-xs border rounded p-1 mb-2"
        aria-label="Fiche de style"
      />
      <Button loading={props.saving} onClick={() => props.onSave(g, s)}>
        Enregistrer
      </Button>
    </section>
  )
}

function Review(props: ReviewProps) {
  const { slug, lang, file } = props
  const units = useQuery({
    queryKey: ['translation-units', slug, lang, file],
    queryFn: () => fetchUnits(slug, lang, file),
  })
  if (units.isLoading) return <LoadingBlock />
  return (
    <section>
      <h2 className="font-semibold mb-2">
        Revue : <code className="text-sm">{file}</code>
      </h2>
      <div className="space-y-2">
        {units.data?.units.map((u) => (
          <UnitRowView key={u.key} row={u} {...props} onSaved={() => (units.refetch(), props.onChanged())} />
        ))}
      </div>
    </section>
  )
}


/** Suivi des traductions : la tâche en cours (lot n/N, paragraphes, coût, modèle, arrêt), sinon
 *  « Aucune traduction en cours » et le bilan de la dernière exécution (refus et modèle de remplacement). */
function RunPanel(props: {
  job: Partial<RunResult> | null
  last: RunResult | null
  estimated: number | null
  labelOf: (model: string) => string
  onStop: () => void
  stopping: boolean
}) {
  const { job, last, labelOf } = props
  const when = (iso?: string) =>
    iso ? new Date(iso).toLocaleString('fr', { dateStyle: 'short', timeStyle: 'short' }) : '?'
  if (job) {
    const total = job.total_batches ?? 0
    const pct = total ? Math.round((100 * Math.max(0, (job.batch ?? 1) - 1)) / total) : 0
    return (
      <div className="mt-2 text-sm p-2 rounded border border-blue-300 bg-blue-50" role="status" aria-live="polite">
        <div className="flex items-center gap-2 flex-wrap">
          <b>Traduction en cours</b>
          <span>
            lot {job.batch || '…'}/{total || '…'} · {job.translated ?? 0} paragraphes traduits · {usd(job.usd ?? 0)} ·{' '}
            {job.current_model ? labelOf(job.current_model) : ''}
          </span>
          <Button size="xs" variant="danger" className="ml-auto" loading={props.stopping} onClick={props.onStop}>
            Arrêter après ce lot
          </Button>
        </div>
        <div className="h-1.5 mt-1 bg-blue-100 rounded overflow-hidden">
          <div className="h-1.5 bg-blue-500 transition-all" style={{ width: `${pct}%` }} />
        </div>
        {(job.events ?? []).filter((e) => e.refused_by.length).map((e) => (
          <div key={e.lot} className="text-xs text-amber-800">
            {e.text}
          </div>
        ))}
      </div>
    )
  }
  return (
    <div className="mt-2 text-sm p-2 rounded border border-slate-200 bg-slate-50" role="status">
      <b>Aucune traduction en cours.</b>{' '}
      {!last ? (
        <span className="text-slate-500">Pas encore de traduction lancée pour cette langue.</span>
      ) : (
        <>
          <span>
            Dernière exécution : {when(last.started)} → {when(last.ended)} ·{' '}
            {Object.entries(last.tally)
              .map(([m, n]) => `${labelOf(m)} : ${n}`)
              .join(', ') || 'aucun paragraphe traduit'}{' '}
            · {last.translated} traduits, {last.invalid} à revoir, {last.missing} sans réponse · coût réel{' '}
            <b>{usd(last.usd)}</b>
            {props.estimated != null && ` (estimé ${usd(props.estimated)})`}.
          </span>
          {last.state === 'arrêté' && <span className="text-amber-700"> Arrêt : {last.stopped}.</span>}
          {last.state === 'erreur' && <span className="text-red-700"> Erreur : {last.error}.</span>}
          {last.events.some((e) => e.refused_by.length) && (
            <ul className="mt-1 text-xs text-amber-800 list-disc pl-5">
              {last.events
                .filter((e) => e.refused_by.length)
                .map((e) => (
                  <li key={e.lot}>{e.text}</li>
                ))}
            </ul>
          )}
          {last.problems.length > 0 && (
            <div className="text-xs text-slate-500 mt-1">
              À revoir (LaTeX qui ne compilerait pas) : {last.problems.slice(0, 3).join(' ; ')}
              {last.problems.length > 3 ? ' …' : ''}
            </div>
          )}
        </>
      )}
    </div>
  )
}
