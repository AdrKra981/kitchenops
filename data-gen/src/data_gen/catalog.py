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
class Catalog:
    tenants: list[Tenant]
    restaurants: list[Restaurant]
    products: list[Product]
    suppliers: list[Supplier]
    menu_items: list[MenuItem]
    recipe_lines: list[RecipeLine]

def build_catalog() -> Catalog:
    # --- tenant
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

    # --- restaurant (child of tenant)
    dublin = Restaurant(
        id=make_id("restaurant", harbour.id, "Dublin Docks"),
        tenant_id=harbour.id,
        name="Dublin Docks",
        country_code="IE",
    )

    valletta = Restaurant(
        id=make_id("restaurant", malta.id, "Valletta Central"),
        tenant_id=malta.id,
        name="Valletta Central",
        country_code="MT",
    )

    galway = Restaurant(
        id=make_id("restaurant", harbour.id, "Galway Bay"),
        tenant_id=harbour.id,
        name="Galway Bay",
        country_code="IE",
    )

    # --- product (belongs to the tenant, not a restaurant)
    salmon = Product(
        id=make_id("product", harbour.id, "Salmon"),
        tenant_id=harbour.id,
        name="Salmon",
        unit="kg",
    )

    potatoes = Product(
        id=make_id("product", harbour.id, "Potatoes"),
        tenant_id=harbour.id,
        name="Potatoes",
        unit="kg",
    )

    bread_roll = Product(
        id=make_id("product", harbour.id, "Bread roll"),
        tenant_id=harbour.id,
        name="Bread roll",
        unit="piece",
    )

    pasta = Product(
        id=make_id("product", malta.id, "Pasta"),
        tenant_id=malta.id,
        name="Pasta",
        unit="kg",
    )

    tomato_sauce = Product(
        id=make_id("product", malta.id, "Tomato sauce"),
        tenant_id=malta.id,
        name="Tomato sauce",
        unit="l",
    )

    chicken = Product(
        id=make_id("product", malta.id, "Chicken"),
        tenant_id=malta.id,
        name="Chicken",
        unit="kg",
    )

    lettuce = Product(
        id=make_id("product", malta.id, "Lettuce"),
        tenant_id=malta.id,
        name="Lettuce",
        unit="kg",
    )

    # --- menu item (belongs to a restaurant)
    salmon_bowl = MenuItem(
        id=make_id("menu_item", dublin.id, "Salmon bowl"),
        tenant_id=harbour.id,
        restaurant_id=dublin.id,
        name="Salmon bowl",
        price=Decimal("18.50"),
    )

    pasta_dish = MenuItem(
        id=make_id("menu_item", valletta.id, "Pasta dish"),
        tenant_id=malta.id,
        restaurant_id=valletta.id,
        name="Pasta dish",
        price=Decimal("12.50"),
    )

    chicken_salad = MenuItem(
        id=make_id("menu_item", valletta.id, "Chicken salad"),
        tenant_id=malta.id,
        restaurant_id=valletta.id,
        name="Chicken salad",
        price=Decimal("15.50"),
    )

    fish_and_chips = MenuItem(
        id=make_id("menu_item", galway.id, "Fish and chips"),
        tenant_id=harbour.id,
        restaurant_id=galway.id,
        name="Fish and chips",
        price=Decimal("18.50"),
    )

    steak = MenuItem(
        id=make_id("menu_item", galway.id, "Steak"),
        tenant_id=harbour.id,
        restaurant_id=galway.id,
        name="Steak",
        price=Decimal("18.50"),
    )

    beef = Product(
        id=make_id("product", harbour.id, "Beef"),
        tenant_id=harbour.id,
        name="Beef",
        unit="kg",
    )

    fries = Product(
        id=make_id("product", harbour.id, "Fries"),
        tenant_id=harbour.id,
        name="Fries",
        unit="kg",
    )

    cod = Product(
        id=make_id("product", harbour.id, "Cod"),
        tenant_id=harbour.id,
        name="Cod",
        unit="kg",
    )


    # --- recipe line: dish -> product -> quantity in the product's unit (0.180 kg = 180 g)
    salmon_bowl_salmon = RecipeLine(
        id=make_id("recipe_line", salmon_bowl.id, salmon.id),
        tenant_id=harbour.id,
        menu_item_id=salmon_bowl.id,
        product_id=salmon.id,
        quantity=Decimal("0.180"),
    )

    pasta_dish_pasta = RecipeLine(
        id=make_id("recipe_line", pasta_dish.id, pasta.id),
        tenant_id=malta.id,
        menu_item_id=pasta_dish.id,
        product_id=pasta.id,
        quantity=Decimal("0.100"),
    )

    pasta_dish_tomato_sauce = RecipeLine(
        id=make_id("recipe_line", pasta_dish.id, tomato_sauce.id),
        tenant_id=malta.id,
        menu_item_id=pasta_dish.id,
        product_id=tomato_sauce.id,
        quantity=Decimal("0.200"),
    )

    chicken_salad_chicken = RecipeLine(
        id=make_id("recipe_line", chicken_salad.id, chicken.id),
        tenant_id=malta.id,
        menu_item_id=chicken_salad.id,
        product_id=chicken.id,
        quantity=Decimal("0.150"),
    )

    chicken_salad_lettuce = RecipeLine(
        id=make_id("recipe_line", chicken_salad.id, lettuce.id),
        tenant_id=malta.id,
        menu_item_id=chicken_salad.id,
        product_id=lettuce.id,
        quantity=Decimal("0.050"),
    )

    fish_and_chips_cod = RecipeLine(
        id=make_id("recipe_line", fish_and_chips.id, cod.id),
        tenant_id=harbour.id,
        menu_item_id=fish_and_chips.id,
        product_id=cod.id,
        quantity=Decimal("0.180"),
    )

    fish_and_chips_fries = RecipeLine(
        id=make_id("recipe_line", fish_and_chips.id, fries.id),
        tenant_id=harbour.id,
        menu_item_id=fish_and_chips.id,
        product_id=fries.id,
        quantity=Decimal("0.200"),
    )

    steak_beef = RecipeLine(
        id=make_id("recipe_line", steak.id, beef.id),
        tenant_id=harbour.id,
        menu_item_id=steak.id,
        product_id=beef.id,
        quantity=Decimal("0.150"),
    )

    # --- supplier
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

    return Catalog(
        tenants=[harbour, malta],
        restaurants=[dublin, valletta, galway],
        products=[salmon, potatoes, bread_roll, pasta, tomato_sauce, chicken, lettuce, cod, fries, beef],
        suppliers=[atlantic_sea_foods, mcfarm, malta_dry_goods],
        menu_items=[salmon_bowl, pasta_dish, chicken_salad, fish_and_chips, steak],
        recipe_lines=[salmon_bowl_salmon, pasta_dish_pasta, pasta_dish_tomato_sauce, chicken_salad_chicken, chicken_salad_lettuce, fish_and_chips_cod, fish_and_chips_fries, steak_beef],
    )
        