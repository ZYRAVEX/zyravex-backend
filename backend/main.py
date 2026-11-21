from contextlib import asynccontextmanager

from fastapi import FastAPI

from backend.api.auth import router as auth_router
from backend.api.onboarding import router as onboarding_router
from backend.api.password_reset import router as password_reset_router
from backend.api.roles import router as roles_router
from backend.api.support import router as support_router
from backend.api_inventory import update_api_inventory


@asynccontextmanager
async def lifespan(app: FastAPI):
    update_api_inventory(app)
    yield


app = FastAPI(title="Zyravex API", lifespan=lifespan)

app.include_router(auth_router)
app.include_router(roles_router)
app.include_router(onboarding_router)
app.include_router(password_reset_router)
app.include_router(support_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}