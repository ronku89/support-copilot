"""Synthetic US geography reference data for realistic seeding.

Populations are approximate (2020 census order-of-magnitude). State sales tax
rates are simplified state-level base rates for synthetic demo data.
"""

# state: population weight, sales tax %, timezone(s), cities, zip_prefix, area_codes
US_STATES = {
    "CA": {"pop": 39500000, "tax": 7.25, "tz": ["America/Los_Angeles"], "cities": ["Los Angeles", "San Diego", "San Jose"], "zip": "9", "area": ["213", "310", "415", "619", "714"]},
    "TX": {"pop": 29100000, "tax": 6.25, "tz": ["America/Chicago"], "cities": ["Houston", "Dallas", "Austin"], "zip": "7", "area": ["214", "512", "713", "817"]},
    "FL": {"pop": 21500000, "tax": 6.00, "tz": ["America/New_York"], "cities": ["Miami", "Tampa", "Orlando"], "zip": "3", "area": ["305", "407", "813"]},
    "NY": {"pop": 19500000, "tax": 4.00, "tz": ["America/New_York"], "cities": ["New York", "Buffalo", "Rochester"], "zip": "1", "area": ["212", "518", "716"]},
    "PA": {"pop": 12800000, "tax": 6.00, "tz": ["America/New_York"], "cities": ["Philadelphia", "Pittsburgh", "Allentown"], "zip": "1", "area": ["215", "412", "610"]},
    "IL": {"pop": 12500000, "tax": 6.25, "tz": ["America/Chicago"], "cities": ["Chicago", "Aurora", "Rockford"], "zip": "6", "area": ["312", "630", "815"]},
    "OH": {"pop": 11700000, "tax": 5.75, "tz": ["America/New_York"], "cities": ["Columbus", "Cleveland", "Cincinnati"], "zip": "4", "area": ["216", "513", "614"]},
    "GA": {"pop": 10700000, "tax": 4.00, "tz": ["America/New_York"], "cities": ["Atlanta", "Savannah", "Augusta"], "zip": "3", "area": ["404", "706", "912"]},
    "NC": {"pop": 10500000, "tax": 4.75, "tz": ["America/New_York"], "cities": ["Charlotte", "Raleigh", "Greensboro"], "zip": "2", "area": ["704", "919", "336"]},
    "MI": {"pop": 10000000, "tax": 6.00, "tz": ["America/Detroit"], "cities": ["Detroit", "Grand Rapids", "Ann Arbor"], "zip": "4", "area": ["313", "616", "734"]},
    "NJ": {"pop": 8900000, "tax": 6.625, "tz": ["America/New_York"], "cities": ["Newark", "Jersey City", "Trenton"], "zip": "0", "area": ["201", "609", "973"]},
    "VA": {"pop": 8600000, "tax": 5.30, "tz": ["America/New_York"], "cities": ["Virginia Beach", "Richmond", "Norfolk"], "zip": "2", "area": ["757", "804", "434"]},
    "WA": {"pop": 7600000, "tax": 6.50, "tz": ["America/Los_Angeles"], "cities": ["Seattle", "Spokane", "Tacoma"], "zip": "9", "area": ["206", "509", "253"]},
    "AZ": {"pop": 7100000, "tax": 5.60, "tz": ["America/Phoenix"], "cities": ["Phoenix", "Tucson", "Mesa"], "zip": "8", "area": ["602", "480", "520"]},
    "MA": {"pop": 7000000, "tax": 6.25, "tz": ["America/New_York"], "cities": ["Boston", "Worcester", "Springfield"], "zip": "0", "area": ["617", "508", "413"]},
    "TN": {"pop": 6900000, "tax": 7.00, "tz": ["America/Chicago"], "cities": ["Nashville", "Memphis", "Knoxville"], "zip": "3", "area": ["615", "901", "865"]},
    "IN": {"pop": 6800000, "tax": 7.00, "tz": ["America/Indiana/Indianapolis"], "cities": ["Indianapolis", "Fort Wayne", "Evansville"], "zip": "4", "area": ["317", "260", "812"]},
    "MO": {"pop": 6100000, "tax": 4.225, "tz": ["America/Chicago"], "cities": ["Kansas City", "St. Louis", "Springfield"], "zip": "6", "area": ["816", "314", "417"]},
    "MD": {"pop": 6100000, "tax": 6.00, "tz": ["America/New_York"], "cities": ["Baltimore", "Annapolis", "Frederick"], "zip": "2", "area": ["410", "301", "240"]},
    "WI": {"pop": 5900000, "tax": 5.00, "tz": ["America/Chicago"], "cities": ["Milwaukee", "Madison", "Green Bay"], "zip": "5", "area": ["414", "608", "920"]},
    "CO": {"pop": 5800000, "tax": 2.90, "tz": ["America/Denver"], "cities": ["Denver", "Colorado Springs", "Aurora"], "zip": "8", "area": ["303", "719", "720"]},
    "MN": {"pop": 5700000, "tax": 6.875, "tz": ["America/Chicago"], "cities": ["Minneapolis", "St. Paul", "Duluth"], "zip": "5", "area": ["612", "651", "218"]},
    "SC": {"pop": 5100000, "tax": 6.00, "tz": ["America/New_York"], "cities": ["Columbia", "Charleston", "Greenville"], "zip": "2", "area": ["803", "843", "864"]},
    "AL": {"pop": 5000000, "tax": 4.00, "tz": ["America/Chicago"], "cities": ["Birmingham", "Montgomery", "Mobile"], "zip": "3", "area": ["205", "334", "251"]},
    "LA": {"pop": 4700000, "tax": 4.45, "tz": ["America/Chicago"], "cities": ["New Orleans", "Baton Rouge", "Shreveport"], "zip": "7", "area": ["504", "225", "318"]},
    "KY": {"pop": 4500000, "tax": 6.00, "tz": ["America/New_York"], "cities": ["Louisville", "Lexington", "Bowling Green"], "zip": "4", "area": ["502", "859", "270"]},
    "OR": {"pop": 4200000, "tax": 0.00, "tz": ["America/Los_Angeles"], "cities": ["Portland", "Salem", "Eugene"], "zip": "9", "area": ["503", "541", "971"]},
    "OK": {"pop": 4000000, "tax": 4.50, "tz": ["America/Chicago"], "cities": ["Oklahoma City", "Tulsa", "Norman"], "zip": "7", "area": ["405", "918", "580"]},
    "CT": {"pop": 3600000, "tax": 6.35, "tz": ["America/New_York"], "cities": ["Hartford", "New Haven", "Stamford"], "zip": "0", "area": ["860", "203", "475"]},
    "UT": {"pop": 3300000, "tax": 6.10, "tz": ["America/Denver"], "cities": ["Salt Lake City", "Provo", "Ogden"], "zip": "8", "area": ["801", "385", "435"]},
    "IA": {"pop": 3200000, "tax": 6.00, "tz": ["America/Chicago"], "cities": ["Des Moines", "Cedar Rapids", "Davenport"], "zip": "5", "area": ["515", "319", "563"]},
    "NV": {"pop": 3100000, "tax": 6.85, "tz": ["America/Los_Angeles"], "cities": ["Las Vegas", "Reno", "Henderson"], "zip": "8", "area": ["702", "775"]},
    "AR": {"pop": 3000000, "tax": 6.50, "tz": ["America/Chicago"], "cities": ["Little Rock", "Fort Smith", "Fayetteville"], "zip": "7", "area": ["501", "479", "870"]},
    "MS": {"pop": 3000000, "tax": 7.00, "tz": ["America/Chicago"], "cities": ["Jackson", "Gulfport", "Hattiesburg"], "zip": "3", "area": ["601", "228", "662"]},
    "KS": {"pop": 2900000, "tax": 6.50, "tz": ["America/Chicago"], "cities": ["Wichita", "Overland Park", "Kansas City"], "zip": "6", "area": ["316", "913", "785"]},
    "NM": {"pop": 2100000, "tax": 4.875, "tz": ["America/Denver"], "cities": ["Albuquerque", "Santa Fe", "Las Cruces"], "zip": "8", "area": ["505", "575"]},
    "NE": {"pop": 1900000, "tax": 5.50, "tz": ["America/Chicago"], "cities": ["Omaha", "Lincoln", "Bellevue"], "zip": "6", "area": ["402", "531"]},
    "ID": {"pop": 1900000, "tax": 6.00, "tz": ["America/Boise"], "cities": ["Boise", "Meridian", "Nampa"], "zip": "8", "area": ["208"]},
    "WV": {"pop": 1800000, "tax": 6.00, "tz": ["America/New_York"], "cities": ["Charleston", "Huntington", "Morgantown"], "zip": "2", "area": ["304"]},
    "HI": {"pop": 1400000, "tax": 4.00, "tz": ["Pacific/Honolulu"], "cities": ["Honolulu", "Hilo", "Kailua"], "zip": "9", "area": ["808"]},
    "NH": {"pop": 1400000, "tax": 0.00, "tz": ["America/New_York"], "cities": ["Manchester", "Nashua", "Concord"], "zip": "0", "area": ["603"]},
    "ME": {"pop": 1400000, "tax": 5.50, "tz": ["America/New_York"], "cities": ["Portland", "Lewiston", "Bangor"], "zip": "0", "area": ["207"]},
    "MT": {"pop": 1100000, "tax": 0.00, "tz": ["America/Denver"], "cities": ["Billings", "Missoula", "Bozeman"], "zip": "5", "area": ["406"]},
    "RI": {"pop": 1100000, "tax": 7.00, "tz": ["America/New_York"], "cities": ["Providence", "Warwick", "Cranston"], "zip": "0", "area": ["401"]},
    "DE": {"pop": 1000000, "tax": 0.00, "tz": ["America/New_York"], "cities": ["Wilmington", "Dover", "Newark"], "zip": "1", "area": ["302"]},
    "SD": {"pop": 900000, "tax": 4.20, "tz": ["America/Chicago"], "cities": ["Sioux Falls", "Rapid City", "Aberdeen"], "zip": "5", "area": ["605"]},
    "ND": {"pop": 780000, "tax": 5.00, "tz": ["America/Chicago"], "cities": ["Fargo", "Bismarck", "Grand Forks"], "zip": "5", "area": ["701"]},
    "AK": {"pop": 730000, "tax": 0.00, "tz": ["America/Anchorage"], "cities": ["Anchorage", "Fairbanks", "Juneau"], "zip": "9", "area": ["907"]},
    "VT": {"pop": 640000, "tax": 6.00, "tz": ["America/New_York"], "cities": ["Burlington", "Montpelier", "Rutland"], "zip": "0", "area": ["802"]},
    "WY": {"pop": 580000, "tax": 4.00, "tz": ["America/Denver"], "cities": ["Cheyenne", "Casper", "Laramie"], "zip": "8", "area": ["307"]},
}

# Warehouse regions -- one warehouse per region
WAREHOUSE_REGIONS = [
    ("Northeast", "NJ", "Newark"),
    ("Southeast", "GA", "Atlanta"),
    ("Midwest", "IL", "Chicago"),
    ("Southwest", "TX", "Dallas"),
    ("Mountain", "CO", "Denver"),
    ("West", "CA", "Los Angeles"),
]

CARRIERS = ["UPS", "FedEx", "USPS"]

NON_RETURNABLE_CATEGORIES = {"grocery", "beauty"}
