import asyncio
import json
import os
import sys
import unittest
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock, MagicMock, patch
from urllib.parse import urlencode

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))

from main import app
from service.auth_service import AuthService
from google_bucket_initiation import GoogleBucketStorage


def _make_token(user_id: int, role: str) -> str:
    return AuthService._AuthService__generate_jwt_token(
        AuthService(None, None, None),
        {"user_id": user_id, "role": role},
    )


async def _asgi_request(
    method: str,
    path: str,
    headers: dict | None = None,
    params: dict | None = None,
    json_body: dict | None = None,
    raw_body: bytes = b"",
    content_type: str | None = None,
):
    req_headers = [(b"host", b"testserver")]
    if headers:
        for k, v in headers.items():
            req_headers.append((k.lower().encode("latin-1"), v.encode("latin-1")))
    body = raw_body
    if json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        req_headers.append((b"content-type", b"application/json"))
    elif content_type:
        req_headers.append((b"content-type", content_type.encode("latin-1")))
    if body:
        req_headers.append((b"content-length", str(len(body)).encode("latin-1")))

    query_string = urlencode(params or {}).encode("latin-1")
    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": method.upper(),
        "scheme": "http",
        "path": path,
        "raw_path": path.encode("latin-1"),
        "query_string": query_string,
        "headers": req_headers,
        "client": ("127.0.0.1", 12345),
        "server": ("testserver", 80),
    }

    sent_once = False

    async def receive():
        nonlocal sent_once
        if not sent_once:
            sent_once = True
            return {"type": "http.request", "body": body, "more_body": False}
        return {"type": "http.disconnect"}

    status_code = 500
    resp_body = bytearray()

    async def send(message):
        nonlocal status_code
        if message["type"] == "http.response.start":
            status_code = message["status"]
        elif message["type"] == "http.response.body":
            resp_body.extend(message.get("body", b""))

    await app(scope, receive, send)
    parsed = json.loads(resp_body.decode("utf-8")) if resp_body else None
    return status_code, parsed


class _FakeTransaction:
    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False


class _FakeConn:
    def __init__(self, pool):
        self.pool = pool

    def transaction(self):
        return _FakeTransaction()

    async def execute(self, query, *args):
        self.pool.executed.append((query, args))
        return "UPDATE 1"

    async def fetchval(self, query, *args):
        self.pool.fetchvals.append((query, args))
        if "UPDATE bank_details" in query:
            return self.pool.bank_update_return
        if "SELECT COUNT(*) FROM properties WHERE auction_id" in query:
            return self.pool.remaining_auction_refs
        return 1


class _AcquireCtx:
    def __init__(self, conn):
        self.conn = conn

    async def __aenter__(self):
        return self.conn

    async def __aexit__(self, exc_type, exc, tb):
        return False


class FakePool:
    def __init__(self, existing_row=None):
        self.existing_row = existing_row
        self.executed = []
        self.fetchvals = []
        self.fetched = []
        self.bank_update_return = 101
        self.remaining_auction_refs = 0
        self.media_delete_return = [{"media_url": "http://localhost:8000/v1/media/101/photo1.jpg"}]

    def acquire(self):
        return _AcquireCtx(_FakeConn(self))

    async def fetchrow(self, query, *args):
        return self.existing_row

    async def fetch(self, query, *args):
        self.fetched.append((query, args))
        if "DELETE FROM property_media_link" in query:
            return self.media_delete_return
        return []

    async def fetchval(self, query, *args):
        self.fetchvals.append((query, args))
        return 1


@asynccontextmanager
async def _noop_lifespan(app_instance):
    yield


