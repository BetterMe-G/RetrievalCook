"""Compare real LLM reranking against rules with identical retrieved candidates.
Use probe_model.py curl-config and a private FIFO for network transport.
"""
import argparse
from dataclasses import asdict
import json
import os
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrievalcook.config import load_environment
from retrievalcook.models import Candidate, Needs, Recipe
from retrievalcook.pipeline import RuleReranker, diversify
from retrievalcook.providers import Gateway, LLMReranker
from probe_model import CaptureGateway, Prepared, ReplayGateway

CASES = {
    'chicken': dict(available=['chicken', 'broccoli'], excluded=['peanut'], max_minutes=30,
                    query='chicken broccoli dinner main dish'),
    'vegetarian': dict(available=['mushroom', 'pasta', 'tomato'], vegetarian=True, max_minutes=30,
                       query='vegetarian mushroom tomato pasta dinner main dish'),
}


def candidates_from(rows):
    return [Candidate(**{**row, 'recipe': Recipe(**row['recipe'])}) for row in rows]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['prepare', 'validate'])
    parser.add_argument('--directory', type=Path, required=True)
    parser.add_argument('--case', choices=CASES, default='chicken')
    args = parser.parse_args()
    load_environment()
    directory = args.directory
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    if args.action == 'prepare':
        from retrievalcook.server import build_pipeline
        from retrievalcook.intent import TemplateExplainer
        needs = Needs(**CASES[args.case])

        class FixedParser:
            def parse(self, text, previous, history=None):
                return needs

        class RecordingRules:
            def rerank(self, needs, candidates):
                self.rows = [asdict(c) for c in candidates]
                return RuleReranker().rerank(needs, candidates)

        pipeline = build_pipeline()
        rules = RecordingRules()
        pipeline.parser = FixedParser()
        pipeline.reranker = rules
        pipeline.explainer = TemplateExplainer()
        baseline = pipeline.recommend(count=4)
        (directory / 'baseline.json').write_text(json.dumps(baseline))
        (directory / 'candidates.json').write_text(json.dumps(rules.rows))
        (directory / 'case.json').write_text(json.dumps({'case': args.case, 'needs': asdict(needs)}))
        try:
            LLMReranker(CaptureGateway(directory / 'request-spec.json')).rerank(needs, candidates_from(rules.rows))
        except Prepared:
            pass
        print(json.dumps({'status': 'prepared', 'case': args.case, 'corpus': baseline['diagnostics']['corpus_size'],
                          'retrieval': baseline['diagnostics']['retrieval'], 'candidates': len(rules.rows)}))
    else:
        case = json.loads((directory / 'case.json').read_text())
        needs = Needs(**case['needs'])
        rows = json.loads((directory / 'candidates.json').read_text())
        candidates = candidates_from(rows)
        head = RuleReranker().rerank(needs, candidates)[:20]
        ranked = LLMReranker(ReplayGateway(directory / 'response.json')).rerank(needs, candidates_from(rows))
        assert len(ranked) == len(head) and {c.recipe.recipe_id for c in ranked} == {c.recipe.recipe_id for c in head}
        assert all(all(c.checks.values()) for c in ranked)
        selected = diversify(ranked, 4)
        baseline = json.loads((directory / 'baseline.json').read_text())
        def short(c):
            return {'recipe_id': c.recipe.recipe_id, 'title': c.recipe.title, 'minutes': c.recipe.minutes,
                    'matched': c.matched, 'missing': c.missing, 'checks': c.checks}
        report = {'status': 'real_provider_rerank_passed', 'case': case['case'], 'model': os.environ.get('CHAT_MODEL'), 'model_protocol': Gateway().protocol,
                  'corpus_size': baseline['diagnostics']['corpus_size'], 'retrieval': baseline['diagnostics']['retrieval'],
                  'needs': asdict(needs), 'same_top20_id_set': True, 'all_constraints_pass': True,
                  'rule_top4': [short(Candidate(**{k: v for k, v in {**item, 'recipe': Recipe(**item['recipe'])}.items() if k != 'explanation'})) for item in baseline['results']],
                  'llm_top4_after_diversity': [short(c) for c in selected],
                  'rule_order': [c.recipe.recipe_id for c in head], 'llm_order': [c.recipe.recipe_id for c in ranked],
                  'usage': json.loads((directory / 'response.json').read_text()).get('usage', {}),
                  'limitation': 'Two handwritten probes; no labeled relevance benchmark or proof of general quality improvement.'}
        path = ROOT / 'reports' / ('rerank_probe_' + case['case'] + '.json')
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + '\n')
        print(json.dumps({'status': report['status'], 'case': case['case'], 'same_top20_id_set': True,
                          'all_constraints_pass': True, 'rule_top4': report['rule_top4'],
                          'llm_top4': report['llm_top4_after_diversity'], 'usage': report['usage']}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except Exception as error:
        print(json.dumps({'status': 'probe_failed', 'error_type': type(error).__name__}))
        sys.exit(1)
