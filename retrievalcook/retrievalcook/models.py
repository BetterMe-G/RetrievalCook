from dataclasses import dataclass, field
from typing import Protocol
from .pantry import BASIC_SEASONINGS


@dataclass
class Recipe:
    recipe_id: str
    title: str
    ingredients: list[str]
    steps: list[str]
    minutes: int | float | None = None
    tags: list[str] = field(default_factory=list)
    description: str = ''
    source_url: str | None = None
    rating_mean: float | None = None
    rating_count: int = 0
    ingredient_amounts: dict[str, str] = field(default_factory=dict)

    ingredients_raw: list[str] = field(default_factory=list)
    retrieval_text: str = ''
    source: str = 'unknown'

    @property
    def text(self):
        if self.retrieval_text:
            return self.retrieval_text
        return ' '.join([self.title, *self.ingredients, *self.tags, self.description])


@dataclass
class Needs:
    available: list[str] = field(default_factory=list)
    excluded: list[str] = field(default_factory=list)
    max_minutes: int | None = None
    max_missing: int | None = None
    vegetarian: bool = False
    query: str = ''
    pantry: list[str] = field(default_factory=lambda: sorted(BASIC_SEASONINGS))


@dataclass
class Candidate:
    recipe: Recipe
    fusion: float
    score: float = 0
    matched: list[str] = field(default_factory=list)
    missing: list[str] = field(default_factory=list)
    checks: dict = field(default_factory=dict)
    components: dict = field(default_factory=dict)
    retrieval: dict = field(default_factory=dict)


class Embedder(Protocol):
    def encode(self, texts: list[str]) -> list[list[float]]: ...


class IntentParser(Protocol):
    def parse(self, text: str, previous: Needs, history: list[dict] | None = None) -> Needs: ...


class Reranker(Protocol):
    def rerank(self, needs: Needs, candidates: list[Candidate]) -> list[Candidate]: ...


class Explainer(Protocol):
    def explain(self, needs: Needs, candidates: list[Candidate]) -> dict[str, str]: ...
