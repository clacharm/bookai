import { useEffect, useRef } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { useToast } from '../hooks/useToast'
import { fetchSocleStartup } from '../lib/api'

const SEEN_KEY = 'bookai.startupSync'

/** Synchronisation du socle lancée au démarrage du serveur (pull, projets
 *  manquants, inventaire) : signale ce qui a été récupéré, une fois par
 *  démarrage du serveur et par onglet. Ne rend rien. */
export function StartupSyncNotice() {
  const toast = useToast()
  const qc = useQueryClient()
  const api = useRef({ toast, qc })
  api.current = { toast, qc }

  useEffect(() => {
    let cancelled = false
    let tries = 0
    const tick = async () => {
      try {
        const s = await fetchSocleStartup()
        if (cancelled) return
        if (s.status === 'running') {
          if (tries++ < 60) window.setTimeout(() => void tick(), 1500)
          return
        }
        if (s.status === 'skipped') return
        let seen: string | null = null
        try {
          seen = sessionStorage.getItem(SEEN_KEY)
        } catch {
          /* pas de stockage */
        }
        if (seen === s.started_at) return
        try {
          sessionStorage.setItem(SEEN_KEY, s.started_at)
        } catch {
          /* pas de stockage */
        }
        const { toast: t, qc: client } = api.current
        if (s.status === 'error') {
          t.warning(`Socle : synchronisation échouée (${s.error ?? 'erreur'})`)
          return
        }
        const restored = s.restored.filter((o) => o.success).length
        const failed = s.restored.filter((o) => !o.success).length
        const pulled = !!s.socle && s.socle.success && s.socle.output.trim() !== '' && !s.socle.output.includes('Already up to date')
        if (s.socle && !s.socle.success) t.warning(`Socle non tiré : ${s.socle.output.split('\n')[0]}`)
        if (restored > 0) {
          t.success(`${restored} projet(s) récupéré(s) depuis le socle`)
          client.invalidateQueries({ queryKey: ['projects'] })
        } else if (pulled) {
          t.info('Socle mis à jour (styles communs, inventaire)')
        }
        if (failed > 0) t.warning(`${failed} projet(s) de l'inventaire non récupéré(s) : voir la page Socle`)
        const moved = (s.remotes ?? []).filter((o) => o.success).length
        if (moved > 0) t.info(`${moved} dépôt(s) : adresse distante alignée sur l'inventaire`)
        const relocated = (s.relocated ?? []).filter((o) => o.success).length
        if (relocated > 0) {
          t.info(`${relocated} projet(s) rangé(s) dans leur dossier de série`)
          client.invalidateQueries({ queryKey: ['projects'] })
        }
        if ((s.relocated ?? []).some((o) => !o.success)) t.warning('Projets non déplacés : voir la page Socle')
        if (s.inventory && !s.inventory.success) t.warning(`Inventaire : ${s.inventory.output}`)
      } catch {
        /* backend injoignable : rien à signaler ici */
      }
    }
    void tick()
    return () => {
      cancelled = true
    }
  }, [])
  return null
}
