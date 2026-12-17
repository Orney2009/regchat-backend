from typing import Optional

from pydantic import BaseModel


class RegulationItem(BaseModel):
    id: str
    doc_type: str
    domain: Optional[str] = None
    title: str
    description: Optional[str] = None
    enacted_date: Optional[str] = None
    url: Optional[str] = None
