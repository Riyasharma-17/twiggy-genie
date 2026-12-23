"""Create tables and load the dataset. Safe to run again. Usage: python -m app.seed"""
import json
from pathlib import Path
from app.db import connect

ROOT = Path(__file__).resolve().parent.parent
COLUMNS = {
    "restaurants": "id name city cuisine description lat lng rating open_hours is_open price_band",
    "dishes": "id restaurant_id name veg_type jain_friendly spice_level allergens price prep_minutes rating",
}


def seed():
    with connect() as db, db.cursor() as cur:
        cur.execute((ROOT / "app/schema.sql").read_text())
        for table, names in COLUMNS.items():  # restaurants first: dishes refer to them
            cols = names.split()
            rows = json.loads((ROOT / f"data/{table}.json").read_text())
            cur.executemany(
                f"INSERT INTO {table} ({','.join(cols)}) VALUES ({','.join(['%s'] * len(cols))}) "
                "ON CONFLICT (id) DO NOTHING",
                [[row[c] for c in cols] for row in rows])
            print(table, len(rows))


if __name__ == "__main__":
    seed()
