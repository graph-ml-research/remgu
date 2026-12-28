"""Save a paper record and a related research note.

Run from the repository root:
    python examples/research_discovery/paper_research_workflow.py

The title and author are teaching placeholders, not a real citation.
Records are saved under .research/discovery/materials/.
"""
from remgu import ResearchMaterialManager

materials = ResearchMaterialManager()
paper = materials.register(
    "paper",
    "Example paper: graph context for robust retrieval",
    material_id="example-graph-context-paper",
    authors=["Example Author"],
    year=2025,
    abstract="A placeholder record for demonstrating paper management.",
    source="example",
)
note = materials.register(
    "note",
    "Research question: graph context and retrieval",
    material_id="example-graph-context-note",
    text="Does graph context improve retrieval when some edges are missing?",
    source="example",
)

print(f"Paper: {paper['id']}")
print(f"Note: {note['id']}")
