import asyncpg



class MediaRepository:
    def __init__(self,database_connection:asyncpg.Connection):
        self.__database_connection = database_connection

    async def insert_media_path(self,property_id:int,media_url:str):
        query = """
               INSERT INTO property_media_link (property_id, media_url)
               VALUES ($1, $2)
               RETURNING *
           """

        inserted_row = await self.__database_connection.fetchrow(
            query,
            property_id,
            media_url
        )

        return {
            "message": "Media path successfully added",
            "data": dict(inserted_row) if inserted_row else None
        }

    async def delete_media_by_url(self, property_id: int, media_url: str) -> list[str]:
        query = """
            DELETE FROM property_media_link
            WHERE property_id = $1 AND media_url = $2
            RETURNING media_url
        """
        rows = await self.__database_connection.fetch(query, property_id, media_url)
        return [row["media_url"] for row in rows]

    async def delete_media_by_image_name(self, property_id: int, image_name: str) -> list[str]:
        query = """
            DELETE FROM property_media_link
            WHERE property_id = $1 AND (media_url LIKE $2 OR media_url = $3)
            RETURNING media_url
        """
        rows = await self.__database_connection.fetch(query, property_id, f"%/{image_name}", image_name)
        return [row["media_url"] for row in rows]

    async def delete_all_media_for_property(self, property_id: int) -> list[str]:
        query = """
            DELETE FROM property_media_link
            WHERE property_id = $1
            RETURNING media_url
        """
        rows = await self.__database_connection.fetch(query, property_id)
        return [row["media_url"] for row in rows]
