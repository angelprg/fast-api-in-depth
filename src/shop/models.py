"""Imports the models of every module, so that `Base.metadata` knows all tables.

Migrations and tests import `Base` from here. The modules themselves import it from
`shop.database`.
"""

from shop.catalog import models as catalog_models
from shop.database import Base
from shop.inventory import models as inventory_models
from shop.users import models as user_models

__all__ = ["Base", "catalog_models", "inventory_models", "user_models"]
