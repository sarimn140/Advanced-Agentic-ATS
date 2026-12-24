from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.app.database.database import get_db
from backend.app.services.evaluation_suite import SeedMissing, run_ablation, run_safety
from backend.app.security import get_current_user

router = APIRouter(prefix="/api/v1/evaluation", tags=["Evaluation"])


@router.post("/run")
def evaluate(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """Four ablations (BM25, dense, hybrid, rerank) with confidence intervals,
    a paired significance test, latency, cost and failure analysis."""
    try:
        return run_ablation(db)
    except SeedMissing as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post("/safety")
def safety(db: Session = Depends(get_db), _user=Depends(get_current_user)):
    """Name-swap, protected-attribute, slice, prompt-injection and erasure tests."""
    try:
        return run_safety(db)
    except SeedMissing as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
