"""Settings of the whole website, changed by administrators. One JSON row in the database."""
import json
from typing import Annotated, Literal, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.ext.asyncio import AsyncSession

from core.guardrails import set_rate_limits
from core.inputs import Text
from db.database import SiteSettings

ROW_ID = 1


def _one_line(text: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split())


def _name(text: str) -> str:
    text = _one_line(text)
    if not text:
        raise ValueError("Please enter a name for the website.")
    return text


Line = Annotated[Text, AfterValidator(_one_line)]


class Site(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    site_name:          Annotated[Text, Field(max_length=30), AfterValidator(_name)] = "Maktab e Hikmat"
    tagline:            Annotated[Line, Field(max_length=120)] = "Every answer comes from your books, with the page number."
    announcement:       Annotated[Line, Field(max_length=300)] = ""       # empty = none
    allow_registration: bool = True
    uploads_enabled:    bool = True
    asking_enabled:     bool = True
    max_upload_mb:      Annotated[int, Field(ge=1, le=20)] = 20
    questions_per_minute: Optional[Annotated[int, Field(ge=1, le=1000)]] = None      # None = the server's own limit
    uploads_per_hour:     Optional[Annotated[int, Field(ge=1, le=1000)]] = None
    default_theme:      Literal["dark", "light"] = "dark"
    show_3d:            bool = True
    # For readers who have not saved research settings of their own
    default_strictness: Literal["relaxed", "balanced", "strict"] = "balanced"
    default_answer_length: Literal["short", "medium", "long"] = "medium"


# What visitors may see before they sign in.
PUBLIC = {"site_name", "tagline", "announcement", "allow_registration", "uploads_enabled", "asking_enabled",
          "max_upload_mb", "default_theme", "show_3d"}


def _apply(site: Site) -> Site:
    set_rate_limits(ask=site.questions_per_minute, upload=site.uploads_per_hour)
    return site


async def load_site(db: AsyncSession) -> Site:
    row = await db.get(SiteSettings, ROW_ID)
    if row is None:
        return _apply(Site())
    saved = {k: v for k, v in json.loads(row.data).items() if k in Site.model_fields}
    try:
        return _apply(Site(**saved))
    except ValidationError as exc:      # a rule became stricter since: only the affected values fall back
        wrong = {error["loc"][0] for error in exc.errors()}
        return _apply(Site(**{k: v for k, v in saved.items() if k not in wrong}))


async def save_site(db: AsyncSession, site: Site) -> Site:
    await db.merge(SiteSettings(id=ROW_ID, data=site.model_dump_json()))
    await db.commit()
    return _apply(site)
