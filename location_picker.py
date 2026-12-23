"""Pure type-to-filter behavior for the city/country controls.

The Tk widgets should remain responsible for rendering and key events.  This
module deliberately has no Tk dependency so the matching/commit rules can be
tested without a desktop session.
"""

from dataclasses import dataclass
import unicodedata
from typing import Iterable, Sequence


def normalize(value: str) -> str:
    """Return a case/diacritic-insensitive search key."""
    return "".join(
        character
        for character in unicodedata.normalize("NFKD", value.casefold())
        if character.isalnum()
    )


@dataclass(frozen=True)
class PickerOption:
    """A displayed value and optional alternate spellings."""

    value: str
    aliases: tuple[str, ...] = ()

    @property
    def search_values(self) -> tuple[str, ...]:
        return (self.value, *self.aliases)


class TypeToFilter:
    """Filter options while typing and resolve only complete selections.

    ``filter`` is intentionally substring-based for discoverability.  ``resolve``
    is intentionally exact-match-based so a partial query cannot silently be
    treated as a valid country/city when the user presses Save.
    """

    def __init__(self, options: Sequence[PickerOption] = ()):
        self.options = tuple(options)

    def filter(self, query: str) -> tuple[str, ...]:
        query_key = normalize(query.strip())
        if not query_key:
            return tuple(option.value for option in self.options)
        return tuple(
            option.value
            for option in self.options
            if any(query_key in normalize(value) for value in option.search_values)
        )

    def resolve(self, value: str) -> PickerOption | None:
        value_key = normalize(value.strip())
        if not value_key:
            return None
        return next(
            (
                option
                for option in self.options
                if any(value_key == normalize(candidate) for candidate in option.search_values)
            ),
            None,
        )


def options_from_pairs(pairs: Iterable[tuple[str, str]]) -> tuple[PickerOption, ...]:
    """Build options from ``(display_value, alternate_value)`` pairs."""
    return tuple(PickerOption(display, (alternate,)) for display, alternate in pairs)
