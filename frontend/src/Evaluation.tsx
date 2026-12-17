import { useEffect, useState } from 'react'
import { api } from './api'
import { GroupedBars, LineChart } from './Charts'
import './analytics.css'

type Metrics = { precision: number; recall: number; ndcg: number; coverage: number; diversity: number }
type Row = Metrics & { algorithm: string; label: string; elapsed_ms: number; segments: Record<string, { users: number; precision: number; recall: number; ndcg: number }> }
type Result = { id: string; created_at: string; k: number; elapsed_ms: number; parameters: Record<string, number>; dataset: { users_evaluated: number; users_total: number; resources: number; interactions: number; test_items: number; relevance_threshold: number; contains_simulated_data: boolean; density: number }; segments: { id: string; label: string }[]; results: Row[]; sensitivity: { alpha: number; beta: number; precision: number; recall: number; ndcg: number }[]; limitations: string[] }
type Run = { id: string; created_at: string; k: number; parameters: Record<string, number>; best_ndcg: number }
type Demo = { real_only?: boolean; simulated_users: number; simulated_events: number; demo_resources: number }
const f = (v: number) => v.toFixed(3)
const CONDITIONS: Record<string, [string, string]> = {
  random: ['Référence plancher : tout algorithme utile doit faire mieux.', 'Aucune personnalisation ; couverture maximale par construction.'],
  popular: ['Démarrage à froid : utile quand on ne sait rien de l’utilisateur.', 'Non personnalisé ; faible couverture, renforce les contenus déjà vus.'],
  tfidf: ['Utilisateurs ayant déclaré des intérêts précis ; nouvelles ressources (pas besoin d’interactions).', 'Ignore l’historique ; intérêts vides → repli popularité.'],
  tfidf_profile: ['Dès une ou deux ressources appréciées, même avec très peu d’utilisateurs (données éparses).', 'Bulle de filtre : propose ce qui ressemble déjà à l’historique ; dépend des métadonnées.'],
  interactions: ['Beaucoup d’utilisateurs et d’interactions communes ; découvre des liens que le texte ne voit pas.', 'Démarrage à froid utilisateur et ressource ; instable avec des données éparses.'],
  hybrid: ['Cas général : bascule progressive du repli vers la personnalisation à mesure que l’historique grandit.', 'α et β à régler ; hérite partiellement des biais des deux composantes.'],
}

