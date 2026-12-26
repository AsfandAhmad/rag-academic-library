"""Shared types for ids and free text sent by users."""
import re
from typing import Annotated

from pydantic import AfterValidator

_SURROGATE = re.compile(r"[\ud800-\udfff]")


def drop_broken_characters(text: str) -> str:
    return _SURROGATE.sub("", text)


def _check_text(text: str) -> str:
    if _SURROGATE.search(text):
        raise ValueError("This text contains a broken character. Please type it again.")
    return text


# Half of a character pair is valid JSON but can be neither stored nor sent as UTF-8.
Text = Annotated[str, AfterValidator(_check_text)]
# Ids the database cannot hold become 0, which no row has, so they end in the usual 404.
RowId = Annotated[int, AfterValidator(lambda value: value if 0 < value < 2**63 else 0)]
