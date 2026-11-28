import { ArrowUpRight, ChartNoAxesColumnIncreasing, FlaskConical, Globe2, LoaderCircle, Search, SlidersHorizontal } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import type { FormEvent } from 'react'
import { api, request } from './api'
import type { Analysis, Catalog, Scope } from './api'
import { Report } from './Report'

const currentYear = new Date().getFullYear()
const years = Array.from({ length: currentYear - 2009 }, (_, index) => currentYear - index)
type Busy = 'demo' | 'catalog' | 'analysis' | null

export function App() {
  const [year, setYear] = useState(currentYear - 1)
  const [scope, setScope] = useState<Scope>('individual')
  const [query, setQuery] = useState('')
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [company, setCompany] = useState('')
  const [analysis, setAnalysis] = useState<Analysis | null>(null)
  const [busy, setBusy] = useState<Busy>('demo')
  const [syncing, setSyncing] = useState(false)
  const [error, setError] = useState('')
  const requestRef = useRef<AbortController | null>(null)

  useEffect(() => {
    const controller = new AbortController()
    requestRef.current = controller
    request<Analysis>(api.demo, controller.signal, () => {}).then(result => {
      if (!controller.signal.aborted) setAnalysis(result)
    }).catch((cause: unknown) => {
      if (!controller.signal.aborted) setError(message(cause))
    }).finally(() => {
      if (!controller.signal.aborted) setBusy(null)
    })
    return () => requestRef.current?.abort()
  }, [])

  async function run<T>(mode: Busy, endpoint: string, finish: (result: T) => void) {
    requestRef.current?.abort()
    const controller = new AbortController()
    requestRef.current = controller
    setBusy(mode)
    setSyncing(false)
    setError('')
    try {
      const result = await request<T>(endpoint, controller.signal, () => setSyncing(true))
      if (!controller.signal.aborted) finish(result)
    } catch (cause) {
      if (!controller.signal.aborted) setError(message(cause))
    } finally {
      if (!controller.signal.aborted) {
        setBusy(null)
        setSyncing(false)
      }
    }
  }

  function search(event: FormEvent) {
    event.preventDefault()
    setCatalog(null)
    setCompany('')
    void run<Catalog>('catalog', api.catalog(year, scope, query), result => {
      setCatalog(result)
      setCompany(result.companies[0]?.id ?? '')
    })
  }

  function resetResults() {
    setCatalog(null)
    setCompany('')
    setError('')
  }

  const status = syncing ? 'Consultando a la SMV…' :
    busy === 'demo' ? 'Cargando el ejemplo…' :
    busy === 'catalog' ? 'Buscando empresas…' : busy === 'analysis' ? 'Preparando el análisis…' : ''

  return (
    <>
      <a className="skip" href="#analisis">Saltar al análisis</a>
      <header className="topbar">
        <div className="shell top-inner">
          <div className="brand">
            <span className="brand-mark"><ChartNoAxesColumnIncreasing size={23} aria-hidden="true" /></span>
            <div><strong>Balance <span>SMV</span></strong><small>Análisis financiero</small></div>
          </div>
          <a className="source-link" href="https://mvnet.smv.gob.pe/SMV.OpenData.Web/Views/Datasets/Informacion_Financiera.aspx"
            target="_blank" rel="noopener noreferrer"><Globe2 size={17} aria-hidden="true" /> Fuente oficial <ArrowUpRight size={14} aria-hidden="true" /></a>
        </div>
      </header>

      <div className="shell workspace">
        <aside className="side" aria-labelledby="search-heading">
          <section className="card controls">
            <div className="side-heading">
              <span className="side-icon"><SlidersHorizontal size={18} aria-hidden="true" /></span>
              <div><h2 id="search-heading">Nueva consulta</h2><p>Estados financieros anuales</p></div>
            </div>
            <form onSubmit={search}>
              <fieldset disabled={busy !== null}>
                <div className="field">
                  <label htmlFor="company-query">Empresa o RUC</label>
                  <div className="search-field">
                    <Search size={17} aria-hidden="true" />
                    <input id="company-query" type="search" maxLength={100} placeholder="Ej. Pacasmayo"
                      value={query} onChange={event => { setQuery(event.target.value); resetResults() }} />
                  </div>
                </div>
                <div className="form-grid">
                  <div className="field">
                    <label htmlFor="report-year">Ejercicio</label>
                    <select id="report-year" value={year} onChange={event => { setYear(Number(event.target.value)); resetResults() }}>
                      {years.map(value => <option key={value}>{value}</option>)}
                    </select>
                  </div>
                  <div className="field">
                    <label htmlFor="report-scope">Tipo</label>
                    <select id="report-scope" value={scope} onChange={event => { setScope(event.target.value as Scope); resetResults() }}>
                      <option value="individual">Individual</option><option value="consolidado">Consolidado</option>
                    </select>
                  </div>
                </div>
                <button type="submit" className="button primary"><Search size={17} aria-hidden="true" /> Buscar empresas</button>
              </fieldset>
            </form>

            {catalog && catalog.companies.length > 0 && (
              <div className="catalog">
                <div className="field">
                  <label htmlFor="company-choice">Empresa encontrada</label>
                  <select id="company-choice" disabled={busy !== null} value={company}
                    onChange={event => setCompany(event.target.value)}>
                    {catalog.companies.map(item => <option key={item.id} value={item.id}>{item.name}</option>)}
                  </select>
                </div>
                <button type="button" className="button primary" disabled={!company || busy !== null}
                  onClick={() => void run<Analysis>('analysis', api.analysis(company, catalog.year, catalog.scope), setAnalysis)}>
                  Ver análisis <ArrowUpRight size={17} aria-hidden="true" />
                </button>
              </div>
            )}
            {catalog?.companies.length === 0 &&
              <p className="notice">No encontramos empresas para ese ejercicio y tipo. Prueba con otro nombre o año.</p>}
            <div role="status" className={status ? 'notice loading' : 'sr-only'}>
              {status && <LoaderCircle size={16} aria-hidden="true" />}{status}
            </div>
            {error && <p role="alert" className="notice error">{error}</p>}
          </section>

          <section className="card example">
            <div className="example-label"><FlaskConical size={18} aria-hidden="true" /><h2>Datos de ejemplo</h2></div>
            <p>Explora el reporte anual individual de Cementos Pacasmayo para 2024.</p>
            <button type="button" className="button secondary" disabled={busy !== null}
              onClick={() => void run<Analysis>('demo', api.demo, setAnalysis)}>
              Abrir ejemplo <ArrowUpRight size={16} aria-hidden="true" />
            </button>
          </section>
        </aside>

        <main id="analisis" className="report" tabIndex={-1} aria-busy={busy === 'analysis' || busy === 'demo'}>
          {analysis ? <Report key={`${analysis.company.id}-${analysis.year}-${analysis.scope}-${analysis.demo}`} analysis={analysis} /> :
            <div className="card empty-report">
              <ChartNoAxesColumnIncreasing size={32} aria-hidden="true" />
              <h1>Análisis financiero</h1>
              <p>{busy ? 'Preparando los estados, comparativos y ratios.' : 'Busca una empresa o abre el ejemplo de Pacasmayo.'}</p>
            </div>}
        </main>
      </div>

      <footer className="shell footer"><span>Balance SMV</span><span>Proyecto independiente · Perú</span></footer>
    </>
  )
}

function message(cause: unknown) {
  return cause instanceof Error ? cause.message : 'Ocurrió un error al procesar la consulta.'
}
