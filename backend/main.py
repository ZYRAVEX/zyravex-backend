from fastapi import FastAPI

from backend.api.auth import router as auth_router

app = FastAPI(title="Zyravex API")
app.include_router(auth_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}

