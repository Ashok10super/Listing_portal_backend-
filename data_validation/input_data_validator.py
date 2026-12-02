import json
import re
from datetime import date, datetime, timezone

import starlette.status as status
from pip._internal.utils import logging

from error_codes.auth_error_code import AuthErrorCode
from error_codes.property_error_code import PropertyErrorCode


EMAIL_REGEX = re.compile(r"^[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+$")


def _get_validation_response(code:str,message:str,is_error:bool=True,status_code:int=status.HTTP_400_BAD_REQUEST,data=None) -> dict:
    return {"is_error":is_error,"status_code":status_code,"response":{"code":code,"message":message,"data":data}}


def validate_auth_input(body, required_fields: list, is_login: bool = False) -> dict[str, bool | dict[str, str | None]] | None:
    try:
        dict_body = json.loads(body)
    except json.decoder.JSONDecodeError:
        return _get_validation_response(AuthErrorCode.AU101.name, AuthErrorCode.AU101.value)

    if not dict_body:
        return _get_validation_response(AuthErrorCode.AU108.name, AuthErrorCode.AU108.value, status_code=status.HTTP_400_BAD_REQUEST)

    try:
        if is_login:
            identifier = dict_body.get("email_id") or dict_body.get("email") or dict_body.get("username") or dict_body.get("data")
            if not identifier:
                return _get_validation_response(AuthErrorCode.AU116.name, AuthErrorCode.AU116.value)
            
            password = dict_body.get("password")
            if not password:
                return _get_validation_response(AuthErrorCode.AU106.name, AuthErrorCode.AU106.value)

            # Normalize identifier into dict_body for controller
            dict_body["email_id"] = identifier
            dict_body["data"] = identifier
            return _get_validation_response(AuthErrorCode.AU109.name, AuthErrorCode.AU109.value, is_error=False, status_code=status.HTTP_200_OK, data=dict_body)

        # Registration validation
        if not dict_body.get("role"):
            dict_body["role"] = "USER"

        for field in required_fields:
            if field not in dict_body or dict_body[field] is None or dict_body[field] == "":
                if field in ("email", "email_id"):
                    return _get_validation_response(AuthErrorCode.AU103.name, AuthErrorCode.AU103.value)
                if field == "phone":
                    return _get_validation_response(AuthErrorCode.AU104.name, AuthErrorCode.AU104.value)
                if field == "username":
                    return _get_validation_response(AuthErrorCode.AU110.name, AuthErrorCode.AU110.value)
                if field == "role":
                    return _get_validation_response(AuthErrorCode.AU105.name, AuthErrorCode.AU105.value)
                if field == "password":
                    return _get_validation_response(AuthErrorCode.AU106.name, AuthErrorCode.AU106.value)
                return _get_validation_response(AuthErrorCode.AU102.name, AuthErrorCode.AU102.value)

            if field == "email":
                email_validation_response = __validate_email(dict_body[field])
                if email_validation_response:
                    return email_validation_response
            if field == "password":
                password_validation_response = __validate_password(dict_body[field])
                if password_validation_response:
                    return password_validation_response

        return _get_validation_response(AuthErrorCode.AU109.name, AuthErrorCode.AU109.value, is_error=False, status_code=status.HTTP_200_OK, data=dict_body)

    except Exception as e:
        return _get_validation_response(AuthErrorCode.AU107.name, AuthErrorCode.AU107.value, status_code=status.HTTP_500_INTERNAL_SERVER_ERROR)



