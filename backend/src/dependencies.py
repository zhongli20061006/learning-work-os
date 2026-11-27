from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy.ext.asyncio import AsyncSession


async def get_session(request: Request):
    async with request.app.state.db.session() as session:
        session.info["data_dir"] = request.app.state.settings.data_dir
        yield session


SessionDep = Annotated[AsyncSession, Depends(get_session)]
