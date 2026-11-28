import { ArrowDownRight, ArrowUpRight, Building2, ChevronDown, Database, Download, FileText, Search, SquareActivity } from 'lucide-react'
import { useState } from 'react'
import { api, fold } from './api'
import type { AccountRow, Analysis, Ratio, Statement, StatementKind } from './api'
import { amount, currencyName, displayDate, titles } from './format'
import { History } from './History'

type View = 'resumen' | StatementKind | 'ratios' | 'historial'

const metrics = [
  { statement: 'balance', code: '1D020T', name: 'Total de activos', account: 'total de activos' },
  { statement: 'resultados', code: '2D01ST', name: 'Ingresos ordinarios', account: 'ingresos de actividades ordinarias' },
  { statement: 'resultados', code: '2D07ST', name: 'Utilidad neta', account: 'ganancia (perdida) neta del ejercicio' },
  { statement: 'balance', code: '1D07ST', name: 'Total patrimonio', account: 'total patrimonio' },
] as const

function metricRows(analysis: Analysis) {
  return metrics.map(metric => {
    const rows = analysis.statements.find(statement => statement.kind === metric.statement)?.rows ?? []
    const exact = rows.find(row => row.code === metric.code)
    const byName = rows.filter(row => fold(row.name) === metric.account)
    return { ...metric, row: exact ?? (byName.length === 1 ? byName[0] : undefined) }
  })
}

function Change({ value }: { value: AccountRow['horizontal'] }) {
  if (value === null) return <span className="quiet">Sin variación calculable</span>
  const numeric = Number(value)
  const Icon = numeric < 0 ? ArrowDownRight : ArrowUpRight
  return <span className={numeric < 0 ? 'change down' : numeric > 0 ? 'change up' : 'change'}>
    {numeric !== 0 && <Icon size={14} aria-hidden="true" />}{amount(value, '%', true)}
  </span>
}

function Overview({ analysis, show }: { analysis: Analysis; show: (view: View) => void }) {
  const entries = metricRows(analysis)
  const results = entries.filter(entry => entry.statement === 'resultados' && entry.row)
  const scale = Math.max(1, ...results.flatMap(({ row }) => [Math.abs(Number(row?.current)), Math.abs(Number(row?.previous))]))
  const margin = analysis.ratios.find(ratio => ratio.id === 'margen_neto')
  const current = analysis.ratios.find(ratio => ratio.id === 'liquidez_corriente')
  const debt = analysis.ratios.find(ratio => ratio.id === 'razon_deuda_total')
  return <>
    <div className="metric-grid">
      {entries.map(({ name, row }) => (
        <article className="metric card" key={name}>
          <h3>{name}</h3>
          <strong>{amount(row?.current ?? null)}</strong>
          <div className="metric-change"><Change value={row?.horizontal ?? null} /><span>vs. {analysis.previous_year}</span></div>
        </article>
      ))}
    </div>
    <div className="overview-grid">
      <section className="card chart-panel" aria-labelledby="chart-title">
        <div className="panel-heading">
          <div><h2 id="chart-title">Ingresos y utilidad</h2><p>{currencyName(analysis.currency, analysis.amount_scale)}</p></div>
          <SquareActivity size={20} aria-hidden="true" />
        </div>
        <div className="legend"><span><i />{analysis.year}</span><span><i />{analysis.previous_year}</span></div>
        {results.length ? (
          <div className="chart">
            {results.map(({ name, row }) => (
              <div key={name} className="chart-group">
                <h3>{name}</h3>
                {([['current', analysis.year], ['previous', analysis.previous_year]] as const).map(([key, year]) => {
                  const value = row?.[key] ?? null
                  return <div className="chart-row" key={key}>
                    <div className="bar-track" aria-hidden="true">
                      <div className={`bar ${key} ${Number(value) < 0 ? 'negative' : ''}`}
                        style={{ width: `${100 * Math.abs(Number(value)) / scale}%` }} />
                    </div>
                    <div className="number"><span className="sr-only">{year}: </span>{amount(value)}</div>
                  </div>
                })}
              </div>
            ))}
          </div>
        ) : <p className="quiet">No hay partidas comparables para este formato.</p>}
      </section>
      <section className="card ratio-summary">
        <div className="panel-heading">
          <div><h2>Ratios clave</h2><p>Ejercicio {analysis.year}</p></div>
          <button className="text-button" onClick={() => show('ratios')}>Ver todos <ArrowUpRight size={15} aria-hidden="true" /></button>
        </div>
        <dl>
          {[margin, current, debt].map(ratio => ratio && (
            <div className="ratio-summary-row" key={ratio.id}><dt>{ratio.name}</dt><dd>{amount(ratio.value, ratio.unit)}</dd></div>
          ))}
        </dl>
        <p className="ratio-note"><FileText size={16} aria-hidden="true" /> Consulta la fórmula y las cuentas detrás de cada ratio.</p>
      </section>
    </div>
  </>
}

