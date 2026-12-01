from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from .models import ResourceType, Role


class UserCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: EmailStr
    role: Role
    created_at: datetime


class RoleUpdate(BaseModel):
    role: Role


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class ResourceBase(BaseModel):
    title: str = Field(min_length=1, max_length=500)
    authors: list[str] = Field(default_factory=list)
    abstract: str | None = None
    year: int | None = Field(default=None, ge=1000, le=2100)
    subject: str | None = Field(default=None, max_length=100)
    type: ResourceType
    identifier: str | None = Field(default=None, max_length=100)  # ISBN or DOI
    department: str | None = Field(default=None, max_length=100)


class ResourceCreate(ResourceBase):
    pass


class ResourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=500)
    authors: list[str] | None = None
    abstract: str | None = None
    year: int | None = Field(default=None, ge=1000, le=2100)
    subject: str | None = Field(default=None, max_length=100)
    type: ResourceType | None = None
    identifier: str | None = Field(default=None, max_length=100)
    department: str | None = Field(default=None, max_length=100)


class ResourceOut(ResourceBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    has_file: bool
    created_at: datetime
    updated_at: datetime


class ResourceList(BaseModel):
    total: int
    items: list[ResourceOut]


class SearchHit(ResourceOut):
    score: float | None = None  # relevance in [0, 1]; None for filter-only browsing
    snippet: str | None = None
    matched_by: list[str] = Field(default_factory=list)  # "semantic" and/or "keyword"
    is_bookmarked: bool = False  # for the requesting user


class SearchResponse(BaseModel):
    query: str
    mode: str
    total: int
    page: int
    page_size: int
    results: list[SearchHit]
    message: str | None = None


class ResourceDetail(ResourceOut):
    is_bookmarked: bool = False
    chunk_count: int = 0


class SimilarHit(ResourceOut):
    score: float  # cosine similarity of abstract embeddings, 0..1


class BookmarkOut(ResourceOut):
    bookmarked_at: datetime


class BookmarkList(BaseModel):
    total: int
    items: list[BookmarkOut]


class HistoryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    query: str
    created_at: datetime


# ---- AI features ----

class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    top_k: int = Field(default=5, ge=1, le=8)


class Source(BaseModel):
    n: int
    resource_id: int
    title: str
    authors: list[str]
    year: int | None = None
    snippet: str | None = None
    cited: bool


class AskResponse(BaseModel):
    question: str
    answer: str
    grounded: bool  # False when nothing relevant was found and the model was not called
    sources: list[Source]


class SummaryResponse(BaseModel):
    resource_id: int
    summary: str
    cached: bool


class ResultsSummaryRequest(BaseModel):
    query: str = Field(min_length=2, max_length=500)
    top_k: int = Field(default=5, ge=1, le=8)


class ResultsSummaryResponse(BaseModel):
    query: str
    summary: str | None
    sources: list[Source]
    message: str | None = None


class SuggestionsResponse(BaseModel):
    query: str
    suggestions: list[str]
