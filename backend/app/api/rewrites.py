from __future__ import annotations

import logging

from fastapi import APIRouter, Depends, HTTPException

from app.schemas.rewrites import RewriteGenerateRequest
from app.services.auth_service import CurrentUser, get_current_user
from app.services.rewrite_service import RewriteError, generate_rewrite_pack

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/rewrites", tags=["rewrites"])


@router.post("/generate")
def generate_rewrite(payload: RewriteGenerateRequest, current_user: CurrentUser = Depends(get_current_user)):
    try:
        return generate_rewrite_pack(current_user.user_id, payload)
    except RewriteError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:
        logger.exception("Could not generate rewrite pack")
        raise HTTPException(status_code=500, detail="Could not generate rewrite pack.") from exc
