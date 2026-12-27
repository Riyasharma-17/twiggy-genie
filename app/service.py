"""Commerce logic shared by REST now and by MCP next."""
import math, secrets, uuid
from datetime import datetime, timedelta, timezone
from psycopg.types.json import Jsonb
from app.db import connect
from app.rules import violations, cart_hash, needs_extra_confirmation

STAGES = [(10, "DELIVERED"), (5, "OUT_FOR_DELIVERY"), (2, "PREPARING"), (1, "ACCEPTED"), (0, "PLACED")]  # minutes, sped up


class ServiceError(Exception):
    def __init__(self, code, message):
        super().__init__(f"{code}: {message}")
        self.code, self.message = code, message


def eta(user, r, prep):
    """Prep time + straight-line distance at 4 minutes per km (our assumption)."""
    a, b, c, d = map(math.radians, (user["lat"], user["lng"], r["lat"], r["lng"]))
    h = math.sin((c - a) / 2) ** 2 + math.cos(a) * math.cos(c) * math.sin((d - b) / 2) ** 2
    return round(prep + 2 * 6371 * math.asin(math.sqrt(h)) * 4)


def _restaurant(db, rid):
    return db.execute("SELECT * FROM restaurants WHERE id=%s", [rid]).fetchone()


FILLER = {"food", "dish", "meal", "lunch", "dinner", "breakfast", "snack", "something", "spicy", "veg",
          "vegetarian", "jain", "light", "order"}
SWEETS = ("jamun", "rasmalai", "custard", "chikki", "kheer", "halwa", "ice cream", "brownie", "kulfi", "jalebi", "payasam", "cake", "rasgulla")


def matches(query, text):
    """Every meaningful word must appear; plurals and filler words are ignored."""
    words = [w.rstrip("s") for w in (query or "").lower().split() if w not in FILLER]
    text = text.lower()
    if "dessert" in words or "sweet" in words:
        words = [w for w in words if w not in ("dessert", "sweet")]
        if not any(x in text for x in SWEETS):
            return False
    return all(w in text for w in words)


def search(user, cuisine=None, query=None, veg=None, max_price=None, min_rating=None,
           max_eta=None, min_spice=None, limit=5):
    with connect() as db:
        restaurants = db.execute("SELECT * FROM restaurants WHERE city=%s AND is_open", [user["city"]]).fetchall()
        dishes = db.execute("SELECT d.* FROM dishes d JOIN restaurants r ON r.id=d.restaurant_id "
                            "WHERE r.city=%s ORDER BY d.rating DESC, d.price, d.id", [user["city"]]).fetchall()
    found = []
    for r in restaurants:
        if cuisine and cuisine.lower() != r["cuisine"].lower() or min_rating and r["rating"] < min_rating:
            continue
        hits = []
        for d in dishes:
            if d["restaurant_id"] != r["id"] or violations(d, r, user):
                continue
            minutes = eta(user, r, d["prep_minutes"])
            if ((veg and d["veg_type"] != "veg") or not matches(query, f"{r['name']} {r['cuisine']} {d['name']}")
                    or (max_price is not None and d["price"] > max_price)
                    or (max_eta is not None and minutes > max_eta)
                    or (min_spice is not None and d["spice_level"] < min_spice)):
                continue
            hits.append({"dish_id": d["id"], "name": d["name"], "price": d["price"],
                         "spice_level": d["spice_level"], "eta_minutes": minutes})
        if hits:  # description is deliberately never returned
            found.append({"restaurant_id": r["id"], "name": r["name"], "cuisine": r["cuisine"],
                          "rating": r["rating"], "dishes": hits[:3]})
    return sorted(found, key=lambda x: -x["rating"])[:limit]


def menu(user, restaurant_id):
    with connect() as db:
        r = _restaurant(db, restaurant_id)
        if not r or r["city"] != user["city"]:
            raise ServiceError("NOT_FOUND", "No such restaurant in your city")
        dishes = db.execute("SELECT * FROM dishes WHERE restaurant_id=%s ORDER BY id", [restaurant_id]).fetchall()
    return [{"dish_id": d["id"], "name": d["name"], "price": d["price"], "spice_level": d["spice_level"],
             "eta_minutes": eta(user, r, d["prep_minutes"]), "blocked": violations(d, r, user)} for d in dishes]


def _lock(db, user):  # one cart change or order at a time per user
    db.execute("SELECT 1 FROM users WHERE id=%s FOR UPDATE", [user["id"]])


def _cart(db, user):
    rows = db.execute("SELECT c.qty, d.* FROM cart_items c JOIN dishes d ON d.id=c.dish_id "
                      "WHERE c.user_id=%s ORDER BY d.id", [user["id"]]).fetchall()
    items = [{"dish_id": d["id"], "name": d["name"], "qty": d["qty"], "price": d["price"]} for d in rows]
    return rows, {"items": items, "total": sum(i["qty"] * i["price"] for i in items)}


