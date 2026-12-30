from fastapi import APIRouter, status

from shop.database import SessionDep
from shop.users import service
from shop.users.schemas import UserCreate, UserRead

router = APIRouter(prefix="/users", tags=["users"])


@router.post("", status_code=status.HTTP_201_CREATED)
async def register(data: UserCreate, session: SessionDep) -> UserRead:
    user = await service.register(session, data)
    await session.commit()
    return UserRead.model_validate(user)
