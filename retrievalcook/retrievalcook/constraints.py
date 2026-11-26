from dataclasses import dataclass

from .ingredients import is_animal_ingredient


@dataclass(frozen=True)
class ConstraintEvaluation:
    matched: list[str]
    missing: list[str]
    checks: dict[str, bool]
    time_known: bool

    @property
    def feasible(self):
        return all(self.checks.values())


def evaluate_recipe(recipe, needs, owned, pantry, banned):
    ingredients = set(recipe.ingredients)
    matched = sorted(ingredients & owned)
    missing = sorted(ingredients - owned - pantry)
    checks = {
        'excluded': not bool(ingredients & banned),
        'time': needs.max_minutes is None or (recipe.minutes is not None and recipe.minutes <= needs.max_minutes),
        'vegetarian': not needs.vegetarian or (
            'vegetarian' in recipe.tags and not any(is_animal_ingredient(item) for item in ingredients)
        ),
        'missing': needs.max_missing is None or len(missing) <= needs.max_missing,
    }
    return ConstraintEvaluation(matched, missing, checks, recipe.minutes is not None)
