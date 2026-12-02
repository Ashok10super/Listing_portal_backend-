import os
import uuid
from typing import Any, Optional, Dict
import dotenv
from fastapi import UploadFile, File
from starlette.concurrency import run_in_threadpool
from config import AllowedImageExtensions, MAX_FILE_SIZE
from error_codes.media_error_codes import MediaServiceErrorCode
from google_bucket_initiation import GoogleBucketStorage
from repository.media_repository import MediaRepository
dotenv.load_dotenv()


class MediaService:
    def __init__(self, media_repository: MediaRepository):
        self.media_repository = media_repository

    async def upload_image(
        self,
        property_id: int,
        file: UploadFile = File(...),
        base_url: Optional[str] = None,
    ):
        try:
            if not file:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS101.name,
                    message=MediaServiceErrorCode.MS101.value,
                    data=None,
                )
            allowed_types = (
                AllowedImageExtensions.jpeg.value,
                "image/jpg",
                AllowedImageExtensions.png.value,
                AllowedImageExtensions.webp.value,
            )
            if file.content_type not in allowed_types:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS102.name,
                    message=MediaServiceErrorCode.MS102.value,
                    data=None,
                )
            max_bytes_size = MAX_FILE_SIZE
            if file.size is not None and file.size > max_bytes_size:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS103.name,
                    message=MediaServiceErrorCode.MS103.value,
                    data=None,
                )

            bucket_connection = GoogleBucketStorage.bucket_connection_object
            if bucket_connection is None:
                raise RuntimeError("Google Cloud Storage is not initialized")

            extension_by_type = {
                "image/jpeg": "jpg",
                "image/jpg": "jpg",
                "image/png": "png",
                "image/webp": "webp",
            }
            contents = await file.read(MAX_FILE_SIZE + 1)
            if len(contents) > max_bytes_size:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS103.name,
                    message=MediaServiceErrorCode.MS103.value,
                    data=None,
                )

            extension = extension_by_type[file.content_type]
            generated_uuid = str(uuid.uuid4())
            object_name = f"property/{property_id}/{generated_uuid}.{extension}"
            blob = bucket_connection.blob(object_name)

            await run_in_threadpool(
                blob.upload_from_string,
                contents,
                content_type=file.content_type,
            )

            # Save the object path to the database, avoiding unreachable 0.0.0.0 client URLs
            env_domain = (os.getenv("DOMAIN") or "").rstrip("/")
            if not env_domain or "0.0.0.0" in env_domain:
                domain = (
                    base_url
                    or env_domain.replace("0.0.0.0", "localhost")
                    or ""
                ).rstrip("/")
            else:
                domain = env_domain
            media_path = f"{domain}/v1/media/{property_id}/{generated_uuid}.{extension}"
            await self.media_repository.insert_media_path(
                property_id=property_id,
                media_url=media_path,
            )

            return self.__media_service_response(
                code=MediaServiceErrorCode.MS104.name,
                message=MediaServiceErrorCode.MS104.value,
                is_error=False,
                data={
                    "property_id": property_id,
                    "object_name": object_name,
                    "media_url": media_path,
                    "content_type": file.content_type,
                    "size": len(contents),
                },
            )

        except Exception as e:
            print(e)
            return self.__media_service_response(
                MediaServiceErrorCode.MS105.name,
                message=MediaServiceErrorCode.MS105.value,
                data=None,
            )

    @staticmethod
    def __media_service_response(
        code: str,
        message: str,
        is_error: bool = True,
        data: Any = None,
        return_data: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        return {
            "is_error": is_error,
            "response": {"code": code, "message": message, "data": data},
            "return_data": return_data,
        }

    async def fetch_media(
        self,
        property_id: int,
        image_name: str,
    ):
        try:
            bucket_connection = GoogleBucketStorage.bucket_connection_object

            if bucket_connection is None:
                raise RuntimeError("Google Cloud Storage is not initialized")

            # Construct the GCS object path
            object_name = f"property/{property_id}/{image_name}"
            blob = bucket_connection.blob(object_name)

            exists = await run_in_threadpool(blob.exists)

            if not exists:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS106.name,
                    message=MediaServiceErrorCode.MS106.value,
                    data=None,
                )

            contents = await run_in_threadpool(blob.download_as_bytes)

            return self.__media_service_response(
                code=MediaServiceErrorCode.MS107.name,
                message=MediaServiceErrorCode.MS107.value,
                is_error=False,
                data=None,
                return_data={
                    "contents": contents,
                    "content_type": blob.content_type or "application/octet-stream",
                },
            )

        except Exception as e:
            print(f"Fetch media error: {e}")

            return self.__media_service_response(
                code=MediaServiceErrorCode.MS105.name,
                message=MediaServiceErrorCode.MS105.value,
                data=None,
            )

    @staticmethod
    async def delete_gcs_blob_from_url(property_id: int, media_url: str) -> None:
        """Best-effort removal of a GCS object corresponding to a property media URL."""
        try:
            bucket_connection = GoogleBucketStorage.bucket_connection_object
            if bucket_connection is None or not media_url:
                return
            marker = f"/v1/media/{property_id}/"
            if marker in media_url:
                image_name = media_url.split(marker, 1)[1].split("?", 1)[0]
                if not image_name:
                    return
                object_name = f"property/{property_id}/{image_name}"
                blob = bucket_connection.blob(object_name)
                if await run_in_threadpool(blob.exists):
                    await run_in_threadpool(blob.delete)
        except Exception as e:
            print(f"GCS blob delete warning: {e}")

    async def delete_media(
        self,
        property_id: int,
        media_url: Optional[str] = None,
        image_name: Optional[str] = None,
        delete_all: bool = False,
    ) -> Dict[str, Any]:
        try:
            if delete_all:
                deleted_urls = await self.media_repository.delete_all_media_for_property(property_id)
            elif media_url:
                deleted_urls = await self.media_repository.delete_media_by_url(property_id, media_url)
                marker = f"/v1/media/{property_id}/"
                if not deleted_urls and marker in media_url:
                    extracted_name = media_url.split(marker, 1)[1].split("?", 1)[0]
                    if extracted_name:
                        deleted_urls = await self.media_repository.delete_media_by_image_name(
                            property_id, extracted_name
                        )
            elif image_name:
                deleted_urls = await self.media_repository.delete_media_by_image_name(
                    property_id, image_name
                )
            else:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS101.name,
                    message=MediaServiceErrorCode.MS101.value,
                    data=None,
                )

            if not delete_all and not deleted_urls:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS106.name,
                    message=MediaServiceErrorCode.MS106.value,
                    data=None,
                )

            for url in deleted_urls:
                await self.delete_gcs_blob_from_url(property_id=property_id, media_url=url)

            return self.__media_service_response(
                code=MediaServiceErrorCode.MS108.name,
                message=MediaServiceErrorCode.MS108.value,
                is_error=False,
                data={
                    "property_id": property_id,
                    "deleted_urls": deleted_urls,
                },
            )
        except Exception as e:
            print(f"Delete media error: {e}")
            return self.__media_service_response(
                code=MediaServiceErrorCode.MS105.name,
                message=MediaServiceErrorCode.MS105.value,
                data=None,
            )


    @staticmethod
    async def delete_gcs_blob_from_url(property_id: int, media_url: str) -> None:
        """Best-effort removal of a GCS object corresponding to a property media URL."""
        try:
            bucket_connection = GoogleBucketStorage.bucket_connection_object
            if bucket_connection is None or not media_url:
                return
            marker = f"/v1/media/{property_id}/"
            if marker in media_url:
                image_name = media_url.split(marker, 1)[1].split("?", 1)[0]
                if not image_name:
                    return
                object_name = f"property/{property_id}/{image_name}"
                blob = bucket_connection.blob(object_name)
                if await run_in_threadpool(blob.exists):
                    await run_in_threadpool(blob.delete)
        except Exception as e:
            print(f"GCS blob delete warning: {e}")

    async def delete_media(
        self,
        property_id: int,
        media_url: Optional[str] = None,
        image_name: Optional[str] = None,
        delete_all: bool = False,
    ) -> Dict[str, Any]:
        try:
            if delete_all:
                deleted_urls = await self.media_repository.delete_all_media_for_property(property_id)
            elif media_url:
                deleted_urls = await self.media_repository.delete_media_by_url(property_id, media_url)
                marker = f"/v1/media/{property_id}/"
                if not deleted_urls and marker in media_url:
                    extracted_name = media_url.split(marker, 1)[1].split("?", 1)[0]
                    if extracted_name:
                        deleted_urls = await self.media_repository.delete_media_by_image_name(
                            property_id, extracted_name
                        )
            elif image_name:
                deleted_urls = await self.media_repository.delete_media_by_image_name(
                    property_id, image_name
                )
            else:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS101.name,
                    message=MediaServiceErrorCode.MS101.value,
                    data=None,
                )

            if not delete_all and not deleted_urls:
                return self.__media_service_response(
                    code=MediaServiceErrorCode.MS106.name,
                    message=MediaServiceErrorCode.MS106.value,
                    data=None,
                )

            for url in deleted_urls:
                await self.delete_gcs_blob_from_url(property_id=property_id, media_url=url)

            return self.__media_service_response(
                code=MediaServiceErrorCode.MS108.name,
                message=MediaServiceErrorCode.MS108.value,
                is_error=False,
                data={
                    "property_id": property_id,
                    "deleted_urls": deleted_urls,
                },
            )
        except Exception as e:
            print(f"Delete media error: {e}")
            return self.__media_service_response(
                code=MediaServiceErrorCode.MS105.name,
                message=MediaServiceErrorCode.MS105.value,
                data=None,
            )