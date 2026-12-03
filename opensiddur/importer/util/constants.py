from pathlib import Path

from pydantic import BaseModel, Field

BASE_PATH = Path(__file__).absolute().parent.parent.parent.parent
SCHEMA_PATH = BASE_PATH / "schema"
SCHEMA_DOCUMENTATION_PATH = SCHEMA_PATH / "JLPTEI-3.md"
SCHEMA_ODD_PATH = SCHEMA_PATH / "jlptei.odd.xml"
SCHEMA_RNG_PATH = SCHEMA_PATH / "jlptei.odd.xml.relaxng"
SCHEMA_SCH_PATH = SCHEMA_PATH / "jlptei.odd.xml.schematron"
SCHEMA_SCH_XSLT_PATH = SCHEMA_PATH / "jlptei.odd.xml.schematron.xslt"


class Page(BaseModel):
    number: int = Field(description="Page sequence number")
    content: str = Field(description="Page content")
