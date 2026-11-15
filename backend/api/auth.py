from fastapi import APIRouter, HTTPException, Response

from backend.schemas.auth import LoginRequest, LoginResponse
from backend.services.auth import SESSION_LIFETIME, login

router = APIRouter(prefix="/auth", tags=["Authentication"])


@router.post("/login", response_model=LoginResponse)
def login_route(body: LoginRequest, response: Response) -> LoginResponse:
    token = login(body.identifier, body.password.get_secret_value())

    if token is None:
        raise HTTPException(status_code=401, detail="Invalid credentials.")

    response.headers["Cache-Control"] = "no-store"
    return LoginResponse(access_token=token, expires_in=SESSION_LIFETIME)