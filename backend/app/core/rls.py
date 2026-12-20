from sqlalchemy import text
from sqlalchemy.orm import Session


def set_rls_bypass(db: Session, enabled: bool = True) -> None:
    db.execute(text("SELECT set_config('app.bypass_rls', :value, true)"), {"value": "on" if enabled else "off"})


def set_rls_user(db: Session, user_id: str | None, is_platform: bool = False) -> None:
    db.execute(text("SELECT set_config('app.user_id', :value, true)"), {"value": user_id or ""})
    db.execute(text("SELECT set_config('app.is_platform', :value, true)"), {"value": "on" if is_platform else "off"})
    set_rls_bypass(db, False)
