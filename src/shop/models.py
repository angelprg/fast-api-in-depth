"""Imports the models of every module, so that `Base.metadata` knows all tables.

Migrations and tests import `Base` from here. The modules themselves import it from
`shop.database`.
"""

from shop.cart import models as cart_models
from shop.catalog import models as catalog_models
from shop.database import Base
from shop.inventory import models as inventory_models
from shop.media import models as media_models
from shop.notifications import models as notification_models
from shop.orders import models as order_models
from shop.users import models as user_models

__all__ = [
    "Base",
    "cart_models",
    "catalog_models",
    "inventory_models",
    "media_models",
    "notification_models",
    "order_models",
    "user_models",
]
