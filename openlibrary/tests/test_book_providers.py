"""Tests for openlibrary/book_providers.py"""

import pytest

from openlibrary.book_providers import (
    AbstractBookProvider,
    Acquisition,
    DirectProvider,
    EbookAccess,
)


class MockThing:
    """
    Test fixture that simulates an Infogami Thing object with key=None and arbitrary data.

    When a providers list in an edition contains null/empty entries,
    Infogami may represent them as Thing objects with key=None and empty
    or unrelated data. These objects:
    - Support the `in` operator via __iter__ (checks keys of _data)
    - Format as "None" via __str__ (like web.safestr(None))
    """

    def __init__(self, data=None):
        self._data = data or {}
        self.key = None

    def __iter__(self):
        return iter(self._data)

    def __getitem__(self, key):
        return self._data.get(key)

    def get(self, key, default=None):
        return self._data.get(key, default)

    def keys(self):
        return self._data.keys()

    def __str__(self):
        return "None"

    def __repr__(self):
        return f"MockThing(data={self._data})"


class TestAcquisitionFromJson:
    """Tests for Acquisition.from_json"""

    def test_valid_opds_provider(self):
        """from_json should parse a valid OPDS-style provider dict."""
        json_data = {
            "href": "https://example.com/book.epub",
            "type": "application/epub+zip",
            "rel": "http://opds-spec.org/acquisition",
        }
        acq = Acquisition.from_json(json_data)
        assert acq.url == "https://example.com/book.epub"
        assert acq.format == "epub"

    def test_valid_url_provider(self):
        """from_json should parse a valid URL-style provider dict."""
        json_data = {
            "url": "https://example.com/book",
            "access": "read",
            "format": "epub",
        }
        acq = Acquisition.from_json(json_data)
        assert acq.url == "https://example.com/book"
        assert acq.format == "epub"
        assert acq.access == "open-access"

    def test_invalid_empty_dict_raises_value_error(self):
        """from_json should raise ValueError for an empty dict (no href or url)."""
        with pytest.raises(ValueError, match="Unknown ebook acquisition format"):
            Acquisition.from_json({})

    def test_invalid_thing_like_raises_value_error(self):
        """from_json should raise ValueError for a Thing-like object with no href/url.

        This is the root cause of the bug: Infogami Thing objects with key=None
        and no 'href' or 'url' in their data cause ValueError with the message
        'Unknown ebook acquisition format: None' (because str(thing) == 'None').
        """
        thing = MockThing(data={})
        with pytest.raises(ValueError, match="Unknown ebook acquisition format: None"):
            Acquisition.from_json(thing)

    def test_invalid_thing_with_unrelated_data_raises_value_error(self):
        """from_json should raise ValueError for a Thing with unrelated fields."""
        thing = MockThing(data={"some_key": "some_value"})
        with pytest.raises(ValueError, match="Unknown ebook acquisition format: None"):
            Acquisition.from_json(thing)


class TestAbstractBookProviderGetAcquisitions:
    """Tests for AbstractBookProvider.get_acquisitions"""

    def setup_method(self):
        self.provider = AbstractBookProvider.__new__(AbstractBookProvider)

    def test_valid_providers_returned(self):
        """get_acquisitions should return Acquisition objects for valid providers."""
        edition = {
            "key": "/books/OL1M",
            "providers": [{"url": "https://example.com/book", "access": "read"}],
        }
        result = self.provider.get_acquisitions(edition)
        assert len(result) == 1
        assert result[0].url == "https://example.com/book"

    def test_empty_providers_list(self):
        """get_acquisitions should return empty list when providers is empty."""
        edition = {"key": "/books/OL1M", "providers": []}
        result = self.provider.get_acquisitions(edition)
        assert result == []

    def test_no_providers_field(self):
        """get_acquisitions should return empty list when no providers field."""
        edition = {"key": "/books/OL1M"}
        result = self.provider.get_acquisitions(edition)
        assert result == []

    def test_invalid_provider_entry_skipped(self):
        """get_acquisitions should skip invalid providers and not raise.

        This fixes the 'ValueError: Unknown ebook acquisition format: None' error
        when editions have corrupted/empty provider entries.
        """
        edition = {
            "key": "/books/OL1M",
            "providers": [
                MockThing(data={}),  # invalid: no href/url
                {"url": "https://example.com/book", "access": "read"},  # valid
            ],
        }
        # Should NOT raise ValueError
        result = self.provider.get_acquisitions(edition)
        # Only the valid provider should be returned
        assert len(result) == 1
        assert result[0].url == "https://example.com/book"

    def test_all_invalid_providers_returns_empty(self):
        """get_acquisitions should return empty list when all providers are invalid."""
        edition = {
            "key": "/books/OL1M",
            "providers": [MockThing(data={}), MockThing(data={"bad": "data"})],
        }
        # Should NOT raise ValueError
        result = self.provider.get_acquisitions(edition)
        assert result == []

    def test_none_provider_entry_skipped(self):
        """get_acquisitions should skip None entries in providers list."""
        edition = {
            "key": "/books/OL1M",
            "providers": [
                None,
                {"url": "https://example.com/book", "access": "read"},
            ],
        }
        # Should NOT raise TypeError or ValueError
        result = self.provider.get_acquisitions(edition)
        assert len(result) == 1
        assert result[0].url == "https://example.com/book"


class TestDirectProviderGetIdentifiers:
    """Tests for DirectProvider.get_identifiers"""

    def setup_method(self):
        self.provider = DirectProvider()

    def test_invalid_provider_entry_skipped(self):
        """get_identifiers should skip invalid providers and not raise.

        This is the primary fix for the ValueError raised on the author page:
        'ValueError: Unknown ebook acquisition format: None'
        """
        edition = {
            "key": "/books/OL1M",
            "providers": [MockThing(data={})],  # invalid: no href/url
        }
        # Should NOT raise ValueError
        result = self.provider.get_identifiers(edition)
        assert result == []

    def test_no_providers_returns_empty(self):
        """get_identifiers should return empty list when no providers."""
        edition = {"key": "/books/OL1M"}
        result = self.provider.get_identifiers(edition)
        assert result == []

    def test_none_provider_entry_skipped(self):
        """get_identifiers should skip None entries in providers list."""
        edition = {
            "key": "/books/OL1M",
            "providers": [None],
        }
        # Should NOT raise TypeError
        result = self.provider.get_identifiers(edition)
        assert result == []


class TestDirectProviderGetAccess:
    """Tests for DirectProvider.get_access"""

    def setup_method(self):
        self.provider = DirectProvider()

    def test_invalid_first_provider_returns_no_ebook(self):
        """get_access should return NO_EBOOK when first provider is invalid."""
        edition = {
            "key": "/books/OL1M",
            "providers": [MockThing(data={})],  # invalid: no href/url
        }
        # Should NOT raise ValueError
        result = self.provider.get_access(edition)
        assert result == EbookAccess.NO_EBOOK

    def test_none_first_provider_returns_no_ebook(self):
        """get_access should return NO_EBOOK when first provider is None."""
        edition = {
            "key": "/books/OL1M",
            "providers": [None],
        }
        # Should NOT raise TypeError
        result = self.provider.get_access(edition)
        assert result == EbookAccess.NO_EBOOK
