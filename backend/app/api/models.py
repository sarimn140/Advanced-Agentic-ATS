import json

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.app.database.database import get_db
from backend.app.database.models import ModelRegistry
from backend.app.schemas.registry import ModelRegistration, ModelResponse
from backend.app.security import get_current_user
from backend.app.services.model_registry import model_card, registry_entries


router = APIRouter(prefix="/api/v1/models", tags=["Models"])


def serialize_model(model: ModelRegistry) -> dict:
    metadata = json.loads(model.metadata_json)
    return {
        "id": model.id,
        "name": model.name,
        "version": model.version,
        "task": model.task,
        "provider": model.provider,
        "status": model.status,
        "metadata": metadata,
        "created_at": model.created_at,
    }


@router.get("/registry")
def model_registry(_user=Depends(get_current_user)):
    """Brief section 5 contract: every model that can touch a run, with version,
    task, cost and p95 latency (measured once it has run in this process)."""
    return {"models": registry_entries()}


@router.get("/registry/{model_id:path}/card")
def get_model_card(model_id: str, _user=Depends(get_current_user)):
    card = model_card(model_id)
    if card is None:
        raise HTTPException(status_code=404, detail="Unknown model id.")
    return card


@router.get("", response_model=list[ModelResponse])
def list_models(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    models = db.scalars(
        select(ModelRegistry).order_by(ModelRegistry.name, ModelRegistry.version)
    ).all()
    return [serialize_model(model) for model in models]


@router.post("", response_model=ModelResponse, status_code=status.HTTP_201_CREATED)
def register_model(
    payload: ModelRegistration,
    db: Session = Depends(get_db),
    _user=Depends(get_current_user),
):
    model = ModelRegistry(
        name=payload.name,
        version=payload.version,
        task=payload.task,
        provider=payload.provider,
        status=payload.status,
        metadata_json=json.dumps(payload.metadata),
    )
    db.add(model)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This model name and version are already registered.",
        ) from exc
    db.refresh(model)
    return serialize_model(model)
