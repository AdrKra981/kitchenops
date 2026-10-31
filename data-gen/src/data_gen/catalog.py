from uuid import UUID
from decimal import Decimal
from dataclasses import dataclass
from data_gen.ids import make_id

@dataclass
class Tenant:
    id: UUID
    name: str
    default_country_code: str

@dataclass
class Restaurant:
    id: UUID
    tenant_id: UUID
    name: str
    country_code: str

@dataclass
class Product:
    id: UUID
    tenant_id: UUID
    name: str
    unit: str  # e.g. 'kg', 'l', 'piece'

@dataclass
class Supplier:
    id: UUID
    tenant_id: UUID
    name: str
    country_code: str
    vat_number: str | None
    order_email: str

@dataclass
class MenuItem:
    id: UUID
    tenant_id: UUID
    restaurant_id: UUID
    name: str
    price: Decimal

@dataclass
class RecipeLine:
    id: UUID
    tenant_id: UUID
    menu_item_id: UUID
    product_id: UUID
    quantity: Decimal

@dataclass
class Offer:
    supplier: Supplier
    product: Product
    base_price: Decimal

@dataclass 
class Catalog:
    tenants: list[Tenant]
    restaurants: list[Restaurant]
    products: list[Product]
    suppliers: list[Supplier]
    menu_items: list[MenuItem]
    recipe_lines: list[RecipeLine]
    offers: list[Offer]

