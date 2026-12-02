from typing import Annotated, Any, ClassVar, Protocol
from uuid import UUID

from pydantic import (
    AfterValidator,
    AnyUrl,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    ValidationError,
    ValidationInfo,
    WrapValidator,
    field_serializer,
)
from pydantic import BaseModel as PydanticBaseModel
from pydantic_core import Url
from pydantic_core.core_schema import NoInfoWrapValidatorFunction, ValidatorFunctionWrapHandler

from .base import API_PREFIX

# Base


def hyphenize(fname: str) -> str:
    return fname.replace("_", "-")


class BaseModel(PydanticBaseModel):
    model_config = ConfigDict(
        from_attributes=True, alias_generator=hyphenize, populate_by_name=True
    )


class UUIDBaseModel(BaseModel):
    endpoint: ClassVar[str]

    self: str = ""
    uuid: UUID

    @field_serializer("self", check_fields=False)
    def fill_self(self, self_: Any) -> str:
        return f"{API_PREFIX}/{self.endpoint}/{self.uuid}"


# References


class Resource(Protocol):
    uuid: UUID


class ResourceReference:
    """Type factory for Pydantic fields which reference another resource in the API."""

    def __class_getitem__(cls, endpoint: str) -> Any:
        clean_endpoint = f"/{endpoint.strip('/')}"
        api_endpoint_prefix = API_PREFIX + clean_endpoint

        def validate(r: Resource) -> UUID:
            assert isinstance(r.uuid, UUID)  # ruff: ignore[assert]
            return r.uuid

        def serialize_to_path(u: UUID) -> str:
            return f"{api_endpoint_prefix}/{u}"

        return Annotated[
            UUID | None,
            BeforeValidator(validate),
            PlainSerializer(serialize_to_path),
        ]


ArtifactReference = ResourceReference["artifacts"]
ImportReference = ResourceReference["imports"]
TagReference = ResourceReference["tags"]


# URLs to local files


def _validate_has_path(url: Url, vinfo: ValidationInfo[Url]) -> Url:
    if not url.path or not url.path.strip("/"):
        raise ValueError(
            f"URL field `{vinfo.field_name}` must include path component"
            if vinfo.field_name
            else "Unnamed URL field must include path component"
        )
    return url


UrlWithPath = Annotated[AnyUrl, AfterValidator(_validate_has_path)]

# UUID fields coping with endpoint paths


def strip_endpoint(endpoint: str) -> NoInfoWrapValidatorFunction:
    endpoint_str = f"{API_PREFIX}/{endpoint}/"

    def validate_without_endpoint(v: Any, handler: ValidatorFunctionWrapHandler) -> Any:
        try:
            if isinstance(v, str) and v.startswith(endpoint_str):
                return handler(v[len(endpoint_str) :])
            return handler(v)
        except ValidationError as exc:
            raise ValueError(f"Needs to be valid {endpoint} endpoint or UUID") from exc

    return validate_without_endpoint


ArtifactUUID = Annotated[UUID, WrapValidator(strip_endpoint("artifacts"))]
ImportUUID = Annotated[UUID, WrapValidator(strip_endpoint("imports"))]
TagUUID = Annotated[UUID, WrapValidator(strip_endpoint("tags"))]


# Imports


class ImportPost(BaseModel):
    meta: dict[str, Any] | None = None


class ImportPut(BaseModel):
    complete: bool


class ImportResult(UUIDBaseModel):
    endpoint = "imports"
    meta: dict[str, Any]
    complete: bool
    artifacts: list[ArtifactReference]


# Artifacts


class ArtifactPostBase(BaseModel):
    content_type: str | None = None


class ArtifactPost(ArtifactPostBase):
    source_uri: Annotated[UrlWithPath | None, Field(alias="source-uri")] = None


class ArtifactPostLocal(ArtifactPostBase):
    source_uri: Annotated[UrlWithPath, Field(alias="source-uri")]


class ArtifactResult(ArtifactPost, UUIDBaseModel):
    endpoint = "artifacts"
    import_: ImportReference = Field(alias="import")
    file_name: str


# Tags


class QualifiedTagLabel(BaseModel):
    label: Annotated[str, Field(pattern=r"^\S+(?:\s\S+)*$", examples=["Cab", "Taxi"])]
    languages: Annotated[
        list[Annotated[str, Field(pattern=r"^\S\S(?:_\S\S)?$", examples=["en_US", "en_GB"])]],
        Field(validation_alias="languages_by_iso_code"),
    ]


class TagPost(BaseModel):
    labels: list[str | QualifiedTagLabel]
    parents: list[TagUUID] | None = None


class TagPut(BaseModel):
    labels: list[Annotated[str, Field(examples=["Dog", "Cat"])] | QualifiedTagLabel] | None = None
    parents: list[TagUUID] | None = None
    children: list[TagUUID] | None = None


class TagResult(UUIDBaseModel):
    endpoint = "tags"
    label_objs: Annotated[list[QualifiedTagLabel], Field(serialization_alias="labels")]
    parents: list[TagReference]
    children: list[TagReference]
