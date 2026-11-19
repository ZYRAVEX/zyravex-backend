from pydantic import BaseModel, Field, SecretStr


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=1, max_length=254)
    password: SecretStr


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int | None