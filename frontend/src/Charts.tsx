// Petits graphiques SVG sans dépendance (barres, barres groupées, ligne).
const palette = ['#2f6b55', '#d69147', '#6c8fb5', '#9d6fb0', '#b5573f', '#7fa35c']

export function BarChart({ data, height = 180, format = (v: number) => String(v), color = palette[0] }: { data: { label: string; value: number }[]; height?: number; format?: (v: number) => string; color?: string }) {
  const max = Math.max(1e-9, ...data.map(d => d.value))
  return <div className="chart bar-chart" role="img" aria-label={data.map(d => `${d.label} : ${format(d.value)}`).join(', ')}>
    {data.map(d => <div key={d.label} className="bar-row"><span className="bar-label" title={d.label}>{d.label}</span><span className="bar-track"><span className="bar" style={{ width: `${d.value / max * 100}%`, background: color }} /></span><span className="bar-value">{format(d.value)}</span></div>)}
    {!data.length && <p className="muted small" style={{ height }}>Aucune donnée.</p>}
  </div>
}

export function GroupedBars({ groups, series, format = (v: number) => v.toFixed(2), max }: { groups: { label: string; values: number[] }[]; series: string[]; format?: (v: number) => string; max?: number }) {
  const top = max ?? Math.max(1e-9, ...groups.flatMap(g => g.values))
  const width = 640, height = 230, pad = 30, groupWidth = (width - pad) / Math.max(1, groups.length), barWidth = Math.min(22, (groupWidth - 14) / Math.max(1, series.length))
  return <figure className="chart"><svg viewBox={`0 0 ${width} ${height + 40}`} role="img" aria-label="Comparaison des algorithmes">
    {[0, .25, .5, .75, 1].map(t => <g key={t}><line x1={pad} x2={width} y1={height - t * height + 5} y2={height - t * height + 5} stroke="#e4e8df" /><text x={pad - 4} y={height - t * height + 9} textAnchor="end" fontSize="9" fill="#78877d">{format(t * top)}</text></g>)}
    {groups.map((g, gi) => <g key={g.label} transform={`translate(${pad + gi * groupWidth + 7},0)`}>
      {g.values.map((v, si) => <rect key={si} x={si * barWidth} y={height - v / top * height + 5} width={barWidth - 2} height={Math.max(0, v / top * height)} fill={palette[si % palette.length]} rx="2"><title>{`${g.label} · ${series[si]} : ${format(v)}`}</title></rect>)}
      <text x={(series.length * barWidth) / 2} y={height + 22} textAnchor="middle" fontSize="10" fill="#183b35">{g.label.length > 16 ? g.label.slice(0, 15) + '…' : g.label}</text>
    </g>)}
  </svg><figcaption className="legend">{series.map((s, i) => <span key={s}><i style={{ background: palette[i % palette.length] }} />{s}</span>)}</figcaption></figure>
}

export function LineChart({ points, series, height = 160, dates = true }: { points: { label: string; values: number[] }[]; series: string[]; height?: number; dates?: boolean }) {
  const width = 640, pad = 28
  const max = Math.max(1, ...points.flatMap(p => p.values))
  const x = (i: number) => pad + i * (width - pad - 6) / Math.max(1, points.length - 1)
  const y = (v: number) => height - v / max * (height - 10) + 2
  return <figure className="chart"><svg viewBox={`0 0 ${width} ${height + 26}`} role="img" aria-label="Évolution dans le temps">
    {[0, .5, 1].map(t => <g key={t}><line x1={pad} x2={width} y1={y(t * max)} y2={y(t * max)} stroke="#e4e8df" /><text x={pad - 4} y={y(t * max) + 3} textAnchor="end" fontSize="9" fill="#78877d">{Math.round(t * max)}</text></g>)}
    {series.map((s, si) => <polyline key={s} fill="none" stroke={palette[si % palette.length]} strokeWidth="2" points={points.map((p, i) => `${x(i)},${y(p.values[si])}`).join(' ')} />)}
    {points.map((p, i) => (i % Math.ceil(points.length / 8) === 0) && <text key={p.label} x={x(i)} y={height + 18} fontSize="9" textAnchor="middle" fill="#78877d">{dates ? p.label.slice(5) : p.label}</text>)}
  </svg><figcaption className="legend">{series.map((s, i) => <span key={s}><i style={{ background: palette[i % palette.length] }} />{s}</span>)}</figcaption></figure>
}