def build_catalog() -> Catalog:
    # --- tenants
    harbour = Tenant(
        id=make_id("tenant", "Harbour Bistro Group"),
        name="Harbour Bistro Group",
        default_country_code="IE",
    )
    malta = Tenant(
        id=make_id("tenant", "Malta Eateries"),
        name="Malta Eateries",
        default_country_code="MT",
    )

    # --- restaurants (child of tenant)
    dublin = Restaurant(
        id=make_id("restaurant", harbour.id, "Dublin Docks"),
        tenant_id=harbour.id,
        name="Dublin Docks",
        country_code="IE",
    )
    galway = Restaurant(
        id=make_id("restaurant", harbour.id, "Galway Bay"),
        tenant_id=harbour.id,
        name="Galway Bay",
        country_code="IE",
    )
    valletta = Restaurant(
        id=make_id("restaurant", malta.id, "Valletta Central"),
        tenant_id=malta.id,
        name="Valletta Central",
        country_code="MT",
    )

    # --- products (belong to the tenant, not a restaurant)
    def product(tenant: Tenant, name: str, unit: str) -> Product:
        return Product(id=make_id("product", tenant.id, name), tenant_id=tenant.id, name=name, unit=unit)

    salmon = product(harbour, "Salmon", "kg")
    cod = product(harbour, "Cod", "kg")
    beef = product(harbour, "Beef", "kg")
    potatoes = product(harbour, "Potatoes", "kg")
    fries = product(harbour, "Fries", "kg")
    rice = product(harbour, "Rice", "kg")
    mixed_vegetables = product(harbour, "Mixed vegetables", "kg")
    flour = product(harbour, "Flour", "kg")
    butter = product(harbour, "Butter", "kg")
    teriyaki_sauce = product(harbour, "Teriyaki sauce", "l")
    frying_oil = product(harbour, "Frying oil", "l")
    bread_roll = product(harbour, "Bread roll", "piece")

    pasta = product(malta, "Pasta", "kg")
    tomato_sauce = product(malta, "Tomato sauce", "l")
    parmesan = product(malta, "Parmesan", "kg")
    olive_oil = product(malta, "Olive oil", "l")
    chicken = product(malta, "Chicken", "kg")
    lettuce = product(malta, "Lettuce", "kg")
    tomatoes = product(malta, "Tomatoes", "kg")
    salad_dressing = product(malta, "Salad dressing", "l")

    # --- menu items (belong to a restaurant)
    def menu_item(restaurant: Restaurant, name: str, price: str) -> MenuItem:
        return MenuItem(
            id=make_id("menu_item", restaurant.id, name),
            tenant_id=restaurant.tenant_id,
            restaurant_id=restaurant.id,
            name=name,
            price=Decimal(price),
        )

    salmon_bowl = menu_item(dublin, "Salmon bowl", "18.50")
    fish_and_chips = menu_item(galway, "Fish and chips", "15.50")
    steak = menu_item(galway, "Steak", "26.00")
    pasta_dish = menu_item(valletta, "Pasta dish", "12.50")
    chicken_salad = menu_item(valletta, "Chicken salad", "13.50")

    # --- recipe lines: dish -> product -> quantity in the product's unit (0.180 kg = 180 g)
    def line(dish: MenuItem, prod: Product, quantity: str) -> RecipeLine:
        return RecipeLine(
            id=make_id("recipe_line", dish.id, prod.id),
            tenant_id=dish.tenant_id,
            menu_item_id=dish.id,
            product_id=prod.id,
            quantity=Decimal(quantity),
        )

    recipe_lines = [
        line(salmon_bowl, salmon, "0.180"),
        line(salmon_bowl, rice, "0.120"),
        line(salmon_bowl, mixed_vegetables, "0.100"),
        line(salmon_bowl, teriyaki_sauce, "0.030"),

        line(fish_and_chips, cod, "0.200"),
        line(fish_and_chips, fries, "0.250"),
        line(fish_and_chips, flour, "0.050"),
        line(fish_and_chips, frying_oil, "0.050"),

        line(steak, beef, "0.250"),
        line(steak, potatoes, "0.200"),
        line(steak, butter, "0.020"),

        line(pasta_dish, pasta, "0.120"),
        line(pasta_dish, tomato_sauce, "0.150"),
        line(pasta_dish, parmesan, "0.020"),
        line(pasta_dish, olive_oil, "0.015"),

        line(chicken_salad, chicken, "0.180"),
        line(chicken_salad, lettuce, "0.080"),
        line(chicken_salad, tomatoes, "0.080"),
        line(chicken_salad, salad_dressing, "0.040"),
    ]

    # --- suppliers
    atlantic_sea_foods = Supplier(
        id=make_id("supplier", harbour.id, "Atlantic Sea Foods"),
        tenant_id=harbour.id,
        name="Atlantic Sea Foods",
        country_code="IE",
        vat_number="IE12345678",
        order_email="test1@example.com",
    )
    mcfarm = Supplier(
        id=make_id("supplier", harbour.id, "McFarm"),
        tenant_id=harbour.id,
        name="McFarm",
        country_code="IE",
        vat_number="IE12345679",
        order_email="test2@example.com",
    )
    malta_dry_goods = Supplier(
        id=make_id("supplier", malta.id, "Malta Dry Goods"),
        tenant_id=malta.id,
        name="Malta Dry Goods",
        country_code="MT",
        vat_number="MT12345680",
        order_email="test3@example.com",
    )

    # --- offers: base price per product unit (EUR, excl. VAT); assumed wholesale prices for synthetic data.
    # The salmon price increase from 2026-03-01 (ADR-006 anomaly) is applied in prices.py, not here.
    offers = [
        Offer(atlantic_sea_foods, salmon, Decimal("22.00")),
        Offer(atlantic_sea_foods, cod, Decimal("16.00")),

        Offer(mcfarm, beef, Decimal("28.00")),
        Offer(mcfarm, potatoes, Decimal("1.20")),
        Offer(mcfarm, fries, Decimal("2.20")),
        Offer(mcfarm, rice, Decimal("2.00")),
        Offer(mcfarm, mixed_vegetables, Decimal("3.50")),
        Offer(mcfarm, teriyaki_sauce, Decimal("6.00")),
        Offer(mcfarm, flour, Decimal("1.00")),
        Offer(mcfarm, frying_oil, Decimal("2.50")),
        Offer(mcfarm, butter, Decimal("9.00")),
        Offer(mcfarm, bread_roll, Decimal("0.35")),

        Offer(malta_dry_goods, pasta, Decimal("2.00")),
        Offer(malta_dry_goods, tomato_sauce, Decimal("3.00")),
        Offer(malta_dry_goods, parmesan, Decimal("18.00")),
        Offer(malta_dry_goods, olive_oil, Decimal("9.00")),
        Offer(malta_dry_goods, chicken, Decimal("9.00")),
        Offer(malta_dry_goods, lettuce, Decimal("4.00")),
        Offer(malta_dry_goods, tomatoes, Decimal("2.50")),
        Offer(malta_dry_goods, salad_dressing, Decimal("5.00")),
    ]

    return Catalog(
        tenants=[harbour, malta],
        restaurants=[dublin, galway, valletta],
        products=[
            salmon, cod, beef, potatoes, fries, rice, mixed_vegetables, flour, butter,
            teriyaki_sauce, frying_oil, bread_roll,
            pasta, tomato_sauce, parmesan, olive_oil, chicken, lettuce, tomatoes, salad_dressing,
        ],
        suppliers=[atlantic_sea_foods, mcfarm, malta_dry_goods],
        menu_items=[salmon_bowl, fish_and_chips, steak, pasta_dish, chicken_salad],
        recipe_lines=recipe_lines,
        offers=offers,
    )
