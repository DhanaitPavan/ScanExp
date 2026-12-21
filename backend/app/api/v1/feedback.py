from fastapi import APIRouter, Depends, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_user
from app.db.models.report import Feedback
from app.db.models.user import User
from app.db.session import get_db
from app.schemas.report import FeedbackRequest, FeedbackResponse

router = APIRouter(prefix="/feedback", tags=["feedback"])


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def send_feedback(
    body: FeedbackRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
) -> FeedbackResponse:
    item = Feedback(
        user_id=user.id,
        scan_id=body.scan_id,
        claim_id=body.claim_id,
        message=body.message.strip(),
    )
    db.add(item)
    await db.commit()
    await db.refresh(item)
    return FeedbackResponse(id=item.id)
