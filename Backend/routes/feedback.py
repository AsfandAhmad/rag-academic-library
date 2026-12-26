from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from pydantic import AfterValidator, BaseModel, Field
from typing import Annotated, Optional

from core.inputs import check_text
from db.database import get_db, Feedback, QueryLog
from routes.auth import get_current_user, require_role, User, UserRole

router = APIRouter()

MAX_COMMENT_LENGTH = 1000

class FeedbackRequest(BaseModel):
    query_id: int = Field(ge=1, le=2**63 - 1)
    rating:   int             # 1 = thumbs up, 0 = thumbs down
    comment:  Optional[Annotated[str, Field(max_length=MAX_COMMENT_LENGTH), AfterValidator(check_text)]] = None

class FeedbackResponse(BaseModel):
    id:      int
    message: str


@router.post("/", response_model=FeedbackResponse)
async def submit_feedback(
    data:         FeedbackRequest,
    current_user: User = Depends(get_current_user),
    db:           AsyncSession = Depends(get_db)
):
    """Submit thumbs up/down feedback for a query result."""
    if data.rating not in (0, 1):
        raise HTTPException(status_code=400, detail="Rating must be 0 (down) or 1 (up)")

    # Verify query exists and belongs to user
    result = await db.execute(
        select(QueryLog).where(
            QueryLog.id == data.query_id,
            QueryLog.user_id == current_user.id
        )
    )
    if not result.scalar_one_or_none():
        raise HTTPException(status_code=404, detail="Query not found")

    # One vote per answer: voting again changes the earlier vote
    result = await db.execute(
        select(Feedback)
        .where(Feedback.user_id == current_user.id, Feedback.query_id == data.query_id)
        .order_by(Feedback.id.desc())
        .limit(1)
    )
    feedback = result.scalar_one_or_none()
    if feedback is None:
        feedback = Feedback(user_id=current_user.id, query_id=data.query_id)
        db.add(feedback)
    feedback.rating = data.rating
    feedback.comment = (data.comment or "").strip() or None
    await db.commit()
    await db.refresh(feedback)

    return FeedbackResponse(
        id=feedback.id,
        message="Feedback submitted. Thank you!"
    )


@router.get("/stats")
async def get_feedback_stats(
    # Only admin/faculty can see stats (RBAC)
    current_user: User = Depends(require_role(UserRole.admin, UserRole.faculty)),
    db:           AsyncSession = Depends(get_db)
):
    """
    Get overall feedback stats.
    RBAC: admin and faculty only.
    """
    total = await db.execute(select(func.count(Feedback.id)))
    thumbs_up = await db.execute(
        select(func.count(Feedback.id)).where(Feedback.rating == 1)
    )
    thumbs_down = await db.execute(
        select(func.count(Feedback.id)).where(Feedback.rating == 0)
    )

    total_count = total.scalar()
    up_count    = thumbs_up.scalar()
    down_count  = thumbs_down.scalar()

    return {
        "total_feedback":   total_count,
        "thumbs_up":        up_count,
        "thumbs_down":      down_count,
        "satisfaction_rate": f"{round((up_count / total_count * 100) if total_count else 0, 1)}%"
    }
