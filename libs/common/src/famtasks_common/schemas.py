import math
from collections.abc import Sequence
from typing import Self

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class CamelModel(BaseModel):
    """camelCase on the wire (the frontend contract), snake_case in Python."""

    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, from_attributes=True)


class Page[T](CamelModel):
    items: list[T]
    total: int
    page: int
    limit: int
    total_pages: int

    @classmethod
    def of(cls, items: Sequence[T], total: int, page: int, limit: int) -> Self:
        return cls(
            items=list(items),
            total=total,
            page=page,
            limit=limit,
            total_pages=math.ceil(total / limit),
        )
