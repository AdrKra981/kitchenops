from pathlib import Path
import numpy as np
from data_gen.catalog import build_catalog, Tenant, Restaurant, Product, Supplier, MenuItem, RecipeLine
from data_gen.prices import build_prices, SupplierPrice
from data_gen.sales import build_sales, SalesDaily
from data_gen.writer import write_csv

OUTPUT_DIR = Path(__file__).resolve().parents[1] / "output"   # data-gen/outp=t
SEED = 20261031

def main() -> None:
    catalog = build_catalog()
    write_csv(OUTPUT_DIR / "tenants.csv", Tenant, catalog.tenants)
    write_csv(OUTPUT_DIR / "restaurants.csv", Restaurant, catalog.restaurants)
    write_csv(OUTPUT_DIR / "products.csv", Product, catalog.products)
    write_csv(OUTPUT_DIR / "suppliers.csv", Supplier, catalog.suppliers)
    write_csv(OUTPUT_DIR / "menu_items.csv", MenuItem, catalog.menu_items)
    write_csv(OUTPUT_DIR / "recipe_lines.csv", RecipeLine, catalog.recipe_lines)
    prices = build_prices(catalog)
    write_csv(OUTPUT_DIR / "supplier_prices.csv", SupplierPrice, prices)
    rng = np.random.default_rng(SEED)
    sales = build_sales(catalog, rng)
    write_csv(OUTPUT_DIR / "sales_daily.csv", SalesDaily, sales)

if __name__ == "__main__":
    main()