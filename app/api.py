from fastapi import APIRouter, Depends, Header, HTTPException
from pydantic import BaseModel
from app import service


def current_user(authorization: str = Header("")):
    from app.main import user_for_token
    scheme, _, token = authorization.partition(" ")
    user = user_for_token(token) if scheme.lower() == "bearer" and token else None
    if not user:
        raise HTTPException(401, "Invalid token")
    return user


router = APIRouter(prefix="/api")
User = Depends(current_user)


class CartChange(BaseModel):
    dish_id: str
    qty: int = 1


class Place(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


@router.get("/restaurants")
def restaurants(cuisine: str | None = None, query: str | None = None, veg: bool | None = None,
                max_price: int | None = None, min_rating: float | None = None,
                max_eta: int | None = None, min_spice: int | None = None, user=User):
    return service.search(user, cuisine, query, veg, max_price, min_rating, max_eta, min_spice)


@router.get("/restaurants/{rid}/menu")
def menu(rid: str, user=User):
    return service.menu(user, rid)


@router.get("/cart")
def cart(user=User):
    return service.view_cart(user)


@router.post("/cart")
def change_cart(body: CartChange, user=User):
    return service.add_to_cart(user, body.dish_id, body.qty)


@router.post("/orders/preview")
def preview(user=User):
    return service.preview_order(user)


@router.post("/orders")
def place(body: Place, user=User):
    return service.place_order(user, body.confirmation_id, body.confirm_high_value)


@router.get("/orders/{order_id}")
def track(order_id: str, user=User):
    return service.track_order(user, order_id)


@router.post("/orders/{order_id}/cancel")
def cancel(order_id: str, user=User):
    return service.cancel_order(user, order_id)
