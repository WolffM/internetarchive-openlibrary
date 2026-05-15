# Bug Reproduction Notes

## Steps to reproduce

1. Visit an author page such as `https://openlibrary.org/authors/OL26439A/Stefan_Zweig`.
2. The page fails to render because one or more editions associated with the author have a `providers` field that contains an invalid entry.
3. To reproduce in code, run:

```python
from openlibrary.book_providers import Acquisition, DirectProvider

# Simulate an Infogami Thing with key=None and no meaningful data
class MockThing:
    def __init__(self, data=None):
        self._data = data or {}
        self.key = None
    def __iter__(self):
        return iter(self._data)
    def __str__(self):
        return "None"

edition = {"key": "/books/OL1M", "providers": [MockThing(data={})]}
dp = DirectProvider()
dp.get_identifiers(edition)  # Raises ValueError: Unknown ebook acquisition format: None
```

## Observed

The page raises and logs the following unhandled exception:

```
ValueError: Unknown ebook acquisition format: None
```

This originates in `openlibrary/book_providers.py` at the `else` clause of `Acquisition.from_json()`. When `DirectProvider.get_identifiers()` iterates over an edition's `providers` list using `map(Acquisition.from_json, providers)`, any entry that is an Infogami `Thing` with `key=None` and no `"href"` or `"url"` in its data causes this error. The `Thing.__str__` returns `"None"` (since `web.safestr(None)` → `"None"`), which is why the error message reads "format: None" rather than showing a dict.

The affected author page (`/authors/OL26439A/Stefan_Zweig`) and similar pages fail to render for all visitors.

## Expected

The page should render successfully even when some editions contain malformed or empty `providers` entries. Invalid provider entries should be skipped with a logged warning, and the rest of the page should continue rendering normally. The fix adds `try/except (TypeError, ValueError)` handling in `AbstractBookProvider.get_acquisitions`, `DirectProvider.get_identifiers`, and `DirectProvider.get_access` so that corrupted data does not crash page rendering.
