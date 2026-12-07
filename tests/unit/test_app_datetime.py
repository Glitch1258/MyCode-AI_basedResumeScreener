import datetime
import pytest

pytestmark = pytest.mark.unit


class TestParse:
    def test_valid(self):
        from app import _parse_datetime_safe
        assert _parse_datetime_safe("2026", "01", "15", "09", "30") \
            == datetime.datetime(2026, 1, 15, 9, 30)

    def test_invalid_day(self):
        from app import _parse_datetime_safe
        with pytest.raises(ValueError):
            _parse_datetime_safe("2026", "02", "30", "09", "00")

    def test_invalid_hour(self):
        from app import _parse_datetime_safe
        with pytest.raises(ValueError):
            _parse_datetime_safe("2026", "01", "01", "25", "00")