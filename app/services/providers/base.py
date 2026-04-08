from typing import List, Protocol

from app.models.schemas import PaperCandidate


class PaperProvider(Protocol):
    name: str

    async def search(self, query: str, limit: int = 10) -> List[PaperCandidate]:
        ...
