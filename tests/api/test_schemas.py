import uuid
from contextlib import nullcontext
from dataclasses import dataclass
from typing import Annotated, get_args, get_origin
from unittest.mock import Mock

import pytest
from pydantic import (
    BeforeValidator,
    PlainSerializer,
    TypeAdapter,
    ValidationError,
    WrapValidator,
)

from marmolada.api import base, schemas
from marmolada.api.schemas import ResourceReference, UrlWithPath


def test_hyphenize():
    assert schemas.hyphenize("a_b-c_d") == "a-b-c-d"


class Thing:
    def __init__(self, a_thing: int):
        self.uuid = uuid.uuid4()
        self.a_thing = a_thing


class ModelToTest(schemas.BaseModel):
    a_thing: int


class UUIDModelToTest(schemas.UUIDBaseModel):
    endpoint = "endpoint"
    a_thing: int


class TestBaseModel:
    def test_validate(self):
        x = Thing(a_thing=5)
        o = ModelToTest.model_validate(x)
        assert o.a_thing == x.a_thing

    def test_by_alias(self):
        x = Thing(a_thing=5)
        o = ModelToTest.model_validate(x)
        assert o.model_dump(by_alias=True)["a-thing"] == x.a_thing


class TestUUIDBaseModel:
    def test_uuid(self):
        x = Thing(a_thing=10)
        o = UUIDModelToTest.model_validate(x)
        assert isinstance(o.uuid, uuid.UUID)
        assert o.uuid == x.uuid

    def test_self(self):
        x = Thing(a_thing=10)
        o = UUIDModelToTest.model_validate(x)
        assert o.model_dump()["self"] == f"{base.API_PREFIX}/{o.endpoint}/{o.uuid}"


@pytest.mark.parametrize(
    "endpoint", ("endpoint", "/endpoint/"), ids=("without-slashes", "with-slashes")
)
class TestResourceReference:
    def test_validator_serializer(self, endpoint: str) -> None:
        @dataclass
        class Resource:
            uuid: uuid.UUID

        ref_type = ResourceReference[endpoint]

        uuidval = uuid.uuid4()
        resource = Resource(uuid=uuidval)
        expected_parsed = f"{base.API_PREFIX}/{endpoint.strip('/')}/{uuidval}"

        assert get_origin(ref_type) is Annotated
        validator: BeforeValidator
        serializer: PlainSerializer
        _, validator, serializer = get_args(ref_type)

        assert validator.func(resource) == uuidval
        assert serializer.func(uuidval) == expected_parsed


class TestUrlWithPath:
    @pytest.mark.parametrize(
        "testcase",
        ("success", "no-path", "empty-path", "no-path-without-field", "empty-path-without-field"),
    )
    def test_validator(self, testcase):
        succeeds = "success" in testcase
        expectation = nullcontext()

        url = Mock()
        if "no-path" in testcase:
            url.path = None
        elif "empty-path" in testcase:
            url.path = "/"
        else:
            url.path = "/path"

        vinfo = Mock(field_name="field")
        if "without-field" in testcase:
            vinfo.field_name = None

        if not succeeds:
            if "without-field" in testcase:
                match = "Unnamed URL field must include path component"
            else:
                match = "URL field `field` must include path component"
            expectation = pytest.raises(ValueError, match=match)

        _, validator = get_args(UrlWithPath)

        with expectation:
            validated_url = validator.func(url, vinfo)

        if succeeds:
            assert validated_url is url


def test_strip_endpoint():
    TestUUID = Annotated[uuid.UUID, WrapValidator(schemas.strip_endpoint("test"))]

    ta = TypeAdapter(TestUUID)

    test_uuid = uuid.uuid4()

    assert ta.validate_python(str(test_uuid)) == test_uuid
    assert ta.validate_python(f"{base.API_PREFIX}/test/{test_uuid}") == test_uuid

    with pytest.raises(ValidationError, match="Needs to be valid test endpoint or UUID"):
        ta.validate_python("5")
    with pytest.raises(ValidationError, match="Needs to be valid test endpoint or UUID"):
        ta.validate_python(f"{base.API_PREFIX}/test/5")
