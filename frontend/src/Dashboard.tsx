import LiveFeed from './LiveFeed'
import { useEffect, useState } from 'react'
import { api, clock } from './api'
import { BarChart, GroupedBars, LineChart } from './Charts'
import './analytics.css'

type Totals = { learners: number; simulated_learners: number; courses: number; resources: number; videos: number; documents: number; consultations: number; clicks: number; events: number; favorites: number; ratings: number; average_rating: number | null; videos_viewed: number; average_progress: number; average_watch_seconds: number; completion_rate: number; active_learners: number }
type Segment = { resource_id: string; title: string; start: number; end: number; viewed_learners: number; replayed_learners: number }
type Data = { totals: Totals; rating_distribution: { stars: number; count: number }[]; recommendation_ctr: { algorithm: string; impressions: number; clicks: number; ctr: number | null }[]; click_contexts: Record<string, number>; popular_resources: { resource_id: string; title: string; kind: string; learners: number; favorites: number; average_rating: number | null }[]; top_courses: { course_id: string; title: string; category: string; consultations: number; learners: number }[]; top_viewed_segments: Segment[]; top_replayed_segments: Segment[]; activity: { date: string; events: number; sessions: number; clicks: number; learners: number }[] }
type Learner = { participant: string; simulated?: boolean; events: number; sessions: number }
type Row = { resource_id: string; title: string; kind: string; duration: number; coverage: number; played_seconds: number; replayed_seconds: number; clicks: number; pauses: number; backward_seeks: number; sessions: number; favorite: boolean; rating: number | null; completed: boolean; last_activity: string }
type Participant = { participant: string; summary: { resources: number; videos: number; average_coverage: number; played_seconds: number; replayed_seconds: number; clicks: number; favorites: number; completed: number; simulated: boolean }; resources: Row[] }
const pct = (v: number) => `${Math.round(v * 100)} %`
const minutes = (s: number) => s >= 60 ? `${Math.round(s / 60)} min` : `${Math.round(s)} s`
const short = (s: string, n = 34) => s.length > n ? s.slice(0, n - 1) + '…' : s

