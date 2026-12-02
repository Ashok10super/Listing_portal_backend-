import math
import logging
import asyncpg
from typing import Optional, Dict, Any
from config import AvailableFilterLookups
from error_codes.property_error_code import PropertyErrorCode
from error_codes.search_filter_error_code import FilterLookupErrorCodes
from repository.property_repository import PropertyRepository
from repository.search_filter_repository import SearchFilterRepository
from service.genearted_identity_service import GeneratedIdentityService
from service.media_service import MediaService


class PropertyService:
    def __init__(self, property_repository: PropertyRepository):
        self.property_repository = property_repository

    async def get_properties_list(
        self,
        user_id: Optional[int] = None,
        state: Optional[str] = None,
        city: Optional[str] = None,
        district: Optional[str] = None,
        bank_name: Optional[str] = None,
        property_type: Optional[str] = None,
        property_typre: Optional[str] = None,  # Handle query typo parameter alias
        property_sub_type: Optional[str] = None,
        property_possession_type: Optional[str] = None,
        locality: Optional[str] = None,
        min_price: Optional[float] = None,
        max_price: Optional[float] = None,
        search: Optional[str] = None,
        is_approved: Optional[bool] = None,
        approved_by: Optional[int] = None,
        disapproved_by: Optional[int] = None,
        approval_status: Optional[str] = None,
        created_by: Optional[int] = None,
        liked_only: Optional[bool] = False,
        page: int = 1,
        limit: int = 10,
    ) -> Dict[str, Any]:
        try:
            effective_property_type = property_type or property_typre

            if page < 1:
                page = 1
            if limit < 1 or limit > 100:
                limit = 10

            properties, total_count = await self.property_repository.get_properties(
                user_id=user_id,
                state=state,
                city=city,
                district=district,
                bank_name=bank_name,
                property_type=effective_property_type,
                property_sub_type=property_sub_type,
                property_possession_type=property_possession_type,
                locality=locality,
                min_price=min_price,
                max_price=max_price,
                search=search,
                is_approved=is_approved,
                approved_by=approved_by,
                disapproved_by=disapproved_by,
                approval_status=approval_status,
                created_by=created_by,
                liked_only=liked_only,
                page=page,
                limit=limit,
            )

            total_pages = math.ceil(total_count / limit) if limit > 0 else 1

            result_data = {
                "properties": properties,
                "pagination": {
                    "total": total_count,
                    "page": page,
                    "limit": limit,
                    "total_pages": total_pages,
                    "has_next": page < total_pages,
                    "has_prev": page > 1,
                },
            }

            return self.__get_service_response(
                code=PropertyErrorCode.PR101.name,
                message=PropertyErrorCode.PR101.value,
                is_error=False,
                data=result_data,
            )
        except asyncpg.exceptions.PostgresError as e:
            logging.error(f"Postgres error in get_properties_list: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )
        except Exception as e:
            logging.error(f"Unexpected error in get_properties_list: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def get_property_detail(self, property_id: int, user_id: Optional[int] = None) -> Dict[str, Any]:
        try:
            property_data = await self.property_repository.get_property_by_id(
                property_id=property_id, user_id=user_id
            )
            if not property_data:
                return self.__get_service_response(
                    code=PropertyErrorCode.PR103.name,
                    message=PropertyErrorCode.PR103.value,
                )

            return self.__get_service_response(
                code=PropertyErrorCode.PR102.name,
                message=PropertyErrorCode.PR102.value,
                is_error=False,
                data=property_data,
            )
        except asyncpg.exceptions.PostgresError as e:
            logging.error(f"Postgres error in get_property_detail: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def approve_property(self, property_id: int, admin_id: int) -> Dict[str, Any]:
        try:
            updated = await self.property_repository.approve_property(property_id=property_id, admin_id=admin_id)
            if not updated:
                return self.__get_service_response(
                    code=PropertyErrorCode.PR103.name,
                    message=PropertyErrorCode.PR103.value,
                )
            return self.__get_service_response(
                code=PropertyErrorCode.PR111.name,
                message=PropertyErrorCode.PR111.value,
                is_error=False,
                data=updated,
            )
        except Exception as e:
            logging.error(f"Error in approve_property: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def disapprove_property(self, property_id: int, admin_id: int, reason: Optional[str] = None) -> Dict[str, Any]:
        try:
            updated = await self.property_repository.disapprove_property(
                property_id=property_id, admin_id=admin_id, reason=reason
            )
            if not updated:
                return self.__get_service_response(
                    code=PropertyErrorCode.PR103.name,
                    message=PropertyErrorCode.PR103.value,
                )
            return self.__get_service_response(
                code=PropertyErrorCode.PR112.name,
                message=PropertyErrorCode.PR112.value,
                is_error=False,
                data=updated,
            )
        except Exception as e:
            logging.error(f"Error in disapprove_property: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def update_property(self, property_id: int, update_data: Dict[str, Any], user_id: int) -> Dict[str, Any]:
        try:
            updated = await self.property_repository.update_property(
                property_id=property_id, update_data=update_data, user_id=user_id
            )
            if not updated:
                return self.__get_service_response(
                    code=PropertyErrorCode.PR103.name,
                    message=PropertyErrorCode.PR103.value,
                )
            return self.__get_service_response(
                code=PropertyErrorCode.PR113.name,
                message=PropertyErrorCode.PR113.value,
                is_error=False,
                data=updated,
            )
        except Exception as e:
            logging.error(f"Error in update_property: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def delete_property(self, property_id: int) -> Dict[str, Any]:
        try:
            deleted = await self.property_repository.delete_property(property_id=property_id)
            if not deleted:
                return self.__get_service_response(
                    code=PropertyErrorCode.PR103.name,
                    message=PropertyErrorCode.PR103.value,
                )
            media_urls = deleted.get("media_urls") or []
            for url in media_urls:
                if isinstance(url, str):
                    await MediaService.delete_gcs_blob_from_url(property_id=property_id, media_url=url)
            return self.__get_service_response(
                code=PropertyErrorCode.PR123.name,
                message=PropertyErrorCode.PR123.value,
                is_error=False,
                data={"property_id": property_id},
            )
        except Exception as e:
            logging.error(f"Error in delete_property: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def create_property(self, property_data: Dict[str, Any], user_id: int,generated_identity_service:GeneratedIdentityService) -> Dict[str, Any]:
        try:

            #get the ids and append the ids to the property_data dict
            identity_service_response = await generated_identity_service.get_all_available_id()

            if identity_service_response.get("is_error"):
                return self.__get_service_response(code=PropertyErrorCode.PR109.name,message=PropertyErrorCode.PR109.value,is_error=True)


            generated_id = identity_service_response.get("response").get("data")



            for key,val in generated_id.items():
                if key == "property_unique_id":
                    continue
                else:
                    generated_id[key] = int(val)


            created = await self.property_repository.create_property(
                property_data={**property_data,**generated_id}, user_id=user_id
            )
            #serialize id's
            serialized_property  = self.__serialize_ids(created)
            return self.__get_service_response(
                code=PropertyErrorCode.PR114.name,
                message=PropertyErrorCode.PR114.value,
                is_error=False,
                data=serialized_property,
            )
        except Exception as e:
            logging.error(f"Error in create_property: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def like_property(self, user_id: int, property_id: int) -> Dict[str, Any]:
        try:
            property_data = await self.property_repository.get_property_by_id(property_id=property_id)
            if not property_data:
                return self.__get_service_response(
                    code=PropertyErrorCode.PR103.name,
                    message=PropertyErrorCode.PR103.value,
                )

            await self.property_repository.like_property(user_id=user_id, property_id=property_id)
            return self.__get_service_response(
                code=PropertyErrorCode.PR104.name,
                message=PropertyErrorCode.PR104.value,
                is_error=False,
                data={"property_id": property_id, "is_liked": True},
            )
        except asyncpg.exceptions.PostgresError as e:
            logging.error(f"Postgres error in like_property: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def unlike_property(self, user_id: int, property_id: int) -> Dict[str, Any]:
        try:
            await self.property_repository.unlike_property(user_id=user_id, property_id=property_id)
            return self.__get_service_response(
                code=PropertyErrorCode.PR105.name,
                message=PropertyErrorCode.PR105.value,
                is_error=False,
                data={"property_id": property_id, "is_liked": False},
            )
        except asyncpg.exceptions.PostgresError as e:
            logging.error(f"Postgres error in unlike_property: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def get_liked_properties(self, user_id: int, page: int = 1, limit: int = 10) -> Dict[str, Any]:
        try:
            res = await self.get_properties_list(
                user_id=user_id, liked_only=True, page=page, limit=limit
            )
            if res.get("is_error"):
                return res
            
            res["response"]["code"] = PropertyErrorCode.PR110.name
            res["response"]["message"] = PropertyErrorCode.PR110.value
            return res
        except Exception as e:
            logging.error(f"Unexpected error in get_liked_properties: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )

    async def get_property_metrics(self, admin_user_id: Optional[int] = None) -> Dict[str, Any]:
        try:
            metrics = await self.property_repository.get_property_metrics(admin_user_id=admin_user_id)
            return self.__get_service_response(
                code="PR100",
                message="Property metrics retrieved successfully",
                is_error=False,
                data=metrics,
            )
        except Exception as e:
            logging.error(f"Error in get_property_metrics: {e}")
            return self.__get_service_response(
                code=PropertyErrorCode.PR109.name,
                message=PropertyErrorCode.PR109.value,
            )


    @staticmethod
    def __get_service_response(
        code: str, message: str, is_error: bool = True, data: Any = None, return_data: Optional[Dict] = None
    ) -> Dict[str, Any]:
        return {
            "is_error": is_error,
            "response": {"code": code, "message": message, "data": data},
            "return_data": return_data,
        }
    @staticmethod
    def __serialize_ids(property_dict):
        for key, value in property_dict.items():
            if isinstance(value,int):
                property_dict[key] = str(value)
        return property_dict


class SearchFiltersService:
    def __init__(self, search_filter_repository:SearchFilterRepository):
        self.search_filter_repository = search_filter_repository

    async def get_search_filters(self,request,search_header,query_parameter:int=None) -> Dict[str, Any]:
        try:

            #check if the search header is available in the lookup filters enum or not
            if search_header not in {item.value for item in AvailableFilterLookups}:
                return self.__filter_service_response(code=FilterLookupErrorCodes.SF101.name,message=FilterLookupErrorCodes.SF101.value)

            #if available query the database according  to the search filter header
            filter_data = None #holds the final search filter data

            if search_header == AvailableFilterLookups.bank_name.value:
               filter_data =  self.__serialize_dicts(await self.search_filter_repository.get_all_banks_filter())
            elif search_header == AvailableFilterLookups.state.value:
                filter_data = await self.search_filter_repository.get_all_state_filter()
            elif search_header == AvailableFilterLookups.district.value:
                filter_data = self.__serialize_dicts(await self.search_filter_repository.get_all_district_filter_by_state_id(state_id=query_parameter))
            elif search_header == AvailableFilterLookups.city.value:
                filter_data = self.__serialize_dicts(await self.search_filter_repository.get_all_cities_filter_by_district(district_id=query_parameter))
            elif search_header == AvailableFilterLookups.property_type.value:
                filter_data = await self.search_filter_repository.get_all_property_type_filter()
            elif search_header == AvailableFilterLookups.property_sub_type.value:
                filter_data = await self.search_filter_repository.get_all_property_sub_type_filters()
            elif search_header == AvailableFilterLookups.emd.value:
                filter_data = await self.search_filter_repository.get_emd_filter_value_range()
            elif search_header == AvailableFilterLookups.reserve_price.value:
                filter_data = await self.search_filter_repository.get_reserve_price_filter_value_range()


            if filter_data:
                 return self.__filter_service_response(code=FilterLookupErrorCodes.SF103.name, message=FilterLookupErrorCodes.SF103.value, is_error=False,data=filter_data)

            return self.__filter_service_response(code=FilterLookupErrorCodes.SF102.name,
                                           message=FilterLookupErrorCodes.SF102.value)

        except Exception as e:
            logging.error(f"Error in get_search_filters: {e}")
            return self.__filter_service_response(code=FilterLookupErrorCodes.SF104.name, message=FilterLookupErrorCodes.SF104.value)


    @staticmethod
    def __filter_service_response(
        code: str, message: str, is_error: bool = True, data: Any = None, return_data: Optional[Dict] = None
    ) -> Dict[str, Any]:
        return {
            "is_error": is_error,
            "response": {"code": code, "message": message, "data": data},
            "return_data": return_data,
        }


    @staticmethod
    def __serialize_dicts(list_dicts):
        for data in list_dicts:
            for key, value in data.items():
                data[key] = str(value)
        return list_dicts

