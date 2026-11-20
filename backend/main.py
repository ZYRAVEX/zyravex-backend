from fastapi import FastAPI

from backend.api.auth import router as auth_router
from backend.api.roles import router as roles_router
from backend.api.onboarding import router as onboarding_router




app = FastAPI(title="Zyravex API")
app.include_router(auth_router)
app.include_router(roles_router)
app.include_router(onboarding_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}

