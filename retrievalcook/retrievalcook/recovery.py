from dataclasses import asdict


def _recipe_action(recipe, evaluation, needs, rank, kind):
    time_delta = 0 if needs.max_minutes is None else max(0, recipe.minutes - needs.max_minutes)
    shopping_delta = 0 if needs.max_missing is None else max(0, len(evaluation.missing) - needs.max_missing)
    changes = {}
    if time_delta:
        changes['max_minutes'] = {
            'from': needs.max_minutes,
            'to': recipe.minutes,
            'delta': time_delta,
        }
    if shopping_delta:
        changes['max_missing'] = {
            'from': needs.max_missing,
            'to': len(evaluation.missing),
            'delta': shopping_delta,
        }
    return {
        'kind': kind,
        'recipe': asdict(recipe),
        'changes': changes,
        'shopping': evaluation.missing,
        'matched': evaluation.matched,
        'kept_conditions': ['excluded', 'vegetarian'],
        'verification': {
            'verified': True,
            'time_known': evaluation.time_known,
            'excluded': evaluation.checks['excluded'],
            'vegetarian': evaluation.checks['vegetarian'],
        },
        '_cost': (time_delta, shopping_delta),
        '_rank': rank,
    }


def _pareto(actions):
    result = []
    for action in actions:
        cost = action['_cost']
        if any(other['_cost'][0] <= cost[0] and other['_cost'][1] <= cost[1]
               and other['_cost'] != cost for other in actions):
            continue
        result.append(action)
    return result


def _select_distinct(actions, limit=3):
    # Keep the best recipe for each exact adjustment, then expose distinct trade-offs.
    by_cost = {}
    for action in sorted(actions, key=lambda item: (item['_rank'], item['recipe']['recipe_id'])):
        by_cost.setdefault(action['_cost'], action)
    frontier = _pareto(list(by_cost.values()))
    frontier.sort(key=lambda item: (
        len(item['changes']),
        item['_cost'][0] if item['_cost'][1] == 0 else item['_cost'][1] if item['_cost'][0] == 0 else sum(item['_cost']),
        item['_rank'],
    ))
    selected = frontier[:limit]
    for action in selected:
        if action['_cost'][0] == 0:
            action['label'] = 'Keep the time limit'
        elif action['_cost'][1] == 0:
            action['label'] = 'Keep the shopping limit'
        else:
            action['label'] = 'Alternative trade-off'
        action.pop('_cost')
        action.pop('_rank')
    return selected


def diagnose_and_recover(recipes, evaluations, needs, ranked_indices, eligible_indices, candidate_count,
                         owned, banned):
    ranked_position = {index: position for position, index in enumerate(ranked_indices)}
    relevant = ranked_indices if needs.query.strip() else list(range(len(recipes)))
    conflict_terms = sorted(owned & banned)

    if conflict_terms:
        return {
            'reason': 'constraint_conflict',
            'summary': 'Some ingredients are both available and excluded.',
            'conflicts': [{'type': 'available_excluded', 'ingredients': conflict_terms}],
            'unknown_time_candidates': 0,
            'actions': [],
        }
    if eligible_indices and candidate_count == 0:
        return {
            'reason': 'retrieval_miss',
            'summary': 'Recipes satisfy the structured conditions, but this search did not retrieve them.',
            'conflicts': [],
            'unknown_time_candidates': 0,
            'actions': [],
        }

    unknown_time = sum(
        1 for index in relevant
        if evaluations[index].checks['excluded'] and evaluations[index].checks['vegetarian']
        and needs.max_minutes is not None and not evaluations[index].time_known
    )
    actions = []
    for index in relevant:
        recipe = recipes[index]
        evaluation = evaluations[index]
        if not evaluation.checks['excluded'] or not evaluation.checks['vegetarian']:
            continue
        if needs.max_minutes is not None and not evaluation.time_known:
            continue
        time_delta = 0 if needs.max_minutes is None else max(0, recipe.minutes - needs.max_minutes)
        shopping_delta = 0 if needs.max_missing is None else max(0, len(evaluation.missing) - needs.max_missing)
        if not time_delta and not shopping_delta:
            continue
        kind = 'relaxation'
        if shopping_delta == 0 and needs.max_missing is not None:
            kind = 'within_budget'
        actions.append(_recipe_action(recipe, evaluation, needs, ranked_position.get(index, len(recipes)), kind))

    selected = _select_distinct(actions)
    if selected:
        costs = [(item['changes'].get('max_minutes', {}).get('delta', 0),
                  item['changes'].get('max_missing', {}).get('delta', 0)) for item in selected]
        has_time_only = any(time > 0 and shopping == 0 for time, shopping in costs)
        has_shopping_only = any(shopping > 0 and time == 0 for time, shopping in costs)
        bottleneck = ('trade_off' if has_time_only and has_shopping_only else 'time' if has_time_only else
                      'shopping' if has_shopping_only else 'multiple_constraints')
        summary = {
            'time': 'The cooking-time limit is the main bottleneck.',
            'shopping': 'The shopping allowance is the main bottleneck.',
            'trade_off': 'You can keep either the time limit or the shopping limit, but not both.',
            'multiple_constraints': 'More than one condition separates the request from relevant recipes.',
        }[bottleneck]
        return {
            'reason': 'structured_infeasible',
            'summary': summary,
            'bottleneck': bottleneck,
            'conflicts': [],
            'unknown_time_candidates': unknown_time,
            'actions': selected,
        }
    return {
        'reason': 'insufficient_metadata' if unknown_time else 'no_relevant_recipe',
        'summary': ('Relevant recipes have no verified cooking time.' if unknown_time else
                    'No relevant recipe can be recovered by changing only time or shopping allowance.'),
        'conflicts': [],
        'unknown_time_candidates': unknown_time,
        'actions': [],
    }


def plan_within_budget(recipes, evaluations, needs, ranked_indices, eligible_indices, limit=3):
    if needs.max_missing is None or not eligible_indices:
        return None
    positions = {index: position for position, index in enumerate(ranked_indices)}
    ordered = sorted(eligible_indices, key=lambda index: (positions.get(index, len(recipes)), recipes[index].recipe_id))
    groups = []
    for index in ordered[:300]:
        missing = frozenset(evaluations[index].missing)
        if missing and missing not in groups:
            groups.append(missing)
    states = {frozenset()}
    for group in groups:
        additions = {state | group for state in states if len(state | group) <= needs.max_missing}
        states.update(additions)
        if len(states) > 2000:
            # Prefer smaller sets, then sets assembled from higher-ranked recipe evidence.
            states = set(sorted(states, key=lambda state: (len(state), sorted(state)))[:2000])
    states.discard(frozenset())
    if not states:
        return None
    plans = []
    for state in states:
        supported = [index for index in ordered if set(evaluations[index].missing) <= state]
        if not supported:
            continue
        plans.append({
            'shopping': sorted(state),
            'recipes': [{
                'recipe_id': recipes[index].recipe_id,
                'title': recipes[index].title,
                'minutes': recipes[index].minutes,
            } for index in supported[:5]],
            'score': sum(1 / (1 + positions.get(index, len(recipes))) for index in supported),
            'verified': True,
        })
    plans.sort(key=lambda item: (-item['score'], len(item['shopping']), item['shopping']))
    plans = plans[:limit]
    for plan in plans:
        plan.pop('score')
    return {
        'budget': needs.max_missing,
        'summary': 'These complete shopping lists stay within the current allowance.',
        'plans': plans,
    }
