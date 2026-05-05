from typing import Optional

from pydantic import BaseModel


class RegulationItem(BaseModel):
    doc_type: str
    domain: Optional[str] = None
    title: str
    description: Optional[str] = None
    enacted_date: Optional[str] = None
    url: Optional[str] = None
