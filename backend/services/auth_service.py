import os
from pathlib import Path
from typing import Dict, Any, Optional

import firebase_admin
from firebase_admin import auth as firebase_auth, credentials
from fastapi import HTTPException, Request, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from dotenv import load_dotenv

security = HTTPBearer(auto_error=False)

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

_firebase_initialized = False
_init_error: Optional[str] = None


def _init_firebase_admin() -> None:
    """Initialize Firebase Admin SDK once using service account or project ID."""
    global _firebase_initialized, _init_error

    if _firebase_initialized:
        return

    if firebase_admin._apps:
        _firebase_initialized = True
        return

    sa_path_env = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH") or os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
    default_sa_path = PROJECT_ROOT / "backend" / "firebase-service-account.json"
    project_id = os.getenv("FIREBASE_PROJECT_ID")

    try:
        if sa_path_env and Path(sa_path_env).exists():
            cred = credentials.Certificate(sa_path_env)
            firebase_admin.initialize_app(cred)
            _firebase_initialized = True
        elif default_sa_path.exists():
            cred = credentials.Certificate(str(default_sa_path))
            firebase_admin.initialize_app(cred)
            _firebase_initialized = True
        elif project_id:
            firebase_admin.initialize_app(options={"projectId": project_id})
            _firebase_initialized = True
        else:
            _init_error = (
                "Firebase Admin SDK is not configured. Provide backend/firebase-service-account.json "
                "or set FIREBASE_SERVICE_ACCOUNT_PATH / FIREBASE_PROJECT_ID in .env."
            )
            print(f"[Auth Warning] {_init_error}")
    except Exception as exc:
        _init_error = f"Failed to initialize Firebase Admin SDK: {exc}"
        print(f"[Auth Error] {_init_error}")


_init_firebase_admin()


def extract_bearer_token(request: Request) -> Optional[str]:
    """Extract Firebase ID token from Authorization header or query param (for media tags)."""
    auth_header = request.headers.get("Authorization", "")
    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token

    # Fallback for <video> and <img> streaming tags that cannot send custom headers
    query_token = request.query_params.get("token")
    if query_token and query_token.strip():
        return query_token.strip()

    return None


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Dict[str, Any]:
    """
    FastAPI dependency that verifies the Firebase ID token and returns
    the authenticated user's verified identity (uid, email, name).
    """
    _init_firebase_admin()

    if not _firebase_initialized:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=_init_error or "Authentication service is not configured.",
        )

    token = credentials.credentials if credentials else extract_bearer_token(request)
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Missing Bearer token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    try:
        decoded = firebase_auth.verify_id_token(token)
        uid = decoded.get("uid")
        if not uid:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication token: missing UID.",
            )
        return {
            "uid": uid,
            "email": decoded.get("email", ""),
            "name": decoded.get("name", ""),
        }
    except HTTPException:
        raise
    except firebase_auth.ExpiredIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session expired. Please sign in again.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except firebase_auth.InvalidIdTokenError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication token.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Token verification failed: {exc}",
            headers={"WWW-Authenticate": "Bearer"},
        )