class AdminPropertyCrudTests(unittest.TestCase):
    def setUp(self):
        self._orig_lifespan = app.router.lifespan_context
        app.router.lifespan_context = _noop_lifespan
        self.sample_row = {
            "property_id": 101,
            "auction_id": 202,
            "bank_id": 3,
            "property_unique_id": "PROP-101",
            "property_pincode": "400001",
            "state_id": 1,
            "state_name": "Maharashtra",
            "district_id": 2,
            "district_name": "Mumbai",
            "city_id": 5,
            "city_name": "Mumbai",
            "locality": "Fort",
            "property_address": "101 Horniman Circle",
            "property_possession_type": "Physical",
            "property_type": "Residential",
            "property_sub_type": "Apartment",
            "property_carpet_area_sqft": 1200.0,
            "property_build_up_area_sqft": 1450.0,
            "is_approved": False,
            "approved_by": None,
            "approved_at": None,
            "disapproved_by": None,
            "listed_date": None,
            "property_fetch_date": None,
            "property_status": "Active",
            "approval_status": "pending",
            "created_by": 9,
            "modified_by": 9,
            "created_at": None,
            "updated_at": None,
            "creator_name": "Admin",
            "creator_email": "admin@test.com",
            "approver_name": None,
            "approver_email": None,
            "disapprover_name": None,
            "auction_start_date": "2026-12-10T10:00:00+00:00",
            "auction_end_date": "2026-12-10T17:00:00+00:00",
            "auction_verified_on": None,
            "auction_branch": "Fort Branch",
            "checker_name": "Checker A",
            "checker_designation": "Manager",
            "emd_amount": 500000.0,
            "emd_start_date": None,
            "emd_end_date": None,
            "reserve_price": 5000000.0,
            "increment_price": 50000.0,
            "inspector_name": "Inspector A",
            "inspector_mobile_no": "9999999999",
            "inspector_branch": "Fort",
            "auction_type": "E-Auction",
            "bank_name": "State Bank of India",
            "branch_name": "Fort Main",
            "borrower_name": "Borrower X",
            "borrower_address": "Mumbai",
            "is_loan_available": True,
            "percentage_of_loan": "75",
            "media_urls": ["http://localhost:8000/v1/media/101/photo1.jpg"],
            "document_urls": [],
            "is_liked": False,
        }
        self.admin_headers = {"Authorization": f"Bearer {_make_token(9, 'ADMIN')}"}
        self.user_headers = {"Authorization": f"Bearer {_make_token(20, 'USER')}"}

    def tearDown(self):
        app.router.lifespan_context = self._orig_lifespan
        GoogleBucketStorage.bucket_connection_object = None

    def test_update_property_requires_admin_and_updates_all_tables(self):
        pool = FakePool(existing_row=self.sample_row)
        app.state.database_connection = pool

        status_user, _ = asyncio.run(
            _asgi_request("PUT", "/v1/properties/101", headers=self.user_headers, json_body={"locality": "Bandra"})
        )
        self.assertEqual(status_user, 403)

        status_bad, _ = asyncio.run(
            _asgi_request("PUT", "/v1/properties/101", headers=self.admin_headers, json_body={"reserve_price": "bad"})
        )
        self.assertEqual(status_bad, 400)

        full_payload = {
            "property_type": "Commercial",
            "property_sub_type": "Commercial Office",
            "property_possession_type": "Symbolic",
            "state_id": 1,
            "district_id": 2,
            "city_id": 6,
            "bank_id": 4,
            "property_unique_id": "PROP-101-UPD",
            "property_pincode": "400050",
            "locality": "Bandra West",
            "property_address": "202 Linking Road",
            "property_carpet_area_sqft": 1800,
            "property_build_up_area_sqft": 2100,
            "property_status": "Active",
            "approval_status": "approved",
            "auction_type": "SARFAESI E-Auction",
            "reserve_price": 7500000,
            "emd_amount": 750000,
            "increment_price": 100000,
            "auction_start_date": "2026-12-15T11:00:00",
            "auction_end_date": "2026-12-15T16:00:00",
            "emd_start_date": "2026-12-05T09:00:00",
            "emd_end_date": "2026-12-14T18:00:00",
            "auction_verified_on": "2026-12-01T10:00:00",
            "auction_branch": "Bandra Recovery Cell",
            "checker_name": "Sunita",
            "checker_designation": "Chief Manager",
            "inspector_name": "Rajesh",
            "inspector_mobile_no": "9820012345",
            "inspector_branch": "West Zone",
            "branch_name": "Bandra SAMB",
            "borrower_name": "Apex Corp",
            "borrower_address": "",
            "is_loan_available": False,
            "percentage_of_loan": "",
        }
        status_ok, body_ok = asyncio.run(
            _asgi_request("PUT", "/v1/properties/101", headers=self.admin_headers, json_body=full_payload)
        )
        self.assertEqual(status_ok, 200)
        self.assertEqual(body_ok["data"]["code"], "PR113")

        executed_sql = "\n".join(q for q, _ in pool.executed)
        self.assertIn("UPDATE auction_details SET", executed_sql)
        self.assertIn("UPDATE properties SET", executed_sql)
        bank_update_calls = [args for q, args in pool.fetchvals if "UPDATE bank_details" in q]
        self.assertEqual(len(bank_update_calls), 1)
        self.assertIn(None, bank_update_calls[0])

    def test_delete_property_cleans_up_all_tables_and_media(self):
        pool = FakePool(existing_row=self.sample_row)
        app.state.database_connection = pool

        mock_blob = MagicMock()
        mock_blob.exists.return_value = True
        mock_bucket = MagicMock()
        mock_bucket.blob.return_value = mock_blob
        GoogleBucketStorage.bucket_connection_object = mock_bucket

        status_user, _ = asyncio.run(_asgi_request("DELETE", "/v1/properties/101", headers=self.user_headers))
        self.assertEqual(status_user, 403)

        status_del, body_del = asyncio.run(_asgi_request("DELETE", "/v1/properties/101", headers=self.admin_headers))
        self.assertEqual(status_del, 200)
        self.assertEqual(body_del["data"]["code"], "PR123")

        executed_sql = "\n".join(q for q, _ in pool.executed)
        self.assertIn("DELETE FROM property_media_link", executed_sql)
        self.assertIn("DELETE FROM auction_document_link", executed_sql)
        self.assertIn("DELETE FROM liked_properties", executed_sql)
        self.assertIn("DELETE FROM bank_details", executed_sql)
        self.assertIn("DELETE FROM properties", executed_sql)
        self.assertIn("DELETE FROM auction_details", executed_sql)
        mock_bucket.blob.assert_called_with("property/101/photo1.jpg")
        mock_blob.delete.assert_called_once()

    def test_delete_property_not_found(self):
        pool = FakePool(existing_row=None)
        app.state.database_connection = pool
        status_nf, body_nf = asyncio.run(_asgi_request("DELETE", "/v1/properties/999999", headers=self.admin_headers))
        self.assertEqual(status_nf, 404)
        self.assertEqual(body_nf["data"]["code"], "PR103")

    def test_media_upload_returns_201_and_delete_works(self):
        pool = FakePool(existing_row=self.sample_row)
        app.state.database_connection = pool

        mock_blob = MagicMock()
        mock_blob.exists.return_value = True
        mock_bucket = MagicMock()
        mock_bucket.blob.return_value = mock_blob
        GoogleBucketStorage.bucket_connection_object = mock_bucket

        boundary = "----TestBoundary7MA4YWxkTrZu0gW"
        multipart_body = (
            f"--{boundary}\r\n"
            f'Content-Disposition: form-data; name="image"; filename="test.png"\r\n'
            f"Content-Type: image/png\r\n\r\n"
        ).encode("utf-8") + b"\x89PNG\r\n\x1a\n" + b"0" * 100 + f"\r\n--{boundary}--\r\n".encode("utf-8")

        with patch("repository.media_repository.MediaRepository.insert_media_path", new_callable=AsyncMock) as mock_insert:
            mock_insert.return_value = {"message": "ok", "data": {"property_id": 101}}
            status_up, body_up = asyncio.run(
                _asgi_request(
                    "POST",
                    "/v1/media/upload-images/101",
                    headers=self.admin_headers,
                    raw_body=multipart_body,
                    content_type=f"multipart/form-data; boundary={boundary}",
                )
            )
            self.assertEqual(status_up, 201)
            self.assertEqual(body_up["code"], "MS104")
            self.assertIn("media_url", body_up["data"])

            status_del_user, _ = asyncio.run(
                _asgi_request(
                    "DELETE",
                    "/v1/media/101",
                    headers=self.user_headers,
                    params={"media_url": "http://localhost:8000/v1/media/101/photo1.jpg"},
                )
            )
            self.assertEqual(status_del_user, 403)

            status_del, body_del = asyncio.run(
                _asgi_request(
                    "DELETE",
                    "/v1/media/101",
                    headers=self.admin_headers,
                    params={"media_url": "http://localhost:8000/v1/media/101/photo1.jpg"},
                )
            )
            self.assertEqual(status_del, 200)
            self.assertEqual(body_del["code"], "MS108")
            mock_blob.delete.assert_called()

            # Verify 1.5 MB image succeeds under 2 MB limit
            med_body = (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="image"; filename="med.png"\r\n'
                f"Content-Type: image/png\r\n\r\n"
            ).encode("utf-8") + b"\x89PNG\r\n\x1a\n" + b"0" * (1500 * 1024) + f"\r\n--{boundary}--\r\n".encode("utf-8")
            status_med, body_med = asyncio.run(
                _asgi_request(
                    "POST",
                    "/v1/media/upload-images/101",
                    headers=self.admin_headers,
                    raw_body=med_body,
                    content_type=f"multipart/form-data; boundary={boundary}",
                )
            )
            self.assertEqual(status_med, 201)
            self.assertEqual(body_med["code"], "MS104")

            # Verify > 2 MB image is rejected with MS103
            big_body = (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="image"; filename="big.png"\r\n'
                f"Content-Type: image/png\r\n\r\n"
            ).encode("utf-8") + b"\x89PNG\r\n\x1a\n" + b"0" * (2 * 1024 * 1024 + 100) + f"\r\n--{boundary}--\r\n".encode("utf-8")
            status_big, body_big = asyncio.run(
                _asgi_request(
                    "POST",
                    "/v1/media/upload-images/101",
                    headers=self.admin_headers,
                    raw_body=big_body,
                    content_type=f"multipart/form-data; boundary={boundary}",
                )
            )
            self.assertEqual(status_big, 400)
            self.assertEqual(body_big["code"], "MS103")


if __name__ == "__main__":
    unittest.main()
