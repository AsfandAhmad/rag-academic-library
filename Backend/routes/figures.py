from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from core.figures import figure_path
from core.inputs import RowId
from db.database import Figure, User, get_db
from routes.auth import get_current_user

router = APIRouter()


@router.get("/{figure_id}/image")
async def get_figure_image(
    figure_id:    RowId,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    figure = (await db.execute(
        select(Figure).where(Figure.id == figure_id, Figure.user_id == current_user.id)
    )).scalar_one_or_none()
    if not figure or not figure_path(figure).is_file():
        raise HTTPException(status_code=404, detail="Figure not found")

    return FileResponse(
        figure_path(figure),
        media_type="image/png",
        headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"},
    )
