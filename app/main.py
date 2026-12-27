from fastapi import FastAPI
from app.core.config import settings
from app.api.routes import (
    health,
    eval as eval_routes,
    ops,
    webhooks,
    customer_chat,
)

app = FastAPI(
    title=settings.app_name,
    description="Multilingual NDR Rescue Agent for Delivery.",
    version="1.0.0",
    debug=settings.debug,
)

app.include_router(health.router)
app.include_router(eval_routes.router)
app.include_router(ops.router)
app.include_router(webhooks.router)
app.include_router(customer_chat.router)


@app.get("/")
def root():
    return {
        "message": "Welcome to the Delivery NDR Rescue API.",
        "application": settings.app_name,
        "environment": settings.app_env,
        "docs": "/docs",
    }