def _coerce_property_fields(dict_body: dict, required_fields: list) -> dict:
    """Validate and coerce property payload fields in place."""
    date_fields = {
        "auction_start_date",
        "auction_end_date",
        "auction_verified_on",
        "emd_start_date",
        "emd_end_date",
    }

    int_fields = {
        "auction_id",
        "property_id",
        "state_id",
        "district_id",
        "city_id",
        "bank_id",
    }

    numeric_fields = {
        "emd_amount",
        "reserve_price",
        "increment_price",
        "property_carpet_area_sqft",
        "property_build_up_area_sqft",
    }

    str_fields = {
        "property_pincode",
        "percentage_of_loan",
        "inspector_mobile_no",
        "locality",
        "property_address",
        "property_possession_type",
        "property_type",
        "property_sub_type",
        "property_unique_id",
        "property_status",
        "approval_status",
        "auction_branch",
        "checker_name",
        "checker_designation",
        "inspector_name",
        "inspector_branch",
        "auction_type",
        "branch_name",
        "borrower_name",
        "borrower_address",
    }

    bool_fields = {"is_loan_available", "is_approved"}

    for field in required_fields:
        value = dict_body.get(field)
        if field not in dict_body or value is None or value == "":
            return _get_validation_response(
                PropertyErrorCode.PR118.name,
                PropertyErrorCode.PR118.value,
            )

    for field, value in list(dict_body.items()):
        if value is None or value == "":
            if value == "":
                dict_body[field] = None
            continue

        if field in int_fields:
            dict_body[field] = int(value)

        elif field in date_fields:
            parsed_date = (
                value
                if isinstance(value, datetime)
                else datetime.fromisoformat(str(value).replace("Z", "+00:00"))
            )
            if parsed_date.tzinfo is None:
                parsed_date = parsed_date.replace(tzinfo=timezone.utc)
            dict_body[field] = parsed_date

        elif field in numeric_fields:
            dict_body[field] = float(value)

        elif field in str_fields:
            coerced = str(value).strip()
            dict_body[field] = coerced if coerced != "" else None

        elif field in bool_fields:
            if isinstance(value, str):
                dict_body[field] = value.strip().lower() in ("true", "1", "yes")
            else:
                dict_body[field] = bool(value)

    if dict_body.get("approval_status") is not None:
        normalized_status = dict_body["approval_status"].lower()
        if normalized_status not in ("pending", "approved", "disapproved"):
            return _get_validation_response(
                PropertyErrorCode.PR108.name,
                "Invalid approval_status: must be pending, approved, or disapproved",
                status_code=status.HTTP_400_BAD_REQUEST,
            )
        dict_body["approval_status"] = normalized_status

    return _get_validation_response(
        PropertyErrorCode.PR119.name,
        PropertyErrorCode.PR119.value,
        is_error=False,
        status_code=status.HTTP_200_OK,
        data=dict_body,
    )


