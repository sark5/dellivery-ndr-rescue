from fastapi import APIRouter
from fastapi import Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import get_db
router=APIRouter(
    prefix="/api",
    tags=["System"]
)
@router.get("/health")
def health_check():
    return {
        "status":"healthy",
        "service":"Delivery NDR Rescue",
        "message":"Backend is running successfully."
    }
@router.get("/health/database")
def database_health(db: Session = Depends(get_db)):

    db.execute(text("SELECT 1"))

    return {
        "status": "healthy",
        "database": "connected"
    }