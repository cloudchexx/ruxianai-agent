from __future__ import annotations

import logging
import os
from contextlib import asynccontextmanager
from typing import AsyncIterator, Dict, List

import aioboto3

from backend.core.config import settings

logger = logging.getLogger(__name__)


class StorageBackend:
    """Async MinIO / S3-compatible object storage for DICOM images and previews.

    Falls back to local filesystem storage when MinIO is unavailable
    (dev mode).  A module-level singleton is provided via the ``storage``
    variable – import that rather than instantiating the class directly.
    """

    def __init__(self) -> None:
        self._session = aioboto3.Session(
            aws_access_key_id=settings.MINIO_ACCESS_KEY,
            aws_secret_access_key=settings.MINIO_SECRET_KEY,
        )
        self._endpoint = (
            f"http{'s' if settings.MINIO_SECURE else ''}"
            f"://{settings.MINIO_ENDPOINT}"
        )
        self._bucket = settings.MINIO_BUCKET
        self._use_local = False
        self._local_root = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "local_storage",
        )

    # ── low-level client helper ──────────────────────────────────────

    @asynccontextmanager
    async def client(self) -> AsyncIterator:
        """Yield an async ``s3`` client instance, or raise if using local storage."""
        if self._use_local:
            raise RuntimeError("Using local storage — no S3 client available")
        async with self._session.client(
            "s3",
            endpoint_url=self._endpoint,
        ) as s3:
            yield s3

    async def _try_connect(self) -> bool:
        """Test if MinIO is reachable. Returns False to fall back to local."""
        if self._use_local:
            return False
        try:
            async with self._session.client(
                "s3", endpoint_url=self._endpoint,
            ) as s3:
                await s3.head_bucket(Bucket=self._bucket)
            return True
        except Exception:
            logger.warning(
                "MinIO not available at %s — falling back to local storage at %s",
                self._endpoint, self._local_root,
            )
            self._use_local = True
            os.makedirs(self._local_root, exist_ok=True)
            return False

    # ── bucket management ────────────────────────────────────────────

    async def ensure_bucket(self) -> None:
        """Create the configured bucket if it does not already exist."""
        async with self.client() as s3:
            try:
                await s3.head_bucket(Bucket=self._bucket)
                logger.debug("Bucket %r already exists", self._bucket)
            except Exception:
                # Bucket not found or inaccessible → try to create it
                try:
                    await s3.create_bucket(Bucket=self._bucket)
                    logger.info("Created bucket %r", self._bucket)
                except Exception as exc:
                    logger.warning(
                        "Could not create bucket %r: %s", self._bucket, exc
                    )
                    raise

    # ── local helpers ────────────────────────────────────────────────

    def _local_path(self, key: str) -> str:
        return os.path.join(self._local_root, key.replace("/", os.sep))

    async def _local_put(self, key: str, data: bytes) -> None:
        path = self._local_path(key)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    async def _local_get(self, key: str) -> bytes:
        path = self._local_path(key)
        with open(path, "rb") as f:
            return f.read()

    # ── uploads ──────────────────────────────────────────────────────

    async def upload_dicom(
        self, study_id: str, view: str, filename: str, data: bytes
    ) -> str:
        key = f"dicom/{study_id}/{view}/{filename}"
        if self._use_local:
            await self._local_put(key, data)
            return key
        try:
            async with self.client() as s3:
                await s3.put_object(
                    Bucket=self._bucket, Key=key, Body=data,
                    ContentType="application/dicom",
                )
            return key
        except Exception as exc:
            logger.warning("MinIO upload failed (%s), falling back to local", exc)
            self._use_local = True
            os.makedirs(self._local_root, exist_ok=True)
            await self._local_put(key, data)
            return key

    async def upload_preview(
        self, study_id: str, view: str, preview_bytes: bytes
    ) -> str:
        key = f"previews/{study_id}/{view}.png"
        if self._use_local:
            await self._local_put(key, preview_bytes)
            return key
        try:
            async with self.client() as s3:
                await s3.put_object(
                    Bucket=self._bucket, Key=key, Body=preview_bytes,
                    ContentType="image/png",
                )
            return key
        except Exception as exc:
            logger.warning("MinIO upload failed (%s), falling back to local", exc)
            self._use_local = True
            os.makedirs(self._local_root, exist_ok=True)
            await self._local_put(key, preview_bytes)
            return key

    async def upload_blob(
        self, key: str, data: bytes, content_type: str = "application/octet-stream"
    ) -> str:
        """Upload raw bytes to an arbitrary storage key.

        Args:
            key: Full storage path (e.g. ``heatmaps/{study_id}/{view}_cam.png``).
            data: Binary payload.
            content_type: MIME type.

        Returns:
            The key that was written to.
        """
        if self._use_local:
            await self._local_put(key, data)
            return key
        try:
            async with self.client() as s3:
                await s3.put_object(
                    Bucket=self._bucket, Key=key, Body=data,
                    ContentType=content_type,
                )
            return key
        except Exception as exc:
            logger.warning("MinIO upload failed (%s), falling back to local", exc)
            self._use_local = True
            os.makedirs(self._local_root, exist_ok=True)
            await self._local_put(key, data)
            return key

    # ── downloads ────────────────────────────────────────────────────

    async def download(self, key: str) -> bytes:
        if self._use_local:
            return await self._local_get(key)
        try:
            async with self.client() as s3:
                response = await s3.get_object(Bucket=self._bucket, Key=key)
                body = await response["Body"].read()
            return body
        except Exception as exc:
            logger.warning("MinIO download failed (%s), trying local", exc)
            self._use_local = True
            os.makedirs(self._local_root, exist_ok=True)
            return await self._local_get(key)

    # ── presigned URLs ───────────────────────────────────────────────

    async def get_presigned_url(
        self, key: str, expires: int = 3600
    ) -> str:
        if self._use_local:
            return f"/api/v1/files/{key}"
        async with self.client() as s3:
            url = await s3.generate_presigned_url(
                "get_object",
                Params={"Bucket": self._bucket, "Key": key},
                ExpiresIn=expires,
            )
        return url

    # ── bulk deletion ────────────────────────────────────────────────

    async def delete_study(self, study_id: str) -> None:
        """Delete every object belonging to a study.

        Searches for objects under the prefixes ``dicom/{study_id}/``
        and ``previews/{study_id}/``, then issues a single bulk-delete
        request to MinIO.

        Parameters
        ----------
        study_id : str
            UUID of the study whose objects should be removed.
        """
        async with self.client() as s3:
            keys_to_delete: List[Dict[str, str]] = []

            for prefix in (f"dicom/{study_id}/", f"previews/{study_id}/"):
                paginator = s3.get_paginator("list_objects_v2")
                async for page in paginator.paginate(
                    Bucket=self._bucket, Prefix=prefix
                ):
                    contents = page.get("Contents", [])
                    for obj in contents:
                        keys_to_delete.append({"Key": obj["Key"]})

            if not keys_to_delete:
                logger.debug("No objects to delete for study %s", study_id)
                return

            # Delete in batches of 1000 (S3 limit)
            for i in range(0, len(keys_to_delete), 1000):
                batch = keys_to_delete[i : i + 1000]
                await s3.delete_objects(
                    Bucket=self._bucket,
                    Delete={"Objects": batch},
                )
            logger.info(
                "Deleted %d object(s) for study %s",
                len(keys_to_delete),
                study_id,
            )


# Module-level singleton
storage = StorageBackend()
