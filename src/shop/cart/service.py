from uuid import UUID

from sqlalchemy import delete, select

# The general `sqlalchemy.insert` has no ON CONFLICT, because each database has its own.
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from shop.cart.errors import TooManyPiecesError, UnknownVariantError
from shop.cart.models import CartItem
from shop.cart.schemas import CartLine, CartRead
from shop.catalog.public import find_variants
from shop.database import constraint_errors
from shop.inventory.public import available_stock


async def put_in_cart(
    session: AsyncSession, user_id: UUID, variant_id: UUID, quantity: int, *, add: bool
) -> None:
    """Create the line, or change it if the variant is in the cart already.

    With `add`, the quantity is added to the present one. Otherwise it replaces it.
    """
    new_line = insert(CartItem).values(
        user_id=user_id, variant_id=variant_id, quantity=quantity
    )
    # `excluded` is the row that could not be inserted.
    wanted = new_line.excluded.quantity
    upsert = new_line.on_conflict_do_update(
        index_elements=[CartItem.user_id, CartItem.variant_id],
        set_={"quantity": CartItem.quantity + wanted if add else wanted},
    )
    errors = {
        "fk_cart_items_variant_id": UnknownVariantError(variant_id),
        "ck_cart_items_quantity": TooManyPiecesError(),
    }
    with constraint_errors(errors):
        await session.execute(upsert)


async def remove_from_cart(
    session: AsyncSession, user_id: UUID, variant_id: UUID
) -> None:
    await session.execute(
        delete(CartItem).where(
            CartItem.user_id == user_id, CartItem.variant_id == variant_id
        )
    )


async def read_cart(session: AsyncSession, user_id: UUID) -> CartRead:
    query = (
        select(CartItem.variant_id, CartItem.quantity)
        .where(CartItem.user_id == user_id)
        .order_by(CartItem.added_at, CartItem.variant_id)
    )
    quantities = {
        variant_id: quantity for variant_id, quantity in await session.execute(query)
    }
    variants = await find_variants(session, quantities)
    stock = await available_stock(session, quantities)
    lines = [
        CartLine(
            variant_id=variant_id,
            sku=variants[variant_id].sku,
            name=variants[variant_id].name,
            unit_price_minor=variants[variant_id].price_minor,
            quantity=quantity,
            total_minor=variants[variant_id].price_minor * quantity,
            available=stock[variant_id],
        )
        for variant_id, quantity in quantities.items()
        # Deleted from the catalog between the two queries. This is rare, but possible.
        if variant_id in variants
    ]
    return CartRead(lines=lines, total_minor=sum(line.total_minor for line in lines))
