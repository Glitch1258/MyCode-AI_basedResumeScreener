import pytest
from email_extractor import find_emails, pick_best_email, PLACEHOLDER_EMAIL

pytestmark = pytest.mark.unit


class TestFindEmails:
    def test_plain(self):

        assert find_emails("mail me at a@b.co") == ["a@b.co"]

    def test_obfuscated(self):
        assert find_emails("john [at] corp [dot] com") == ["john@corp.com"]

    def test_junk_rejected(self):
        assert find_emails("noreply@example.com") == []

    def test_dedup(self):
        assert find_emails("a@b.com a@b.com") == ["a@b.com"]

    def test_empty(self):
        assert find_emails("") == []
        assert find_emails(None) == []

    def test_trailing_punct(self):
        assert find_emails("reach a@b.co.") == ["a@b.co"]


class TestPickBest:
    def test_first_wins(self):
        assert pick_best_email("x@y.co z@w.co") == "x@y.co"

    def test_fallback(self):
        assert pick_best_email("nothing here") == PLACEHOLDER_EMAIL