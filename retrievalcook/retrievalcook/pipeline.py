from dataclasses import asdict
import json
from pathlib import Path
from .models import Recipe, Needs, Candidate
from .ingredients import normalize, ingredient_matches, matching_vocabulary
from .intent import RuleParser, TemplateExplainer
from .retrieval import Retriever
from .catalog import IngredientCatalog
from .conversation import validate_history
from .constraints import evaluate_recipe
from .recovery import diagnose_and_recover, plan_within_budget


def apply_conditions(needs, overrides):
    allowed = {'available', 'excluded', 'pantry', 'max_minutes', 'max_missing', 'vegetarian'}
    for key, value in (overrides or {}).items():
        if key not in allowed:
            raise ValueError('Unknown condition: ' + key)
        if key in {'available', 'excluded', 'pantry'}:
            if not isinstance(value, list) or any(not isinstance(x, str) for x in value):
                raise ValueError(key + ' must be a list of strings')
            value = sorted(set(normalize(x) for x in value))
        elif key == 'vegetarian':
            if not isinstance(value, bool):
                raise ValueError('vegetarian must be boolean')
        elif value is not None and (type(value) is not int or value < 0):
            raise ValueError(key + ' must be a nonnegative integer or null')
        setattr(needs, key, value)
    return needs


class RuleReranker:
    def rerank(self, needs, candidates):
        peak = max((c.fusion for c in candidates), default=1)
        for c in candidates:
            coverage = sum(any(ingredient_matches(i,a) for i in c.recipe.ingredients) for a in set(needs.available)) / len(set(needs.available)) if needs.available else 0
            missing = len(c.missing) / max(1, len(set(c.recipe.ingredients)-set(needs.pantry)))
            r = c.recipe
            # Shrink low-count ratings toward a neutral prior; never impute raw ratings.
            quality = ((r.rating_mean/5)*r.rating_count + 0.6*10)/(r.rating_count+10) if r.rating_mean is not None else 0.6
            c.components = dict(relevance=c.fusion/peak, coverage=coverage, missing=missing, quality=quality)
            c.score = .50*c.components['relevance'] + .30*coverage - .15*missing + .05*quality
        return sorted(candidates, key=lambda c: (-c.score, c.recipe.recipe_id))


def diversify(candidates, count):
    result = []
    remaining = list(candidates)
    while remaining and len(result) < count:
        def objective(c):
            own = set(c.recipe.ingredients)
            overlap = max((len(own & set(p.recipe.ingredients))/max(1, len(own | set(p.recipe.ingredients))) for p in result), default=0)
            return c.score - .08*overlap
        best = max(remaining, key=objective)
        result.append(best)
        remaining.remove(best)
    return result


class Pipeline:
    def __init__(self, path, embedder=None, parser=None, reranker=None, explainer=None, dense_index=None, index_root=None):
        self.data_path = Path(path)
        rows = json.loads(self.data_path.read_text())
        self.recipes = [Recipe(**row) for row in rows]
        if len({r.recipe_id for r in self.recipes}) != len(self.recipes):
            raise ValueError('Duplicate recipe_id')
        for r in self.recipes:
            r.ingredients = sorted(set(normalize(i) for i in r.ingredients))
            if r.minutes is not None and r.minutes < 0:
                raise ValueError('Negative cooking time')
        self.catalog = IngredientCatalog(self.recipes)
        if index_root is not None:
            from .vector_index import DenseIndex
            if embedder is None:raise ValueError('An embedder is required for the vector index')
            dense_index = DenseIndex(self.recipes, embedder, index_root)
        self.retriever = Retriever(self.recipes, embedder, dense_index)
        self.parser = parser or RuleParser()
        self.reranker = reranker or RuleReranker()
        self.explainer = explainer or TemplateExplainer()

    def recommend(self, text='', previous=None, overrides=None, count=5, mode='hybrid', history=None):
        if mode not in {'hybrid', 'bm25', 'dense'}:
            raise ValueError('Unknown retrieval mode')
        if mode == 'dense' and not self.retriever.embedder:
            raise ValueError('Dense retrieval is not configured')
        needs = apply_conditions(Needs(**(previous or {})), overrides)
        history = validate_history(history)
        needs = self.parser.parse(text, needs, history=history)
        for field in ('available', 'excluded', 'pantry'):
            setattr(needs, field, sorted(set(normalize(x) for x in getattr(needs, field))))
        query = ' '.join([needs.query, *needs.available])
        # Constraints apply before top-k so valid recipes aren't crowded out.
        eligible = {}
        evaluations = {}
        rejected = dict(excluded=0, time=0, vegetarian=0, missing=0)
        # Match once per vocabulary term, rather than repeatedly for all recipes.
        vocabulary = self.catalog.counts
        owned = matching_vocabulary(vocabulary, needs.available)
        pantry = matching_vocabulary(vocabulary, needs.pantry)
        banned = matching_vocabulary(vocabulary, needs.excluded, excluded=True)
        for i, r in enumerate(self.recipes):
            evaluation = evaluate_recipe(r, needs, owned, pantry, banned)
            evaluations[i] = evaluation
            if evaluation.feasible:
                eligible[i] = Candidate(r, 0, matched=evaluation.matched, missing=evaluation.missing,
                                        checks=evaluation.checks)
            else:
                for key, valid in evaluation.checks.items():
                    rejected[key] += not valid
        # Prototype scores the corpus before intersecting eligibility; replace with indexed filters at scale.
        if query.strip():
            ranks, retrieval_details = self.retriever.search_with_details(query, limit=len(self.recipes), mode=mode)
        else:
            ranks, retrieval_details = [(i, 1/61) for i in eligible], {}
        candidates = []
        for i, score in ranks:
            if i in eligible:
                eligible[i].fusion = score
                eligible[i].retrieval = retrieval_details.get(i, {})
                candidates.append(eligible[i])
                if len(candidates) >= 100:
                    break
        original_ids = {c.recipe.recipe_id for c in candidates}
        ranked = self.reranker.rerank(needs, candidates)
        if len({c.recipe.recipe_id for c in ranked}) != len(ranked) or any(c.recipe.recipe_id not in original_ids for c in ranked):
            raise ValueError('Reranker returned duplicate or unknown recipe IDs')
        selected = diversify(ranked, max(1, min(count, 10)))
        explanations = self.explainer.explain(needs, selected)
        results = []
        for c in selected:
            item = asdict(c)
            item['explanation'] = explanations.get(c.recipe.recipe_id, '')
            results.append(item)
        recovery = None
        if not results:
            recovery = diagnose_and_recover(
                self.recipes, evaluations, needs, [index for index, _ in ranks], set(eligible), len(candidates),
                owned, banned,
            )
        planning = plan_within_budget(
            self.recipes, evaluations, needs, [index for index, _ in ranks], set(eligible)
        )
        message = ''
        if recovery:
            message = recovery['summary']
        return dict(needs=asdict(needs), results=results,
                    diagnostics=dict(corpus_size=len(self.recipes), eligible=len(eligible), candidates=len(candidates), rejected=rejected,
                                     retrieval='filters-only' if not query.strip() else ('dense' if mode == 'dense' else ('bm25+dense' if mode == 'hybrid' and self.retriever.embedder else 'bm25')),
                                     mode_requested=mode,
                                     embedding_model=getattr(self.retriever.embedder,'identity',None),
                                     vector_index=self.retriever.dense_index.directory.name if self.retriever.dense_index else None,
                                     parser=type(self.parser).__name__, reranker=type(self.reranker).__name__, explainer=type(self.explainer).__name__),
                    recovery=recovery,
                    planning=planning,
                    message=message)
