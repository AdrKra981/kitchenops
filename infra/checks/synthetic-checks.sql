BEGIN;
WITH salmon_sales AS (
    SELECT s.tenant_id, s.menu_item_id, s.sale_date, s.quantity, s.revenue
    FROM sales_daily s
    JOIN menu_items m
        ON s.menu_item_id = m.id
        AND s.tenant_id = m.tenant_id
    WHERE m.name = 'Salmon bowl'
),
monthly_revenue AS (
    SELECT date_trunc('month', sale_date)::date AS month,
           sum(revenue) AS revenue
    FROM salmon_sales
    GROUP BY date_trunc('month', sale_date)::date
),
monthly_cost AS (
    SELECT date_trunc('month', s.sale_date)::date AS month,
           sum(s.quantity * rl.quantity * sp.price) AS cost
    FROM salmon_sales s
    JOIN recipe_lines rl
        ON rl.menu_item_id = s.menu_item_id
        AND rl.tenant_id = s.tenant_id
    JOIN supplier_prices sp
        ON sp.product_id = rl.product_id
        AND sp.tenant_id = rl.tenant_id
        AND daterange(sp.valid_from, sp.valid_to, '[)') @> s.sale_date
    GROUP BY date_trunc('month', s.sale_date)::date
)
SELECT r.month, r.revenue, c.cost,
       round(100.0 * c.cost / NULLIF(r.revenue, 0), 2) AS food_cost_pct
FROM monthly_revenue r
JOIN monthly_cost c ON c.month = r.month
ORDER BY r.month;

COMMIT;
