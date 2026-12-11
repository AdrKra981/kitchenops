import { money, type Order } from './run'

export function OrderLines({ order }: { order: Order }) {
  return (
    <table>
      <caption>Items for {order.supplier_name}</caption>
      <thead>
        <tr><th>Product</th><th>Quantity</th><th>Unit price</th><th>Value</th></tr>
      </thead>
      <tbody>
        {order.lines.map(line => (
          <tr key={line.product_id}>
            <th scope="row">{line.name}</th>
            <td>{line.quantity} {line.unit}</td>
            <td>{money(Number(line.unit_price), order.currency)}</td>
            <td>{money(Number(line.quantity) * Number(line.unit_price), order.currency)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
