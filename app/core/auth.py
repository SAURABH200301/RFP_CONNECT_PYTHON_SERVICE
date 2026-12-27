import secrets
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from app.core.config import settings

security = HTTPBearer()


def is_valid_service_token(token: str) -> bool:
    return secrets.compare_digest(token, settings.service_token)


def verify_service_token(
    credentials: HTTPAuthorizationCredentials = Depends(security),
) -> str:
    if not is_valid_service_token(credentials.credentials):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid service token",
        )
    return credentials.credentials