from typing import Annotated

from fastapi import Depends

from shop.database import SessionDep
from shop.orders.unit_of_work import UnitOfWork


def get_unit_of_work(session: SessionDep) -> UnitOfWork:
    return UnitOfWork(session)


UnitOfWorkDep = Annotated[UnitOfWork, Depends(get_unit_of_work)]
