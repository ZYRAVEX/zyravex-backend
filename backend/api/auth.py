from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from backend.schemas.auth import LoginRequest, LoginResponse
from backend.services.auth import (
    SESSION_LIFETIME,
    get_session_user,
    login,
    revoke_session,
)

router = APIRouter(prefix="/auth", tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)
BearerCredentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


def require_token(credentials: BearerCredentials) -> str:
    if credentials is None:
        raise HTTPException(
            status_code=401,
            detail="Bearer token required.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials


Token = Annotated[str, Depends(require_token)]


def current_user(token: Token) -> dict:
    user = get_session_user(token)
    if user is None:
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired session.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return user


@router.post("/login", response_model=LoginResponse)
def login_route(body: LoginRequest, response: Response) -> LoginResponse:
    token = login(body.identifier, body.password.get_secret_value())
    if token is None:
        raise HTTPException(status_code=401, detail="Invalid credentials.")

    response.headers["Cache-Control"] = "no-store"
    return LoginResponse(access_token=token, expires_in=SESSION_LIFETIME)


@router.get("/me")
def me(
    response: Response,
    user: Annotated[dict, Depends(current_user)],
) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return user


@router.post("/logout", status_code=204)
def logout(token: Token) -> Response:
    revoke_session(token)
    return Response(status_code=204)