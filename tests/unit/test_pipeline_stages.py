import pytest
from pipeline_stages import (
    advance_stage, reject_stage, get_stage, next_stage, set_stage,
    DEFAULT_STAGE, REJECTED,
)

pytestmark = pytest.mark.unit


class TestAdvance:
    def test_forward(self):
        assert advance_stage({"/a": "Screened"}, "/a")["/a"] == "Interviewing"

    def test_at_hired_stays(self):
        assert advance_stage({"/a": "Hired"}, "/a")["/a"] == "Hired"

    def test_does_not_mutate(self):
        original = {"/a": "Screened"}
        advance_stage(original, "/a")
        assert original["/a"] == "Screened"


class TestReject:
    def test_marks(self):
        assert reject_stage({}, "/a")["/a"] == REJECTED

    def test_idempotent(self):
        r1 = reject_stage({}, "/a")
        r2 = reject_stage(r1, "/a")
        assert r1 == r2


class TestLookup:
    def test_default(self):
        assert get_stage({}, "/nonexistent") == DEFAULT_STAGE

    def test_invalid_value(self):
        assert get_stage({"/a": "Bogus"}, "/a") == DEFAULT_STAGE