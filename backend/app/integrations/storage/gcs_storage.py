"""Google Cloud Storage adapter for SOP PDFs and maintenance manuals (Stage 2)."""

import asyncio
from pathlib import Path

from google.api_core.exceptions import NotFound
from google.cloud import storage


class GCSStorageAdapter:
    """Uploads and downloads enterprise SOP documents in Google Cloud Storage."""

    def __init__(self, bucket_name: str, project_id: str | None = None) -> None:
        if not bucket_name:
            raise ValueError("GCS_SOP_BUCKET must be configured when STORAGE_BACKEND=gcs")
        self.bucket_name = bucket_name
        self.client = storage.Client(project=project_id or None)

    async def upload_bytes(self, object_name: str, data: bytes, content_type: str) -> str:
        """Upload document bytes to GCS and return the gs:// URI."""

        def _upload() -> str:
            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(object_name)
            blob.upload_from_string(data, content_type=content_type)
            return f"gs://{self.bucket_name}/{object_name}"

        return await asyncio.to_thread(_upload)

    async def upload_file(self, local_path: Path, object_name: str) -> str:
        """Upload a local PDF file to GCS."""
        return await self.upload_bytes(object_name, local_path.read_bytes(), "application/pdf")

    async def delete_bytes(self, object_name: str) -> bool:
        """Delete a PDF object from GCS; return False if it was already absent."""

        def _delete() -> bool:
            bucket = self.client.bucket(self.bucket_name)
            blob = bucket.blob(object_name)
            try:
                blob.delete()
                return True
            except NotFound:
                return False

        return await asyncio.to_thread(_delete)
