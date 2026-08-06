import hashlib
import os
import uuid
from pathlib import Path, PurePosixPath

from fastapi import HTTPException, UploadFile, status


def normalize_logical_path(path: str) -> str:
    candidate = PurePosixPath(path.strip().replace("\\", "/"))
    if not path.strip() or candidate.is_absolute() or ".." in candidate.parts:
        raise HTTPException(status_code=422, detail="logical_path must be a safe relative path")
    normalized = str(candidate)
    if normalized in {".", ""}:
        raise HTTPException(status_code=422, detail="logical_path must include a filename")
    return normalized


async def store_upload(
    upload: UploadFile, storage_root: Path, max_bytes: int
) -> tuple[str, int, str]:
    storage_root.mkdir(parents=True, exist_ok=True)
    storage_name = str(uuid.uuid4())
    temporary_path = storage_root / f".{storage_name}.upload"
    final_path = storage_root / storage_name
    checksum = hashlib.sha256()
    size = 0

    try:
        with temporary_path.open("xb") as destination:
            while chunk := await upload.read(1024 * 1024):
                size += len(chunk)
                if size > max_bytes:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds the {max_bytes}-byte upload limit",
                    )
                checksum.update(chunk)
                destination.write(chunk)
        os.replace(temporary_path, final_path)
    except Exception:
        temporary_path.unlink(missing_ok=True)
        final_path.unlink(missing_ok=True)
        raise
    finally:
        await upload.close()

    return storage_name, size, checksum.hexdigest()
