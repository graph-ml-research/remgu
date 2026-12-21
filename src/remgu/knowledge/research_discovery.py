"""Public facade for Research Discovery services."""

MATERIAL_TYPES = {"paper", "discussion", "note", "conversation", "presentation", "seminar", "experiment"}
PROVIDERS = ("openalex", "crossref", "semantic_scholar")

from .research_material_manager import ResearchMaterialManager
from .publication_search_impl import PublicationSearch

__all__ = ["ResearchMaterialManager", "PublicationSearch"]
