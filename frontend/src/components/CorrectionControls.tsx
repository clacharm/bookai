/** Etat de la session de correction.
 *  - false : pas de session en cours
 *  - 'interactive' : session normale (accept/reject/edit)
 *  - 'prescan' : analyse seule (envoie toutes les suggestions sans interaction) */
export type RunningMode = false | 'interactive' | 'prescan'

/** C1/C2 (v0.10) : mode de correction (miroir de CorrectionMode cote moteur). */
export type CorrectionModeId = 'orthographe' | 'style-leger' | 'reformulation'

interface Props {
  /** providers selectionnes (e.g. ['languagetool', 'macos']) */
  selectedProviders: string[]
  onProvidersChange: (s: string[]) => void
  /** C1 : mode de correction (orthographe vs style leger LLM) */
  correctionMode: CorrectionModeId
  onCorrectionModeChange: (m: CorrectionModeId) => void
  /** C3 : config LLM (modele Ollama + base_url). Vide = defaut moteur. */
  llmModel: string
  onLlmModelChange: (s: string) => void
  /** A4 : modeles Ollama installes (null = serveur injoignable / pas charge,
   *  on retombe alors sur un champ texte libre). */
  availableModels: string[] | null
  llmBaseUrl: string
  onLlmBaseUrlChange: (s: string) => void
  /** C3 : providers desactives en cours de session (signales par le serveur). */
  deadProviders: string[]
  picky: boolean
  onPickyChange: (b: boolean) => void
  scope: 'all' | 'paragraph-range'
  onScopeChange: (s: 'all' | 'paragraph-range') => void
  startParagraph: number
  onStartParagraphChange: (n: number) => void
  endParagraph: number
  onEndParagraphChange: (n: number) => void
  running: RunningMode
  onStart: () => void
  onStartPrescan: () => void
  onStop: () => void
  /** v0.5.3 : flush des corrections acceptees sans terminer la session.
   *  Le serveur ferme la session apres le flush (snapshot perime).
   *  Conserve pour compat ; remplace dans l'UI par "Reviser et appliquer". */
  onSaveNow: () => void
  /** v0.5.4 : ouvre la modale de revision des decisions en attente. */
  onReview: () => void
  /** v0.5.4 : nombre de decisions "accept" en attente d'application. */
  pendingCount: number
  /** Lot 4 : recompile auto apres N corrections acceptees */
  autoRecompile: boolean
  onAutoRecompileChange: (b: boolean) => void
  recompileEvery: number
  onRecompileEveryChange: (n: number) => void
  /** v0.5.2 : reset des decisions persistees (decisions.json) */
  onResetDecisions: () => void
}

const ALL_PROVIDERS: { id: string; label: string }[] = [
  { id: 'languagetool', label: 'LanguageTool' },
  { id: 'macos', label: 'macOS NSSpellChecker' },
  { id: 'local-llm', label: 'LLM local (Ollama)' },
]

