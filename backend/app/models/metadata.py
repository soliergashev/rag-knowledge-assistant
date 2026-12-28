from pydantic import BaseModel, field_validator


def _normalize(value: str) -> str:
    return " ".join(value.lower().split())


class DocumentMetadata(BaseModel):
    summary: str
    category: str
    tags: list[str]

    @field_validator("category")
    @classmethod
    def _clean_category(cls, value: str) -> str:
        return _normalize(value) or "uncategorized"

    @field_validator("tags")
    @classmethod
    def _clean_tags(cls, value: list[str]) -> list[str]:
        return list(dict.fromkeys(t for t in map(_normalize, value) if t))
