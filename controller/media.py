from io import BytesIO
import json
from typing import Optional

from fastapi import APIRouter, File, Query, UploadFile
from starlette import status
from starlette.requests import Request
from starlette.responses import JSONResponse,StreamingResponse
from service.media_service import MediaService
from repository.media_repository import MediaRepository
from error_codes.media_error_codes import MediaServiceErrorCode
from error_codes.property_error_code import PropertyErrorCode

media_router = APIRouter(prefix="/v1/media")

def __get_media_service(request:Request) -> MediaService:
    db_connection = request.app.state.database_connection
    repository = MediaRepository(db_connection)
    media_service = MediaService(repository)
    return media_service


@media_router.post("/upload-images/{property_id}")
async def create_media(request: Request,property_id: int,image:UploadFile = File(...))->JSONResponse:
    role = getattr(request.state, "role", None)
    normalized_role = str(role).upper() if role else None
    if normalized_role not in ("ADMIN", "SUPER_ADMIN", "EXECUTIVE"):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": PropertyErrorCode.PR115.name, "message": "Unauthorized to upload property media", "data": None},
        )

    service = __get_media_service(request)

    base_url = str(request.base_url).rstrip("/")
    service_response = await service.upload_image(property_id, image, base_url=base_url)

    if service_response.get("is_error"):
        if service_response.get("response").get("code") == MediaServiceErrorCode.MS105.name:
            return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,content=service_response.get("response"))
        else:
            return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST,content=service_response.get("response"))

    return JSONResponse(status_code=status.HTTP_201_CREATED,content=service_response.get("response"))


@media_router.delete("/{property_id}")
async def delete_property_media(
    request: Request,
    property_id: int,
    media_url: Optional[str] = Query(None),
    delete_all: bool = Query(False),
) -> JSONResponse:
    role = getattr(request.state, "role", None)
    normalized_role = str(role).upper() if role else None
    if normalized_role not in ("ADMIN", "SUPER_ADMIN"):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": PropertyErrorCode.PR115.name, "message": "Unauthorized: Only Admins can delete property media", "data": None},
        )

    if not media_url and not delete_all:
        try:
            body = await request.body()
            if body:
                parsed = json.loads(body)
                if isinstance(parsed, dict):
                    media_url = parsed.get("media_url") or media_url
                    delete_all = bool(parsed.get("delete_all", delete_all))
        except Exception:
            pass

    service = __get_media_service(request)
    service_response = await service.delete_media(
        property_id=property_id,
        media_url=media_url,
        delete_all=delete_all,
    )

    if service_response.get("is_error"):
        err_code = service_response.get("response", {}).get("code")
        if err_code == MediaServiceErrorCode.MS105.name:
            return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=service_response.get("response"))
        if err_code == MediaServiceErrorCode.MS106.name:
            return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content=service_response.get("response"))
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=service_response.get("response"))

    return JSONResponse(status_code=status.HTTP_200_OK, content=service_response.get("response"))


@media_router.delete("/{property_id}/{image_name}")
async def delete_property_media_by_name(request: Request, property_id: int, image_name: str) -> JSONResponse:
    role = getattr(request.state, "role", None)
    normalized_role = str(role).upper() if role else None
    if normalized_role not in ("ADMIN", "SUPER_ADMIN"):
        return JSONResponse(
            status_code=status.HTTP_403_FORBIDDEN,
            content={"code": PropertyErrorCode.PR115.name, "message": "Unauthorized: Only Admins can delete property media", "data": None},
        )

    service = __get_media_service(request)
    service_response = await service.delete_media(property_id=property_id, image_name=image_name)

    if service_response.get("is_error"):
        err_code = service_response.get("response", {}).get("code")
        if err_code == MediaServiceErrorCode.MS105.name:
            return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, content=service_response.get("response"))
        if err_code == MediaServiceErrorCode.MS106.name:
            return JSONResponse(status_code=status.HTTP_404_NOT_FOUND, content=service_response.get("response"))
        return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST, content=service_response.get("response"))

    return JSONResponse(status_code=status.HTTP_200_OK, content=service_response.get("response"))


@media_router.get("/{property_id}/{image_name}")
async def get_media(request: Request,property_id: int,image_name: str):

    service = __get_media_service(request)

    service_response =  await service.fetch_media(property_id,image_name)

    if service_response.get("is_error"):
        if service_response.get("response").get("code") == MediaServiceErrorCode.MS105.name:
            return JSONResponse(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,content=service_response.get("response"))
        else:
            return JSONResponse(status_code=status.HTTP_400_BAD_REQUEST,content=service_response.get("response"))

    image_data = service_response.get("return_data")

    return StreamingResponse(
        content=BytesIO(image_data["contents"]),
        media_type=image_data["content_type"],
    )









