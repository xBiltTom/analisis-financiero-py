export type Scope = 'individual' | 'consolidado'
export type StatementKind = 'balance' | 'resultados' | 'flujo'
export type Amount = string | null

export interface Company {
  id: string
  name: string
  ruc: string | null
  sector: string | null
}

export interface Catalog {
  year: number
  scope: Scope
  retrieved_at: string
  companies: Company[]
}

export interface AccountRow {
  code: string
  name: string
  current: Amount
  previous: Amount
  section: string
  is_total: boolean
  per_share: boolean
  vertical_base: string | null
  vertical: Amount
  change: Amount
  horizontal: Amount
}

export interface Statement {
  kind: StatementKind
  url: string
  retrieved_at: string
  rows: AccountRow[]
}

export interface Ratio {
  id: string
  name: string
  unit: string
  formula: string
  value: Amount
  inputs: { code: string; name: string; year: number; value: Amount }[]
}

export interface Analysis {
  company: Company
  year: number
  previous_year: number
  scope: Scope
  currency: string | null
  amount_scale: number
  demo: boolean
  statements: Statement[]
  ratios: Ratio[]
  warnings: string[]
}

export const api = {
  demo: '/api/demo',
  catalog: (year: number, scope: Scope, query: string) => '/api/companies?' + new URLSearchParams({
    year: String(year), scope, q: query,
  }),
  analysis: (company: string, year: number, scope: Scope) =>
    `/api/analyses/${encodeURIComponent(company)}?year=${year}&scope=${scope}`,
  export: (report: Analysis) => report.demo
    ? '/api/demo/export.xlsx'
    : `/api/analyses/${encodeURIComponent(report.company.id)}/export.xlsx?year=${report.year}&scope=${report.scope}`,
}

function delay(ms: number, signal: AbortSignal): Promise<void> {
  return new Promise((resolve, reject) => {
    signal.throwIfAborted()
    const cancel = () => {
      window.clearTimeout(timer)
      reject(signal.reason)
    }
    const timer = window.setTimeout(() => {
      signal.removeEventListener('abort', cancel)
      resolve()
    }, ms)
    signal.addEventListener('abort', cancel, { once: true })
  })
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

export async function request<T>(path: string, signal: AbortSignal, onSync: () => void): Promise<T> {
  const deadline = Date.now() + 90_000
  const requestSignal = AbortSignal.any([signal, AbortSignal.timeout(90_000)])
  try {
    while (Date.now() < deadline) {
      const response = await fetch(path, { signal: requestSignal })
      if (response.status === 202) {
        onSync()
        const header = Number(response.headers.get('Retry-After'))
        await delay((Number.isFinite(header) && header > 0 ? header : 2) * 1000, requestSignal)
        continue
      }
      if (!response.ok) {
        const data = await response.json().catch(() => null)
        throw new ApiError(
          typeof data?.detail === 'string' ? data.detail : 'La aplicación no pudo completar la consulta.',
          response.status,
        )
      }
      return await response.json() as T
    }
  } catch (error) {
    if (signal.aborted) throw error
    if (error instanceof DOMException && error.name === 'TimeoutError') {
      throw new Error('La SMV está tardando en responder. Puedes intentar de nuevo en unos minutos.')
    }
    if (error instanceof TypeError) throw new Error('No pudimos conectar con el servicio de análisis.')
    throw error
  }
  throw new Error('La SMV está tardando en responder. Puedes intentar de nuevo en unos minutos.')
}

export const fold = (text: string) => text.toLocaleLowerCase('es-PE').normalize('NFD').replace(/\p{Diacritic}/gu, '')
