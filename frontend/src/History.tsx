import { Download, LoaderCircle } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { api, ApiError, request } from './api'
import type { AccountRow, Analysis, StatementKind } from './api'
import { amount, currencyName, displayDate, titles } from './format'

type Mode = 'current' | 'vertical' | 'horizontal'
type HistoricYear = { year: number; report: Analysis | null; note?: string }

const labels: Record<Mode, string> = {
  current: 'Importes',
  vertical: 'Análisis vertical',
  horizontal: 'Variación interanual',
}

function csvText(text: string): string {
  const literal = /^[\s\uFEFF]*[=+\-@]/.test(text) ? "'" + text : text
  return '"' + literal.replaceAll('"', '""') + '"'
}

export function History({ current }: { current: Analysis }) {
  const firstAllowed = Math.max(2010, current.year - 4)
  const [start, setStart] = useState(Math.max(firstAllowed, current.year - 2))
  const [kind, setKind] = useState<StatementKind>('balance')
  const [mode, setMode] = useState<Mode>('current')
  const [entries, setEntries] = useState<HistoricYear[]>([{ year: current.year, report: current }])
  const [loading, setLoading] = useState('')
  const controllerRef = useRef<AbortController | null>(null)
  useEffect(() => () => controllerRef.current?.abort(), [])

  async function load() {
    controllerRef.current?.abort()
    const controller = new AbortController()
    controllerRef.current = controller
    const { signal } = controller
    setEntries([{ year: current.year, report: current }])
    for (let year = current.year - 1; year >= start; year -= 1) {
      if (signal.aborted) return
      setLoading(`Consultando el ejercicio ${year}…`)
      let entry: HistoricYear
      try {
        const result = await request<Analysis>(api.analysis(current.company.id, year, current.scope), signal, () => {})
        entry = result.currency !== current.currency || result.amount_scale !== current.amount_scale
          ? { year, report: null, note: 'La moneda o la escala difiere del ejercicio principal.' }
          : { year, report: result }
      } catch (cause) {
        if (signal.aborted) return
        entry = {
          year, report: null,
          note: cause instanceof ApiError && cause.status === 404
            ? 'La SMV no publicó un balance para este tipo de reporte.' : 'No se pudo obtener el reporte. Puedes reintentar la consulta.',
        }
      }
      if (signal.aborted) return
      setEntries(previous => [entry, ...previous])
    }
    if (!signal.aborted) setLoading('')
  }

  const byYear = new Map<number, Map<string, AccountRow>>()
  const accounts = new Map<string, AccountRow>()
  for (const entry of [...entries].reverse()) {
    const rows = entry.report?.statements.find(statement => statement.kind === kind)?.rows ?? []
    byYear.set(entry.year, new Map(rows.map(row => [row.code, row])))
    for (const row of rows) {
      if (!accounts.has(row.code)) accounts.set(row.code, row)
    }
  }

  function download() {
    const lines = [
      [csvText('Código'), csvText('Cuenta'), ...entries.map(({ year }) => csvText(
        mode === 'horizontal' ? `${year} vs. ${year - 1}` : String(year),
      ))].join(','),
      ...Array.from(accounts.values(), row => [
        csvText(row.code), csvText(row.name), ...entries.map(({ year }) => byYear.get(year)?.get(row.code)?.[mode] ?? ''),
      ].join(',')),
    ]
    const url = URL.createObjectURL(new Blob(['\uFEFF' + lines.join('\r\n')], { type: 'text/csv;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = `smv-${current.company.id}-${entries[0].year}-${current.year}-${current.scope}-${kind}-${mode}.csv`
    link.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }

  return <section className="card history-panel" aria-labelledby="history-heading">
    <div className="panel-heading">
      <div><h2 id="history-heading">Historial por ejercicio</h2><p>Consulta hasta cinco reportes anuales de la misma empresa y tipo.</p></div>
    </div>
    <form className="history-controls" onSubmit={event => { event.preventDefault(); void load() }}>
      <div className="field">
        <label htmlFor="history-start">Desde</label>
        <select id="history-start" value={start} disabled={loading !== ''} onChange={event => setStart(Number(event.target.value))}>
          {Array.from({ length: current.year - firstAllowed }, (_, index) => firstAllowed + index).map(year => <option key={year}>{year}</option>)}
        </select>
      </div>
      <div className="field">
        <label htmlFor="history-statement">Estado financiero</label>
        <select id="history-statement" value={kind} onChange={event => setKind(event.target.value as StatementKind)}>
          {Object.entries(titles).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </div>
      <div className="field">
        <label htmlFor="history-mode">Vista</label>
        <select id="history-mode" value={mode} onChange={event => setMode(event.target.value as Mode)}>
          {Object.entries(labels).map(([value, label]) => <option key={value} value={value}>{label}</option>)}
        </select>
      </div>
      {loading
        ? <button className="button primary" type="button" onClick={() => {
          controllerRef.current?.abort()
          setLoading('')
        }}>Cancelar consulta</button>
        : <button className="button primary" type="submit">Cargar historial</button>}
      <button type="button" className="button secondary" onClick={download} disabled={loading !== '' || accounts.size === 0}>
        <Download size={17} aria-hidden="true" /> CSV
      </button>
    </form>
    <div role="status" className={loading ? 'notice loading history-status' : 'sr-only'}>
      {loading && <LoaderCircle size={16} aria-hidden="true" />}{loading}
    </div>
    {entries.some(entry => entry.note) && <ul className="history-notes">
      {entries.filter(entry => entry.note).map(entry => <li key={entry.year}>{entry.year} · {entry.note}</li>)}
    </ul>}
    <div className="table-scroll" tabIndex={0} role="region" aria-label={`Historial de ${titles[kind]}`}>
      <table className="history-table">
        <thead><tr><th scope="col">Cuenta</th>{entries.map(({ year }) => <th key={year} scope="col">
          {mode === 'horizontal' ? `${year} vs. ${year - 1}` : year}
        </th>)}</tr></thead>
        <tbody>
          {Array.from(accounts.values(), row => (
            <tr key={row.code} className={row.is_total ? 'total' : undefined}>
              <th scope="row">{row.name}<small>{row.code} · {row.section}{row.per_share ? ' · Por acción' : ''}</small></th>
              {entries.map(({ year }) => <td key={year}>{amount(byYear.get(year)?.get(row.code)?.[mode] ?? null, mode === 'current' ? '' : '%', mode === 'horizontal')}</td>)}
            </tr>
          ))}
          {!accounts.size && <tr><td colSpan={entries.length + 1}>Este estado no está disponible en los ejercicios consultados.</td></tr>}
        </tbody>
      </table>
    </div>
    <p className="table-foot">{currencyName(current.currency, current.amount_scale)}. Cada variación usa la columna comparativa del mismo reporte.</p>
    <ul className="history-sources">
      {entries.map(({ year, report }) => {
        const source = report?.statements.find(statement => statement.kind === kind)
        return source ? <li key={year}>
          <a href={source.url} target="_blank" rel="noopener noreferrer">Fuente {year}</a> · {displayDate(source.retrieved_at)}
        </li> : null
      })}
    </ul>
  </section>
}
