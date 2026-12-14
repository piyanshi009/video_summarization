import os
from pathlib import Path
from typing import Optional
from urllib.parse import quote

import firebase_admin
import requests
from dotenv import load_dotenv
from firebase_admin import storage as fb_storage

from .auth_service import _init_firebase_admin

PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / ".env")

# =========================================================
# SHARED CLOUD OBJECT STORAGE (SUPABASE / FIREBASE STORAGE)
# =========================================================


def get_storage_provider() -> str:
    """
    Determine active cloud object storage provider from environment variables:
    - 'supabase' when SUPABASE_URL & SUPABASE_SERVICE_ROLE_KEY are set
    - 'firebase' when FIREBASE_STORAGE_BUCKET is set and Firebase Admin is initialized
    - 'local' fallback when no cloud object store is configured
    """
    supabase_url = (os.getenv("SUPABASE_URL") or "").strip()
    supabase_key = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    if supabase_url and supabase_key:
        return "supabase"

    fb_bucket = (os.getenv("FIREBASE_STORAGE_BUCKET") or "").strip()
    if fb_bucket:
        _init_firebase_admin()
        if firebase_admin._apps:
            return "firebase"

    return "local"


def _supabase_config():
    url = (os.getenv("SUPABASE_URL") or "").strip().rstrip("/")
    key = (os.getenv("SUPABASE_SERVICE_ROLE_KEY") or "").strip()
    bucket = (os.getenv("SUPABASE_STORAGE_BUCKET") or "lumio-media").strip()
    return url, key, bucket


def _supabase_headers(key: str, content_type: Optional[str] = None) -> dict:
    headers = {
        "Authorization": f"Bearer {key}",
        "apikey": key,
    }
    if content_type:
        headers["Content-Type"] = content_type
    return headers


def upload_file_to_cloud(
    local_path: Path,
    object_key: str,
    content_type: str = "application/octet-stream",
) -> Optional[str]:
    """
    Upload a local file to the configured cloud object storage bucket.
    Returns object_key on success, or None if running in local-only mode or upload fails.
    """
    if not local_path.exists() or not local_path.is_file():
        return None

    provider = get_storage_provider()
    clean_key = object_key.lstrip("/")

    if provider == "supabase":
        base_url, key, bucket = _supabase_config()
        encoded_key = quote(clean_key, safe="/")
        endpoint = f"{base_url}/storage/v1/object/{bucket}/{encoded_key}"
        try:
            headers = _supabase_headers(key, content_type=content_type)
            headers["x-upsert"] = "true"
            with open(local_path, "rb") as f:
                resp = requests.post(endpoint, headers=headers, data=f, timeout=180)
            if resp.status_code in (200, 201):
                return clean_key
            print(f"[Storage Warning] Supabase upload failed ({resp.status_code}): {resp.text[:250]}")
            return None
        except Exception as exc:
            print(f"[Storage Warning] Supabase upload error for {clean_key}: {exc}")
            return None

    if provider == "firebase":
        bucket_name = (os.getenv("FIREBASE_STORAGE_BUCKET") or "").strip()
        try:
            bucket = fb_storage.bucket(bucket_name)
            blob = bucket.blob(clean_key)
            blob.upload_from_filename(str(local_path), content_type=content_type)
            return clean_key
        except Exception as exc:
            print(f"[Storage Warning] Firebase Storage upload error for {clean_key}: {exc}")
            return None

    return None


def download_file_from_cloud(object_key: str, local_path: Path) -> bool:
    """
    Download an object from cloud storage to local_path (atomic via .tmp).
    Returns True if downloaded successfully, False otherwise.
    """
    provider = get_storage_provider()
    if provider == "local":
        return False

    clean_key = object_key.lstrip("/")
    local_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = local_path.with_suffix(local_path.suffix + ".tmp")

    if provider == "supabase":
        base_url, key, bucket = _supabase_config()
        encoded_key = quote(clean_key, safe="/")
        endpoint = f"{base_url}/storage/v1/object/authenticated/{bucket}/{encoded_key}"
        try:
            with requests.get(
                endpoint,
                headers=_supabase_headers(key),
                stream=True,
                timeout=180,
            ) as resp:
                if resp.status_code != 200:
                    return False
                with open(tmp_path, "wb") as f:
                    for chunk in resp.iter_content(chunk_size=1024 * 1024):
                        if chunk:
                            f.write(chunk)
            tmp_path.replace(local_path)
            return True
        except Exception as exc:
            print(f"[Storage Warning] Supabase download error for {clean_key}: {exc}")
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            return False

    if provider == "firebase":
        bucket_name = (os.getenv("FIREBASE_STORAGE_BUCKET") or "").strip()
        try:
            bucket = fb_storage.bucket(bucket_name)
            blob = bucket.blob(clean_key)
            if not blob.exists():
                return False
            blob.download_to_filename(str(tmp_path))
            tmp_path.replace(local_path)
            return True
        except Exception as exc:
            print(f"[Storage Warning] Firebase Storage download error for {clean_key}: {exc}")
            if tmp_path.exists():
                tmp_path.unlink(missing_ok=True)
            return False

    return False


def delete_prefix_from_cloud(prefix: str) -> None:
    """Delete all cloud objects under the given folder prefix (e.g. users/{uid}/videos/{vid}/)."""
    provider = get_storage_provider()
    if provider == "local":
        return

    clean_prefix = prefix.lstrip("/")

    if provider == "supabase":
        base_url, key, bucket = _supabase_config()
        headers = _supabase_headers(key, content_type="application/json")
        try:
            # List nested paths recursively (root, highlights, frames)
            to_delete = []
            for sub in ("", "highlights", "frames"):
                sub_prefix = f"{clean_prefix.rstrip('/')}/{sub}".strip("/")
                list_url = f"{base_url}/storage/v1/object/list/{bucket}"
                resp = requests.post(
                    list_url,
                    headers=headers,
                    json={"prefix": sub_prefix, "limit": 1000, "offset": 0},
                    timeout=30,
                )
                if resp.status_code == 200 and isinstance(resp.json(), list):
                    for item in resp.json():
                        name = item.get("name")
                        # Skip virtual folders (id is None)
                        if name and item.get("id") is not None:
                            to_delete.append(f"{sub_prefix}/{name}")

            if to_delete:
                del_url = f"{base_url}/storage/v1/object/{bucket}"
                requests.delete(del_url, headers=headers, json={"prefixes": to_delete}, timeout=30)
        except Exception as exc:
            print(f"[Storage Warning] Supabase delete error for prefix {clean_prefix}: {exc}")

    elif provider == "firebase":
        bucket_name = (os.getenv("FIREBASE_STORAGE_BUCKET") or "").strip()
        try:
            bucket = fb_storage.bucket(bucket_name)
            for blob in bucket.list_blobs(prefix=clean_prefix):
                blob.delete()
        except Exception as exc:
            print(f"[Storage Warning] Firebase Storage delete error for prefix {clean_prefix}: {exc}")
