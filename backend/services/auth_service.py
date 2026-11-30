
import os
import json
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
    global _firebase_initialized, _init_error

    if _firebase_initialized:
        return

    if firebase_admin._apps:
        _firebase_initialized = True
        return

    try:
        # 1. Render: service account JSON stored directly in environment variable
        firebase_json = os.getenv("FIREBASE_SERVICE_ACCOUNT_JSON")

        if firebase_json:
            service_account_info = json.loads(firebase_json)
            cred = credentials.Certificate(service_account_info)
            firebase_admin.initialize_app(cred)
            _firebase_initialized = True
            print("[Firebase] Initialized using environment JSON.")

        # 2. Local development: service account file
        elif os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH"):
            sa_path = os.getenv("FIREBASE_SERVICE_ACCOUNT_PATH")

            if Path(sa_path).exists():
                cred = credentials.Certificate(sa_path)
                firebase_admin.initialize_app(cred)
                _firebase_initialized = True

        # 3. Fallback: local default file
        else:
            default_sa_path = PROJECT_ROOT / "backend" / "firebase-service-account.json"

            if default_sa_path.exists():
                cred = credentials.Certificate(str(default_sa_path))
                firebase_admin.initialize_app(cred)
                _firebase_initialized = True

        if not _firebase_initialized:
            _init_error = "Firebase Admin SDK credentials are not configured."
            print(f"[Auth Warning] {_init_error}")

    except Exception as exc:
        _init_error = f"Failed to initialize Firebase Admin SDK: {exc}"
        print(f"[Auth Error] {_init_error}")


_init_firebase_admin()


def extract_bearer_token(request: Request) -> Optional[str]:
    auth_header = request.headers.get("Authorization", "")

    if auth_header.startswith("Bearer "):
        token = auth_header[7:].strip()
        if token:
            return token

    query_token = request.query_params.get("token")

    if query_token and query_token.strip():
        return query_token.strip()

    return None


async def get_current_user(
    request: Request,
    credentials: Optional[HTTPAuthorizationCredentials] = Depends(security)
) -> Dict[str, Any]:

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
