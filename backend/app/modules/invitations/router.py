from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.deps import require_csrf
from app.modules.auth.schemas import UserPublic
from app.modules.organizations.schemas import InvitationAccept
from app.modules.organizations.service import accept_invitation

router = APIRouter(prefix="/invitations", tags=["invitations"])


@router.post("/accept", response_model=UserPublic, dependencies=[Depends(require_csrf)])
def accept(payload: InvitationAccept, db: Session = Depends(get_db)) -> UserPublic:
    user = accept_invitation(db, token=payload.token, full_name=payload.full_name, password=payload.password)
    return UserPublic.model_validate(user)