export function Dashboard() {
  const [days, setDays] = useState(30), [data, setData] = useState<Data | null>(null)
  const [learners, setLearners] = useState<Learner[]>([]), [participant, setParticipant] = useState(''), [detail, setDetail] = useState<Participant | null>(null)
  const [error, setError] = useState(''), [revision, setRevision] = useState(0)
  const [tick,setTick]=useState(0)
  useEffect(() => {
    let active = true
    setError('')
    Promise.all([api<Data>(`/admin/dashboard?days=${days}`), api<Learner[]>(`/admin/analytics/learners?days=${days}`)]).then(([d, l]) => {
      if (!active) return
      setData(d); setLearners(l); setParticipant(p => l.some(x => x.participant === p) ? p : l[0]?.participant || '')
    }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [days, revision,tick])
  useEffect(() => {
    let active = true
    if(!participant)setDetail(null)
    if (participant) api<Participant>(`/admin/analytics/learners/${participant}?days=${days}`).then(d => { if (active) setDetail(d) }).catch(e => { if (active) setError(e.message) })
    return () => { active = false }
  }, [participant, days, revision,tick])
  const t = data?.totals
  const cards: [string, string | number, string][] = t ? [
    ['UTILISATEURS', t.learners, `${t.active_learners} actifs · ${t.simulated_learners} simulés`], ['COURS', t.courses, 'Actifs'], ['RESSOURCES', t.resources, `${t.videos} vidéos · ${t.documents} PDF`], ['CONSULTATIONS', t.consultations, 'Ouvertures de ressource'],
    ['CLICS', t.clicks, 'Catalogue, cours, favoris, recommandations'], ['FAVORIS', t.favorites, 'État actuel'], ['NOTES', t.ratings, t.average_rating ? `Moyenne ${t.average_rating.toFixed(2)} / 5` : 'Aucune note'], ['VIDÉOS VISIONNÉES', t.videos_viewed, 'Couples participant × vidéo'],
    ['PROGRESSION MOYENNE', pct(t.average_progress), `Complétion ≥ 90 % : ${pct(t.completion_rate)}`], ['DURÉE MOYENNE', minutes(t.average_watch_seconds), 'De visionnage par vidéo vue'], ['ÉVÉNEMENTS', t.events, 'Lecteur, sur la période'],
  ] : []
  return <section className="analytics dashboard"><LiveFeed refresh={setTick}/><div className="section-heading"><div><span className="eyebrow">VUE D’ENSEMBLE</span><h1>Tableau de bord analytique</h1><p className="muted">Indicateurs calculés depuis PostgreSQL sur la période choisie.{t?.simulated_learners ? ' Inclut le jeu de données simulé (comptes sim-…).' : ''}</p></div><div className="analytics-controls"><label>Période<select value={days} onChange={e => setDays(Number(e.target.value))}>{[7, 30, 90, 365].map(d => <option value={d} key={d}>{d} derniers jours</option>)}</select></label><button className="secondary" onClick={() => setRevision(r => r + 1)}>Actualiser</button></div></div>
    {error && <p className="alert" role="alert">{error}</p>}{!data && !error && <p role="status">Calcul des indicateurs…</p>}
    {data && t && <>
      <div className="stats stats-wide">{cards.map(([label, value, hint]) => <article key={label}><span>{label}</span><strong>{value}</strong><small>{hint}</small></article>)}</div>
      <section className="detail"><h2>Activité quotidienne</h2><LineChart points={data.activity.map(a => ({ label: a.date, values: [a.sessions, a.clicks, a.learners] }))} series={['Consultations', 'Clics', 'Participants actifs']} /></section>
      <div className="dashboard-grid">
        <section className="detail"><h2>Ressources les plus populaires</h2><BarChart data={data.popular_resources.map(r => ({ label: short(r.title), value: r.learners }))} format={v => `${v} part.`} /><p className="muted small">Participants distincts ayant interagi. Favoris et notes moyennes dans le tableau ci-dessous.</p>
          <div className="analytics-table"><table><thead><tr><th>Ressource</th><th>Participants</th><th>Favoris</th><th>Note</th></tr></thead><tbody>{data.popular_resources.map(r => <tr key={r.resource_id}><td>{r.title}</td><td>{r.learners}</td><td>{r.favorites}</td><td>{r.average_rating ?? '—'}</td></tr>)}</tbody></table></div></section>
        <section className="detail"><h2>Cours les plus consultés</h2><BarChart data={data.top_courses.map(c => ({ label: short(c.title), value: c.consultations }))} color="#d69147" format={v => `${v}`} /><h3>Répartition des notes</h3><BarChart data={data.rating_distribution.map(r => ({ label: '★'.repeat(r.stars), value: r.count }))} color="#c9a227" /></section>
        <section className="detail"><h2>Passages les plus consultés</h2><ol className="segment-list">{data.top_viewed_segments.map(s => <li key={s.resource_id + s.start}><span>{short(s.title, 40)}</span><code>{clock(s.start)}–{clock(s.end)}</code><strong>{s.viewed_learners} part.</strong></li>)}</ol>{!data.top_viewed_segments.length && <p className="muted">Aucun passage visionné.</p>}</section>
        <section className="detail"><h2>Passages les plus revus</h2><ol className="segment-list">{data.top_replayed_segments.map(s => <li key={s.resource_id + s.start}><span>{short(s.title, 40)}</span><code>{clock(s.start)}–{clock(s.end)}</code><strong>{s.replayed_learners} part.</strong></li>)}</ol>{!data.top_replayed_segments.length && <p className="muted">Aucun passage revu.</p>}<p className="muted small">Un passage revu peut signaler un intérêt comme une difficulté.</p></section>
      </div>
      <section className="detail"><h2>Recommandations : impressions et clics</h2><div className="analytics-table"><table><thead><tr><th>Algorithme</th><th>Impressions</th><th>Clics</th><th>Taux de clic</th></tr></thead><tbody>{data.recommendation_ctr.map(r => <tr key={r.algorithm}><td>{r.algorithm}</td><td>{r.impressions}</td><td>{r.clicks}</td><td>{r.ctr === null ? '—' : pct(r.ctr)}</td></tr>)}</tbody></table></div>{!data.recommendation_ctr.length && <p className="muted">Aucune impression enregistrée.</p>}<p className="muted small">Clics par contexte : {Object.entries(data.click_contexts).map(([k, v]) => `${k} ${v}`).join(' · ') || '—'}</p></section>
    </>}
    <section className="detail"><h2>Analyse par participant</h2><label>Participant<select value={participant} onChange={e => setParticipant(e.target.value)}><option value="">Choisir un participant</option>{learners.map(l => <option key={l.participant} value={l.participant}>{l.participant}{l.simulated ? ' · simulé' : ''} · {l.sessions} sessions · {l.events} événements</option>)}</select></label>
      {detail && <>
        <div className="stats stats-wide">{([['RESSOURCES', detail.summary.resources], ['PROGRESSION MOY.', pct(detail.summary.average_coverage)], ['DURÉE DE VISIONNAGE', minutes(detail.summary.played_seconds)], ['SECONDES REVUES', Math.round(detail.summary.replayed_seconds)], ['CLICS', detail.summary.clicks], ['VIDÉOS TERMINÉES', `${detail.summary.completed}/${detail.summary.videos}`]] as [string, string | number][]).map(([l, v]) => <article key={l}><span>{l}</span><strong>{v}</strong></article>)}</div>
        {detail.summary.simulated && <p className="analytics-notice">Participant simulé (jeu de démonstration) : comportements générés, non observés.</p>}
        <h3>Progression et visionnage par vidéo</h3>
        <GroupedBars groups={detail.resources.filter(r => r.kind === 'video').map(r => ({ label: r.title, values: [r.coverage, Math.min(1, r.played_seconds / Math.max(1, r.duration)), Math.min(1, r.replayed_seconds / Math.max(1, r.duration))] }))} series={['Couverture distincte', 'Temps joué / durée', 'Temps revu / durée']} format={v => pct(v)} max={1} />
        <div className="analytics-table"><table><thead><tr><th>Ressource</th><th>Progression</th><th>Visionnage</th><th>Revu</th><th>Retours</th><th>Pauses</th><th>Clics</th><th>Favori</th><th>Note</th></tr></thead><tbody>{detail.resources.map(r => <tr key={r.resource_id}><td>{r.title}</td><td>{r.kind === 'video' ? pct(r.coverage) : 'PDF'}</td><td>{r.kind === 'video' ? minutes(r.played_seconds) : '—'}</td><td>{r.kind === 'video' ? `${Math.round(r.replayed_seconds)} s` : '—'}</td><td>{r.backward_seeks}</td><td>{r.pauses}</td><td>{r.clicks}</td><td>{r.favorite ? '★' : ''}</td><td>{r.rating ?? '—'}</td></tr>)}</tbody></table></div>
      </>}
    </section>
  </section>
}