export function CorrectionControls(p: Props) {
  const toggle = (id: string) => {
    if (p.selectedProviders.includes(id)) {
      p.onProvidersChange(p.selectedProviders.filter((x) => x !== id))
    } else {
      p.onProvidersChange([...p.selectedProviders, id])
    }
  }

  const isRunning = p.running !== false
  const noProviders = p.selectedProviders.length === 0

  return (
    <div className="border-b border-slate-200 bg-white px-4 py-3">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
        {/* Providers */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Providers :</span>
          {ALL_PROVIDERS.map((prov) => (
            <label key={prov.id} className="flex items-center gap-1 cursor-pointer">
              <input
                type="checkbox"
                checked={p.selectedProviders.includes(prov.id)}
                onChange={() => toggle(prov.id)}
                disabled={isRunning}
              />
              <span>{prov.label}</span>
            </label>
          ))}
        </div>

        {/* C1 : mode de correction */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Mode :</span>
          <select
            value={p.correctionMode}
            onChange={(e) =>
              p.onCorrectionModeChange(e.target.value as CorrectionModeId)
            }
            disabled={isRunning}
            className="border border-slate-300 rounded px-1.5 py-0.5 disabled:bg-slate-100"
            title="Orthographe : orthographe + grammaire. Style léger : reformulations stylistiques via LLM (nécessite le provider LLM local)."
          >
            <option value="orthographe">Orthographe &amp; grammaire</option>
            <option value="style-leger">Style léger (LLM)</option>
            <option value="reformulation">Reformulation (LLM)</option>
          </select>
          {p.correctionMode !== 'orthographe' &&
            !p.selectedProviders.includes('local-llm') && (
              <span className="text-amber-600" title="Les modes style et reformulation nécessitent le provider LLM local">
                ⚠ cocher « LLM local »
              </span>
            )}
        </div>

        {/* C3 : config LLM (visible quand le provider LLM local est actif) */}
        {p.selectedProviders.includes('local-llm') && (
          <div className="flex items-center gap-2 text-xs">
            <span className="text-slate-500 font-medium">LLM :</span>
            {p.availableModels && p.availableModels.length > 0 ? (
              <select
                value={p.llmModel}
                onChange={(e) => p.onLlmModelChange(e.target.value)}
                disabled={isRunning}
                className="border border-slate-300 rounded px-1.5 py-0.5 font-mono disabled:bg-slate-100 max-w-44"
                title="Modèles Ollama installés sur le serveur"
              >
                <option value="">— défaut moteur —</option>
                {p.availableModels.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={p.llmModel}
                onChange={(e) => p.onLlmModelChange(e.target.value)}
                disabled={isRunning}
                placeholder="qwen2.5:7b"
                className="w-32 border border-slate-300 rounded px-1.5 py-0.5 font-mono disabled:bg-slate-100"
                title="Modèle Ollama (serveur injoignable : saisie libre). Vide = défaut du moteur."
              />
            )}
            <input
              type="text"
              value={p.llmBaseUrl}
              onChange={(e) => p.onLlmBaseUrlChange(e.target.value)}
              disabled={isRunning}
              placeholder="http://localhost:11434"
              className="w-44 border border-slate-300 rounded px-1.5 py-0.5 font-mono disabled:bg-slate-100"
              title="URL du serveur Ollama. Vide = défaut (http://localhost:11434)."
            />
            {p.deadProviders.includes('local-llm') ? (
              <span
                className="text-red-600 font-medium"
                title="Le provider LLM a été désactivé (serveur injoignable ?)"
              >
                ● mort
              </span>
            ) : (
              isRunning && <span className="text-green-600" title="Provider actif">● actif</span>
            )}
          </div>
        )}

        {/* Picky */}
        <label className="flex items-center gap-1 text-xs cursor-pointer">
          <input
            type="checkbox"
            checked={p.picky}
            onChange={(e) => p.onPickyChange(e.target.checked)}
            disabled={isRunning}
          />
          <span>
            <strong>Picky</strong>{' '}
            <span className="text-slate-500">
              (règles strictes en plus : typographie, espaces, tournures)
            </span>
          </span>
        </label>

        {/* Auto-recompile apres N corrections acceptees */}
        <label className="flex items-center gap-1 text-xs cursor-pointer">
          <input
            type="checkbox"
            checked={p.autoRecompile}
            onChange={(e) => p.onAutoRecompileChange(e.target.checked)}
            disabled={isRunning}
          />
          <span>
            Recompile auto après{' '}
            <input
              type="number"
              min={1}
              max={100}
              value={p.recompileEvery}
              onChange={(e) => {
                const v = Number(e.target.value)
                p.onRecompileEveryChange(Number.isNaN(v) || v < 1 ? 10 : v)
              }}
              disabled={isRunning || !p.autoRecompile}
              className="w-12 border border-slate-300 rounded px-1 disabled:bg-slate-100"
            />{' '}
            corrections acceptées
          </span>
        </label>

        {/* Scope */}
        <div className="flex items-center gap-2 text-xs">
          <span className="text-slate-500 font-medium">Scope :</span>
          <label className="flex items-center gap-1 cursor-pointer">
            <input
              type="radio"
              name="scope"
              checked={p.scope === 'all'}
              onChange={() => p.onScopeChange('all')}
              disabled={isRunning}
            />
            <span>Tout le fichier</span>
          </label>
          <label className="flex items-center gap-1 cursor-pointer">
            <input
              type="radio"
              name="scope"
              checked={p.scope === 'paragraph-range'}
              onChange={() => p.onScopeChange('paragraph-range')}
              disabled={isRunning}
            />
            <span>Paragraphes :</span>
            <input
              type="number"
              min={0}
              value={p.startParagraph}
              onChange={(e) => {
                const v = Number(e.target.value)
                p.onStartParagraphChange(Number.isNaN(v) || v < 0 ? 0 : v)
              }}
              disabled={isRunning || p.scope !== 'paragraph-range'}
              className="w-16 border border-slate-300 rounded px-1 disabled:bg-slate-100"
            />
            <span>à</span>
            <input
              type="number"
              min={-1}
              value={p.endParagraph}
              onChange={(e) => {
                const v = Number(e.target.value)
                p.onEndParagraphChange(Number.isNaN(v) ? -1 : v)
              }}
              disabled={isRunning || p.scope !== 'paragraph-range'}
              className="w-16 border border-slate-300 rounded px-1 disabled:bg-slate-100"
            />
            <span className="text-slate-400">(-1 = jusqu'à la fin)</span>
          </label>
        </div>

        {/* Reset des decisions persistees */}
        <button
          type="button"
          onClick={p.onResetDecisions}
          disabled={isRunning}
          className="text-xs px-2 py-1 rounded bg-slate-100 hover:bg-amber-100 text-slate-600 hover:text-amber-700 border border-slate-300 disabled:opacity-40 disabled:cursor-not-allowed"
          title="Supprime .latex-correct/decisions.json. Les suggestions deja rejetees seront a nouveau proposees."
        >
          🗑 Oublier les rejets
        </button>

        <div className="ml-auto flex items-center gap-2">
          {!isRunning ? (
            <>
              <button
                type="button"
                onClick={p.onStartPrescan}
                disabled={noProviders}
                className={
                  'px-3 py-1.5 rounded text-sm font-medium border ' +
                  (noProviders
                    ? 'bg-slate-100 text-slate-400 border-slate-200'
                    : 'bg-purple-100 text-purple-800 border-purple-300 hover:bg-purple-200')
                }
                title="Analyse tout le fichier sans interaction : voir toutes les suggestions dans la mini-map et le source."
              >
                🔍 Analyse seule
              </button>
              <button
                type="button"
                onClick={p.onStart}
                disabled={noProviders}
                className={
                  'px-4 py-1.5 rounded text-sm font-medium ' +
                  (noProviders
                    ? 'bg-slate-200 text-slate-400'
                    : 'bg-blue-600 text-white hover:bg-blue-700')
                }
              >
                ▶ Lancer la correction
              </button>
            </>
          ) : (
            <>
              {p.running === 'interactive' && p.pendingCount > 0 && (
                <button
                  type="button"
                  onClick={p.onReview}
                  className="px-3 py-1.5 rounded text-sm bg-green-600 text-white hover:bg-green-700"
                  title="Reviser les corrections acceptees avant ecriture, puis appliquer"
                >
                  📋 Réviser et appliquer ({p.pendingCount})
                </button>
              )}
              <button
                type="button"
                onClick={p.onStop}
                className="px-4 py-1.5 rounded text-sm font-medium bg-red-600 text-white hover:bg-red-700"
              >
                ■ Arrêter{p.running === 'prescan' ? " l'analyse" : ''}
              </button>
            </>
          )}
        </div>
      </div>
    </div>
  )
}
