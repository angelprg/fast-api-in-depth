from uuid import UUID

from fastapi import APIRouter

from shop.cart import service
from shop.cart.schemas import CartItemAdd, CartItemUpdate, CartRead
from shop.database import SessionDep
from shop.users.dependencies import CurrentUser

# No path contains the id of a cart or a customer. The token says whose cart it is, so
# nobody can ask for the cart of somebody else.
router = APIRouter(prefix="/cart", tags=["cart"])


@router.get("")
async def read_cart(user: CurrentUser, session: SessionDep) -> CartRead:
    return await service.read_cart(session, user.id)


@router.post("/items")
async def add_item(
    data: CartItemAdd, user: CurrentUser, session: SessionDep
) -> CartRead:
    await service.put_in_cart(
        session, user.id, data.variant_id, data.quantity, add=True
    )
    await session.commit()
    return await service.read_cart(session, user.id)


@router.put("/items/{variant_id}")
async def set_quantity(
    variant_id: UUID, data: CartItemUpdate, user: CurrentUser, session: SessionDep
) -> CartRead:
    await service.put_in_cart(session, user.id, variant_id, data.quantity, add=False)
    await session.commit()
    return await service.read_cart(session, user.id)


@router.delete("/items/{variant_id}")
async def remove_item(
    variant_id: UUID, user: CurrentUser, session: SessionDep
) -> CartRead:
    await service.remove_from_cart(session, user.id, variant_id)
    await session.commit()
    return await service.read_cart(session, user.id)