export function Evaluation({ onChange }: { onChange: () => void }) {
  const [params, setParams] = useState({ k: 5, alpha: .5, beta: .5, warmup: 5, holdout: .3, seed: 42 })
  const [result, setResult] = useState<Result | null>(null), [runs, setRuns] = useState<Run[]>([])
  const [demo, setDemo] = useState<Demo | null>(null), [demoUsers, setDemoUsers] = useState(180), [demoSeed, setDemoSeed] = useState(42)
  const [busy, setBusy] = useState(false), [error, setError] = useState(''), [notice, setNotice] = useState('')
  async function refresh() {
    const [d, r] = await Promise.all([api<Demo>('/admin/demo-data'), api<Run[]>('/admin/evaluation/runs')])
    setDemo(d); setRuns(r)
    if (!d.real_only && !result && r[0]) setResult(await api<Result>(`/admin/evaluation/runs/${r[0].id}`))
  }
  useEffect(() => { void refresh().catch(e => setError(e.message)) }, [])
  async function action(work: () => Promise<void>) { setBusy(true); setError(''); setNotice(''); try { await work(); await refresh() } catch (e) { setError((e as Error).message) } finally { setBusy(false) } }
  const evaluate = () => action(async () => { setResult(await api<Result>('/admin/evaluation', { method: 'POST', body: JSON.stringify(params) })) })
  const metrics: [keyof Metrics, string][] = [['precision', `Precision@${result?.k ?? params.k}`], ['recall', `Recall@${result?.k ?? params.k}`], ['ndcg', `NDCG@${result?.k ?? params.k}`], ['coverage', 'Couverture'], ['diversity', 'Diversité']]
  const best = (key: keyof Metrics) => Math.max(...(result?.results.filter(r => r.algorithm !== 'random' || key === 'coverage').map(r => r[key]) || [0]))
  return <section className="analytics evaluation"><span className="eyebrow">COMPARER · MESURER · EXPLIQUER</span><h1>Évaluation des algorithmes</h1><p className="muted">Évaluation hors ligne sur les interactions enregistrées, avec découpage temporel par utilisateur. Protocole détaillé dans docs/EVALUATION.md.</p>
    {error && <p className="alert" role="alert">{error}</p>}{notice && <p className="analytics-notice" role="status">{notice}</p>}
    {demo?.real_only ? <p className="tint">Données réelles uniquement. Les anciennes évaluations peuvent inclure des simulations. Lancez une nouvelle évaluation après plusieurs interactions positives par participant.</p> : <><section className="detail"><h2>Jeu de données de démonstration</h2><p className="muted small">Utilisateurs et interactions <strong>simulés</strong> (comptes sim-XXX@simulation.local, impossibles à utiliser pour se connecter) sur le catalogue YouTube. À présenter comme tel devant le jury : il sert à rendre la comparaison significative, pas à prouver une qualité pédagogique.</p>
      {demo && <p><strong>{demo.simulated_users}</strong> participants simulés · <strong>{demo.simulated_events}</strong> événements · <strong>{demo.demo_resources}</strong> ressources du catalogue</p>}
      <div className="policy-form"><label>Participants<input type="number" min="5" max="300" value={demoUsers} onChange={e => setDemoUsers(Number(e.target.value))} /></label><label>Graine aléatoire<input type="number" min="0" value={demoSeed} onChange={e => setDemoSeed(Number(e.target.value))} /></label>
        <button className="secondary" disabled={busy} onClick={() => void action(async () => { const r = await api('/admin/demo-data', { method: 'POST', body: JSON.stringify({ users: demoUsers, seed: demoSeed }) }); setNotice(`Jeu simulé régénéré : ${r.users} participants, ${r.events} événements, ${r.feedback} favoris/notes, ${r.ui_events} clics/impressions.`); onChange() })}>{demo?.simulated_users ? 'Régénérer' : 'Générer'} le jeu simulé</button>
        <button className="danger" disabled={busy || !demo?.simulated_users} onClick={() => void action(async () => { const r = await api('/admin/demo-data', { method: 'DELETE' }); setNotice(`${r.removed_users} participants simulés et leurs données supprimés (catalogue conservé).`); onChange() })}>Supprimer les données simulées</button></div>
    </section></>}
    <section className="detail"><h2>Lancer une évaluation</h2><form className="policy-form" onSubmit={e => { e.preventDefault(); void evaluate() }}>
      <label>K<input type="number" min="1" max="20" value={params.k} onChange={e => setParams({ ...params, k: Number(e.target.value) })} /></label>
      <label>α contenu<input type="number" min="0" max="1" step=".05" value={params.alpha} onChange={e => setParams({ ...params, alpha: Number(e.target.value) })} /></label>
      <label>β interactions<input type="number" min="0" max="1" step=".05" value={params.beta} onChange={e => setParams({ ...params, beta: Number(e.target.value) })} /></label>
      <label>Préchauffage N<input type="number" min="1" max="50" value={params.warmup} onChange={e => setParams({ ...params, warmup: Number(e.target.value) })} /></label>
      <label>Part de test<input type="number" min=".1" max=".9" step=".05" value={params.holdout} onChange={e => setParams({ ...params, holdout: Number(e.target.value) })} /></label>
      <button className="primary" disabled={busy}>{busy ? 'Calcul…' : 'Évaluer les 6 méthodes'}</button></form></section>
    {result && <>
      <section className="detail"><div className="section-heading"><div><h2>Résultats</h2><p className="muted small">{new Date(result.created_at).toLocaleString('fr-FR')} · {result.dataset.users_evaluated} utilisateurs évalués sur {result.dataset.users_total} · {result.dataset.resources} ressources · {result.dataset.interactions} couples observés (densité {Math.round(result.dataset.density * 100)} %) · {result.dataset.test_items} ressources de test · seuil de pertinence r ≥ {result.dataset.relevance_threshold} · {result.elapsed_ms} ms</p></div></div>
        {result.dataset.contains_simulated_data && <p className="analytics-notice">Ces résultats incluent des données simulées.</p>}
        {result.dataset.users_evaluated < 10 && <p className="alert">Moins de 10 utilisateurs évaluables : métriques peu significatives. Générez le jeu de démonstration.</p>}
        <div className="analytics-table"><table><thead><tr><th>Algorithme</th>{metrics.map(([, label]) => <th key={label}>{label}</th>)}<th>Temps</th></tr></thead><tbody>{result.results.map(r => <tr key={r.algorithm}><td>{r.label}</td>{metrics.map(([key]) => <td key={key} className={r[key] === best(key) && r.algorithm !== 'random' ? 'best' : ''}>{f(r[key])}</td>)}<td>{r.elapsed_ms} ms</td></tr>)}</tbody></table></div>
        <GroupedBars groups={result.results.map(r => ({ label: r.label.replace('Algo ', 'A').replace(' · ', ' '), values: metrics.map(([key]) => r[key]) }))} series={metrics.map(([, l]) => l)} max={1} />
      </section>
      <section className="detail"><h2>Selon l’historique de l’utilisateur (NDCG@{result.k})</h2><p className="muted small">Où chaque méthode fonctionne le mieux : démarrage à froid, historique moyen ou riche (ressources appréciées dans l’entraînement).</p>
        <div className="analytics-table"><table><thead><tr><th>Algorithme</th>{result.segments.map(s => <th key={s.id}>{s.label}</th>)}</tr></thead><tbody>{result.results.map(r => <tr key={r.algorithm}><td>{r.label}</td>{result.segments.map(s => <td key={s.id}>{r.segments[s.id] ? `${f(r.segments[s.id].ndcg)} (${r.segments[s.id].users} u.)` : '—'}</td>)}</tr>)}</tbody></table></div>
        <GroupedBars groups={result.results.map(r => ({ label: r.label.replace('Algo ', 'A').replace(' · ', ' '), values: result.segments.map(s => r.segments[s.id]?.ndcg ?? 0) }))} series={result.segments.map(s => s.label)} max={1} /></section>
      <section className="detail"><h2>Sensibilité de l’hybride à α (β = 1 − α)</h2><LineChart points={result.sensitivity.map(s => ({ label: `α=${s.alpha}`, values: [s.ndcg * 100, s.precision * 100, s.recall * 100] }))} series={['NDCG × 100', 'Precision × 100', 'Recall × 100']} dates={false} /><p className="muted small">α = 0 : interactions seules ; α = 1 : contenu seul. {(() => { const top = [...result.sensitivity].sort((a, b) => b.ndcg - a.ndcg)[0]; return top ? `Meilleur NDCG sur ces données : α = ${top.alpha}, β = ${top.beta}.` : '' })()}</p></section>
      <section className="detail"><h2>Limites et conditions d’usage</h2><div className="analytics-table"><table><thead><tr><th>Méthode</th><th>Fonctionne le mieux quand…</th><th>Limites</th></tr></thead><tbody>{result.results.map(r => <tr key={r.algorithm}><td>{r.label}</td><td className="wrap">{CONDITIONS[r.algorithm]?.[0]}</td><td className="wrap">{CONDITIONS[r.algorithm]?.[1]}</td></tr>)}</tbody></table></div><h3>Limites du protocole</h3><ul>{result.limitations.map(l => <li key={l} className="small">{l}</li>)}</ul></section>
    </>}
    {runs.length > 0 && <section className="detail"><h2>Historique des évaluations</h2><ol className="event-history">{runs.map(r => <li key={r.id}><time>{new Date(r.created_at).toLocaleString('fr-FR')}</time><span>K={r.k} · α={r.parameters.alpha} · β={r.parameters.beta}</span><span>meilleur NDCG {f(r.best_ndcg)}</span><button className="text-button" onClick={() => void action(async () => setResult(await api(`/admin/evaluation/runs/${r.id}`)))}>Afficher</button></li>)}</ol></section>}
  </section>
}
