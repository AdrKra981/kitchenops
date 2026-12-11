import { money, type Order } from './run'

export function OrderLines({ order }: { order: Order }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full table-fixed text-sm">
        <caption className="sr-only">Items for {order.supplier_name}</caption>
        <thead className="text-[12px] text-muted">
          <tr className="border-b border-line [&>th]:py-2 [&>th]:font-medium">
            <th className="text-left">Product</th><th className="w-32 text-right">Quantity</th><th className="w-32 text-right">Unit price</th><th className="w-36 text-right">Value</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line/70">
          {order.lines.map(line => (
            <tr key={line.product_id} className="[&>*]:py-2">
              <th scope="row" className="text-left font-normal">{line.name}</th>
              <td className="text-right tabular-nums">{line.quantity} <span className="text-muted">{line.unit}</span></td>
              <td className="text-right tabular-nums text-muted">{money(Number(line.unit_price), order.currency)}</td>
              <td className="text-right font-medium tabular-nums">{money(Number(line.quantity) * Number(line.unit_price), order.currency)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