def property_input_validator(
    body,
    required_fields: list,
) -> dict[str, Any] | None:
    try:
        dict_body = json.loads(body)
    except (json.JSONDecodeError, TypeError, UnicodeDecodeError):
        return _get_validation_response(
            PropertyErrorCode.PR116.name,
            PropertyErrorCode.PR116.value,
        )

    if not isinstance(dict_body, dict) or not dict_body:
        return _get_validation_response(
            PropertyErrorCode.PR117.name,
            PropertyErrorCode.PR117.value,
        )

    try:
        return _coerce_property_fields(dict_body, required_fields)
    except ValueError as e:
        return _get_validation_response(
            PropertyErrorCode.PR108.name,
            f"Invalid field format: {e}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except Exception:
        return _get_validation_response(
            PropertyErrorCode.PR120.name,
            PropertyErrorCode.PR120.value,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


def property_update_validator(body) -> dict:
    """Validate and normalize partial or full property update payloads."""
    if not body:
        return _get_validation_response(
            PropertyErrorCode.PR119.name,
            PropertyErrorCode.PR119.value,
            is_error=False,
            status_code=status.HTTP_200_OK,
            data={},
        )

    try:
        dict_body = json.loads(body)
    except (json.JSONDecodeError, TypeError, UnicodeDecodeError):
        return _get_validation_response(
            PropertyErrorCode.PR116.name,
            PropertyErrorCode.PR116.value,
        )

    if not isinstance(dict_body, dict):
        return _get_validation_response(
            PropertyErrorCode.PR116.name,
            PropertyErrorCode.PR116.value,
        )

    if not dict_body:
        return _get_validation_response(
            PropertyErrorCode.PR119.name,
            PropertyErrorCode.PR119.value,
            is_error=False,
            status_code=status.HTTP_200_OK,
            data={},
        )

    # Normalize UI camelCase aliases when snake_case keys aren't supplied
    alias_map = {
        "address": "property_address",
        "pincode": "property_pincode",
        "reservePrice": "reserve_price",
        "emdAmount": "emd_amount",
        "possessionStatus": "property_possession_type",
        "type": "property_type",
    }
    for alias, canonical in alias_map.items():
        if alias in dict_body and canonical not in dict_body:
            dict_body[canonical] = dict_body.pop(alias)
        elif alias in dict_body:
            dict_body.pop(alias)

    if "areaSqFt" in dict_body:
        area_val = dict_body.pop("areaSqFt")
        if "property_carpet_area_sqft" not in dict_body:
            dict_body["property_carpet_area_sqft"] = area_val
        if "property_build_up_area_sqft" not in dict_body:
            dict_body["property_build_up_area_sqft"] = area_val

    try:
        return _coerce_property_fields(dict_body, required_fields=[])
    except ValueError as e:
        return _get_validation_response(
            PropertyErrorCode.PR108.name,
            f"Invalid field format: {e}",
            status_code=status.HTTP_400_BAD_REQUEST,
        )
    except Exception:
        return _get_validation_response(
            PropertyErrorCode.PR120.name,
            PropertyErrorCode.PR120.value,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


def __validate_email(email:str)-> dict[str, bool | dict[str, str | None]] | None:
    try:
        if not isinstance(email, str):
            return _get_validation_response(AuthErrorCode.AU111.name, AuthErrorCode.AU111.value)

        email = email.strip()
        if (
            len(email) > 254
            or not EMAIL_REGEX.fullmatch(email)
            or ".." in email
            or email.startswith(".")
            or email.endswith(".")
        ):
            return _get_validation_response(AuthErrorCode.AU111.name, AuthErrorCode.AU111.value)

        local_part, domain = email.rsplit("@", 1)
        if len(local_part) > 64 or any(len(label) > 63 for label in domain.split(".")):
            return _get_validation_response(AuthErrorCode.AU111.name, AuthErrorCode.AU111.value)

        return None
    except Exception:
        return _get_validation_response(
            AuthErrorCode.AU107.name,
            AuthErrorCode.AU107.value,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )


def __validate_password(password:str)-> dict[str, bool | dict[str, str | None]] | None:
    try:
        if not isinstance(password, str):
            return _get_validation_response(AuthErrorCode.AU112.name, AuthErrorCode.AU112.value)

        if (
            len(password) < 8
            or len(password) > 64
            or any(character.isspace() for character in password)
            or not re.search(r"[a-z]", password)
            or not re.search(r"[A-Z]", password)
            or not re.search(r"\d", password)
            or not re.search(r"[^A-Za-z0-9]", password)
        ):
            return _get_validation_response(AuthErrorCode.AU112.name, AuthErrorCode.AU112.value)

        return None
    except Exception:
        return _get_validation_response(
            AuthErrorCode.AU107.name,
            AuthErrorCode.AU107.value,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )

def validate_identity_generator_input(body,required_fields: list[str]) -> dict[str, bool | dict[str, str | None]] | None:
    try:

        body = json.loads(body)

        if not isinstance(body, dict) or not body:
            return _get_validation_response(
            PropertyErrorCode.PR117.name,
            PropertyErrorCode.PR117.value,
        )

        for field in body:

            value = body.get(field)

            if field not in required_fields or not value:
                return _get_validation_response(
                    PropertyErrorCode.PR118.name,
                    PropertyErrorCode.PR118.value,
                )
        return _get_validation_response(
            PropertyErrorCode.PR119.name,
            PropertyErrorCode.PR119.value,
            is_error=False,
            status_code=status.HTTP_200_OK,
            data=body,
        )
    except Exception as e:
        print(e)
        return _get_validation_response(
            PropertyErrorCode.PR120.name,
            PropertyErrorCode.PR120.value,
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        )