function StatementTable({ statement, analysis }: { statement: Statement; analysis: Analysis }) {
  const [filter, setFilter] = useState('')
  const rows = statement.rows.filter(row => fold([row.name, row.code, row.section].join(' ')).includes(fold(filter.trim())))
  const byCode = new Map(statement.rows.map(row => [row.code, row.name]))
  return (
    <section className="card statement-panel" aria-labelledby="statement-title">
      <div className="panel-heading statement-heading">
        <div>
          <h2 id="statement-title">{titles[statement.kind]}</h2>
          <p>{currencyName(analysis.currency, analysis.amount_scale)} · {rows.length} partidas</p>
        </div>
        <label className="search-field statement-filter">
          <Search size={17} aria-hidden="true" /><span className="sr-only">Filtrar partidas</span>
          <input type="search" placeholder="Filtrar partidas" value={filter} onChange={event => setFilter(event.target.value)} />
        </label>
      </div>
      <div className="table-scroll" tabIndex={0} role="region" aria-label={titles[statement.kind]}>
        <table>
          <thead><tr>
            <th scope="col">Cuenta</th><th scope="col">{analysis.year}</th><th scope="col">{analysis.previous_year}</th>
            <th scope="col">Vertical</th><th scope="col">Variación</th><th scope="col">Horizontal</th>
          </tr></thead>
          <tbody>
            {rows.map((row, index) => {
              const newSection = rows[index - 1]?.section !== row.section
              return <AccountLine key={row.code} row={row} title={newSection ? row.section : null} base={byCode.get(row.vertical_base ?? '')} />
            })}
            {!rows.length && <tr><td colSpan={6}>No hay partidas que coincidan con la búsqueda.</td></tr>}
          </tbody>
        </table>
      </div>
      <p className="table-foot">Los importes por acción están en unidades. Los porcentajes sin base válida se muestran como «—».</p>
    </section>
  )
}

function AccountLine({ row, title, base }: { row: AccountRow; title: string | null; base?: string }) {
  return <>
    {title && <tr className="section-row"><th colSpan={6}>{title}</th></tr>}
    <tr className={row.is_total ? 'total' : undefined}>
      <th scope="row">{row.name}<small>{row.code}{row.per_share ? ' · Por acción' : ''}</small></th>
      <td>{amount(row.current)}</td><td>{amount(row.previous)}</td>
      <td title={base ? `Base: ${base}` : undefined}>{amount(row.vertical, '%')}</td>
      <td>{amount(row.change, '', true)}</td><td>{amount(row.horizontal, '%', true)}</td>
    </tr>
  </>
}

function RatioList({ ratios }: { ratios: Ratio[] }) {
  return <section className="card ratio-list" aria-labelledby="ratio-title">
    <div className="panel-heading">
      <div><h2 id="ratio-title">Ratios financieros</h2><p>Abre un ratio para ver su fórmula y sus partidas de origen.</p></div>
    </div>
    {ratios.map(ratio => <details key={ratio.id}>
      <summary><span>{ratio.name}</span><strong>{amount(ratio.value, ratio.unit)}</strong><ChevronDown size={17} aria-hidden="true" /></summary>
      <div className="ratio-details">
        <p className="formula">{ratio.formula}</p>
        {!ratio.inputs.length ? <p className="quiet">El reporte no contiene las cuentas requeridas para esta fórmula.</p> :
          <ul>{ratio.inputs.map(input => <li key={input.code + input.year}>
            <span><b>{input.year}</b> · {input.name}<small>{input.code}</small></span><strong>{amount(input.value)}</strong>
          </li>)}</ul>}
      </div>
    </details>)}
  </section>
}

export function Report({ analysis }: { analysis: Analysis }) {
  const [view, setView] = useState<View>('resumen')
  const [historyOpened, setHistoryOpened] = useState(false)
  function show(nextView: View) {
    if (nextView === 'historial') setHistoryOpened(true)
    setView(nextView)
  }
  const tabs: { id: View; text: string }[] = [
    { id: 'resumen', text: 'Resumen' },
    ...analysis.statements.map(statement => ({ id: statement.kind, text: titles[statement.kind] })),
    { id: 'ratios', text: 'Ratios financieros' },
  ]
  if (!analysis.demo && analysis.year > 2010) tabs.push({ id: 'historial', text: 'Historial' })
  const statement = analysis.statements.find(entry => entry.kind === view)
  return <>
    <section className="report-hero" aria-labelledby="company-title">
      <div className="hero-content">
        <div className="hero-meta"><Building2 size={17} aria-hidden="true" /> {analysis.company.sector ?? 'Empresa supervisada'}</div>
        <h1 id="company-title">{analysis.company.name}</h1>
        <p>Anual {analysis.scope} <span>·</span> {analysis.year} comparado con {analysis.previous_year} <span>·</span> {currencyName(analysis.currency, analysis.amount_scale)}</p>
      </div>
      <div className="hero-action">
        {analysis.demo && <span className="demo-badge">Datos de ejemplo</span>}
        <a className="button download" href={api.export(analysis)}><Download size={17} aria-hidden="true" /> Exportar Excel</a>
      </div>
    </section>
    <nav className="report-nav" aria-label="Vistas del análisis">
      {tabs.map(tab => <button type="button" key={tab.id} aria-pressed={view === tab.id} onClick={() => show(tab.id)}>{tab.text}</button>)}
    </nav>
    {analysis.warnings.length > 0 && <ul className="report-warnings">{analysis.warnings.map(warning => <li key={warning}>{warning}</li>)}</ul>}
    {view === 'resumen' && <Overview analysis={analysis} show={show} />}
    {statement && <StatementTable statement={statement} analysis={analysis} key={statement.kind} />}
    {view === 'ratios' && <RatioList ratios={analysis.ratios} />}
    {historyOpened && <div hidden={view !== 'historial'}><History current={analysis} /></div>}
    <div className="sources">
      <div><Database size={16} aria-hidden="true" /><strong>Datos abiertos de la SMV</strong></div>
      <ul>{analysis.statements.map(source => <li key={source.kind}>
        <a href={source.url} target="_blank" rel="noopener noreferrer">{titles[source.kind]} <ArrowUpRight size={13} aria-hidden="true" /></a>
        <span>Consulta: {displayDate(source.retrieved_at)}</span>
      </li>)}</ul>
    </div>
  </>
}