def _check(db, user, dish):
    reasons = violations(dish, _restaurant(db, dish["restaurant_id"]), user)
    if reasons:
        raise ServiceError(reasons[0], f"{dish['name']} cannot be ordered: {', '.join(reasons)}")


def add_to_cart(user, dish_id, qty=1):
    """qty is added to what is there; a negative qty reduces or removes."""
    with connect() as db:
        _lock(db, user)
        rows, _ = _cart(db, user)
        dish = db.execute("SELECT * FROM dishes WHERE id=%s", [dish_id]).fetchone()
        if not dish:
            raise ServiceError("NOT_FOUND", "No such dish")
        new = qty + next((r["qty"] for r in rows if r["id"] == dish_id), 0)
        if new <= 0:
            db.execute("DELETE FROM cart_items WHERE user_id=%s AND dish_id=%s", [user["id"], dish_id])
        else:
            _check(db, user, dish)
            if new > 20:
                raise ServiceError("QUANTITY", "At most 20 of one dish")
            if any(r["restaurant_id"] != dish["restaurant_id"] for r in rows):
                raise ServiceError("ONE_RESTAURANT", "Remove the other restaurant's items first")
            db.execute("INSERT INTO cart_items VALUES (%s,%s,%s) ON CONFLICT (user_id,dish_id) "
                       "DO UPDATE SET qty=EXCLUDED.qty", [user["id"], dish_id, new])
        return _cart(db, user)[1]


def view_cart(user):
    with connect() as db:
        return _cart(db, user)[1]


def _validated(db, user):
    rows, cart = _cart(db, user)
    if not rows:
        raise ServiceError("EMPTY_CART", "The cart is empty")
    for dish in rows:
        _check(db, user, dish)
    digest = cart_hash(str(user["id"]), user["address"],
                       [(i["dish_id"], i["qty"], i["price"]) for i in cart["items"]])
    return cart, digest


def preview_order(user):
    with connect() as db:
        _lock(db, user)
        cart, digest = _validated(db, user)
        cid = secrets.token_urlsafe(16)
        db.execute("INSERT INTO confirmations (id,user_id,cart_hash,expires_at) VALUES (%s,%s,%s,%s)",
                   [cid, user["id"], digest, datetime.now(timezone.utc) + timedelta(minutes=5)])
    return {**cart, "confirmation_id": cid, "expires_in_seconds": 300,
            "over_budget": cart["total"] > user["budget"],
            "needs_extra_confirmation": needs_extra_confirmation(cart["total"])}


def place_order(user, confirmation_id, confirm_high_value=False):
    with connect() as db:
        _lock(db, user)
        c = db.execute("SELECT *, expires_at < now() AS expired FROM confirmations "
                       "WHERE id=%s AND user_id=%s", [confirmation_id, user["id"]]).fetchone()
        if not c or c["used_at"] or c["expired"]:
            raise ServiceError("BAD_CONFIRMATION", "Invalid, used or expired; preview again")
        cart, digest = _validated(db, user)
        if digest != c["cart_hash"]:
            raise ServiceError("CART_CHANGED", "Cart changed; preview again")
        if needs_extra_confirmation(cart["total"]) and not confirm_high_value:
            raise ServiceError("HIGH_VALUE", "Ask the user again, then pass confirm_high_value=true")
        order_id = uuid.uuid4()
        db.execute("INSERT INTO orders (id,user_id,confirmation_id,items,total) VALUES (%s,%s,%s,%s,%s)",
                   [order_id, user["id"], confirmation_id, Jsonb(cart["items"]), cart["total"]])
        db.execute("UPDATE confirmations SET used_at=now() WHERE id=%s", [confirmation_id])
        db.execute("DELETE FROM cart_items WHERE user_id=%s", [user["id"]])
    return {"order_id": str(order_id), "status": "PLACED", "total": cart["total"]}


def _order(db, user, order_id):
    try:
        uuid.UUID(order_id)
    except ValueError:
        raise ServiceError("NOT_FOUND", "No such order")
    o = db.execute("SELECT *, extract(epoch FROM now()-placed_at)/60 AS age FROM orders "
                   "WHERE id=%s AND user_id=%s", [order_id, user["id"]]).fetchone()
    if not o:
        raise ServiceError("NOT_FOUND", "No such order")
    status = "CANCELLED" if o["cancelled_at"] else next(s for m, s in STAGES if o["age"] >= m)
    return {"order_id": order_id, "status": status, "items": o["items"], "total": o["total"]}


def track_order(user, order_id):
    with connect() as db:
        return _order(db, user, order_id)


def cancel_order(user, order_id):
    with connect() as db:
        _lock(db, user)
        order = _order(db, user, order_id)
        if order["status"] not in ("PLACED", "ACCEPTED"):
            raise ServiceError("TOO_LATE", f"Cannot cancel: order is {order['status']}")
        db.execute("UPDATE orders SET cancelled_at=now() WHERE id=%s", [order_id])
    return {**order, "status": "CANCELLED"}
