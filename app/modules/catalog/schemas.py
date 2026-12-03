from pydantic import BaseModel


class FavoriteIn(BaseModel):
    favorite: bool | None = None  # omit to toggle
