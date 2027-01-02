"""Generators for realistic product names, order dates, and timelines."""
from datetime import datetime, timedelta

# Brand lists per category (curated -- brands appear only in sensible categories)
ELECTRONICS_BRANDS = [
    "Samsung", "Apple", "Sony", "Bose", "LG", "Philips",
    "Google", "Microsoft", "Dell", "HP", "Lenovo", "Asus",
    "Canon", "Nikon", "GoPro", "Garmin",
]
APPAREL_BRANDS = ["Nike", "Adidas", "Levis", "Under Armour", "Puma", "Reebok", "Columbia", "The North Face"]
GROCERY_BRANDS = ["Kraft", "Pepsi", "Coca-Cola", "Nestle", "Kellogg's", "General Mills", "Campbell's", "Heinz"]
HOME_BRANDS = ["IKEA", "Philips", "Dyson", "KitchenAid", "Cuisinart", "Pyrex", "OXO", "Crate&Barrel"]
TOYS_BRANDS = ["Hasbro", "Mattel", "LEGO", "Melissa & Doug", "Fisher-Price", "Playmobil"]
OFFICE_BRANDS = ["Faber-Castell", "3M", "Post-it", "Sharpie", "Staples", "Moleskine", "Pilot"]
SPORTS_BRANDS = ["Wilson", "Spalding", "Nike", "Adidas", "Under Armour", "Callaway", "Rawlings"]
BEAUTY_BRANDS = ["L'Oreal", "Maybelline", "Neutrogena", "Dove", "Nivea", "Olay", "Cetaphil"]

BRANDS_BY_CATEGORY = {
    "electronics": ELECTRONICS_BRANDS,
    "apparel": APPAREL_BRANDS,
    "grocery": GROCERY_BRANDS,
    "home-kitchen": HOME_BRANDS,
    "toys": TOYS_BRANDS,
    "office-supplies": OFFICE_BRANDS,
    "sports": SPORTS_BRANDS,
    "beauty": BEAUTY_BRANDS,
}

# Sub-category product templates -- made-up model names, category-fitting
PRODUCT_TEMPLATES = {
    "headphones": ["Wireless Headphones {m}", "Noise Cancelling Headphones {m}", "Earbuds {m}"],
    "laptops": ["Laptop {m}", "Notebook {m}", "Ultrabook {m}"],
    "smartphones": ["Smartphone {m}", "Phone {m}", "Mobile {m}"],
    "tvs": ["4K TV {m}", "Smart TV {m}", "OLED TV {m}"],
    "menswear": ["T-Shirt {m}", "Hoodie {m}", "Sneakers {m}", "Jacket {m}"],
    "womenswear": ["Sneakers {m}", "Top {m}", "Jeans {m}", "Dress {m}"],
    "snacks": ["Snack Pack {m}", "Chips {m}", "Cookies {m}", "Mac & Cheese {m}"],
    "beverages": ["Soda 12pk {m}", "Juice {m}", "Water {m}", "Coffee {m}"],
    "cookware": ["Pan {m}", "Air Fryer {m}", "Pot {m}", "Kettle {m}"],
    "bedding": ["Bed Frame {m}", "Duvet {m}", "Pillow {m}", "Sheet Set {m}"],
    "board-games": ["Board Game {m}", "Card Game {m}", "Puzzle {m}"],
    "plush-toys": ["Plush {m}", "Action Figure {m}", "Doll {m}"],
    "paper": ["Notebook {m}", "Paper Ream {m}", "Notepad {m}"],
    "writing": ["Pencil Set {m}", "Pen Pack {m}", "Marker Set {m}"],
    "fitness": ["Yoga Mat {m}", "Dumbbell {m}", "Resistance Band {m}"],
    "outdoor": ["Tent {m}", "Sleeping Bag {m}", "Backpack {m}"],
    "skincare": ["Face Wash {m}", "Moisturizer {m}", "Serum {m}"],
    "haircare": ["Shampoo {m}", "Conditioner {m}", "Hair Oil {m}"],
}

# Realistic price ranges per sub-category (USD)
PRICE_RANGES = {
    "headphones": (29, 449), "laptops": (399, 1899), "smartphones": (299, 1299),
    "tvs": (199, 2499), "menswear": (19, 199), "womenswear": (19, 199),
    "snacks": (3, 19), "beverages": (5, 25), "cookware": (19, 299),
    "bedding": (19, 299), "board-games": (9, 89), "plush-toys": (7, 79),
    "paper": (3, 29), "writing": (4, 39), "fitness": (9, 199),
    "outdoor": (19, 399), "skincare": (7, 89), "haircare": (5, 69),
}

# Seasonality -- order counts per month (relative weight; higher Nov, Dec, Aug-Sep)
MONTH_WEIGHTS = {
    1: 1.5,   # January (returns season)
    2: 0.8, 3: 0.9, 4: 0.9, 5: 0.9, 6: 0.9, 7: 0.9,
    8: 1.2, 9: 1.2,   # Back-to-school
    10: 1.0,
    11: 2.0,          # Black Friday / Cyber Monday
    12: 1.6,          # December holidays
}

# Returns seasonality -- refunds are higher in January
RETURN_MONTH_WEIGHTS = {1: 2.0, 2: 1.1, 12: 1.3}
DEFAULT_RETURN_MONTH_WEIGHT = 1.0


def make_model_name(rng):
    """Make a made-up model name like 'X100' or 'Pro 7'."""
    prefixes = ["X", "Pro", "Air", "Max", "Lite", "Ultra", "V", "M", "S", "Z"]
    return f"{rng.choice(prefixes)}{rng.randint(100, 999)}"


def product_name_for(rng, sub_category, brand):
    templates = PRODUCT_TEMPLATES.get(sub_category, ["Item {m}"])
    template = rng.choice(templates)
    return f"{brand} {template.format(m=make_model_name(rng))}"


def price_for(rng, sub_category):
    lo, hi = PRICE_RANGES.get(sub_category, (9, 99))
    # round to .99
    base = rng.uniform(lo, hi)
    return round(base) + 0.99


def weighted_month(rng, weights, ref_date):
    """Return a month (1-12) weighted, within the 18-month window ending at ref_date."""
    months = list(weights.keys())
    w = [weights[m] for m in months]
    return rng.choices(months, weights=w, k=1)[0]


def order_datetime(rng, ref_date, months_back_max=18):
    """Generate an order datetime within the last `months_back_max` months, weighted by seasonality."""
    month = weighted_month(rng, MONTH_WEIGHTS, ref_date)
    # pick a year so that month is within the window
    year = ref_date.year
    if month > ref_date.month:
        year -= 1
    day = rng.randint(1, 28)
    hour = rng.randint(8, 21)
    minute = rng.randint(0, 59)
    dt = datetime(year, month, day, hour, minute, tzinfo=ref_date.tzinfo)
    if dt > ref_date:
        dt = ref_date - timedelta(days=rng.randint(1, 30))
    return dt
