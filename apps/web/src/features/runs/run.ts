export type Order = {
  id: string
  supplier_id: string
  supplier_name: string
  status: string
  currency: string
  total: string | null
  lines: {
    product_id: string
    name: string
    unit: string
    quantity: string
    unit_price: string
  }[]
}

export type Run = {
  thread_id: string
  created_at: string
  has_decided_orders: boolean
  orders: Order[]
}

export function money(value: number, currency: string) {
  return new Intl.NumberFormat(undefined, { style: 'currency', currency, currencyDisplay: 'code' }).format(value)
}
