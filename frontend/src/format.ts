import type { Amount, StatementKind } from './api'

const decimal = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2 })
const signed = new Intl.NumberFormat('es-PE', { maximumFractionDigits: 2, signDisplay: 'exceptZero' })
const date = new Intl.DateTimeFormat('es-PE', { day: 'numeric', month: 'short', year: 'numeric' })

export const titles: Record<StatementKind, string> = {
  balance: 'Situación financiera',
  resultados: 'Estado de resultados',
  flujo: 'Flujo de efectivo',
}

export function amount(value: Amount, unit = '', showSign = false) {
  if (value === null) return '—'
  return (showSign ? signed : decimal).format(Number(value)) + unit
}

export function displayDate(value: string) {
  return date.format(new Date(value))
}

export function currencyName(currency: string | null, scale: number) {
  return [scale === 1000 ? 'Miles de' : 'Importes en', currency?.toLocaleLowerCase('es-PE') || 'moneda sin informar'].join(' ')
}
