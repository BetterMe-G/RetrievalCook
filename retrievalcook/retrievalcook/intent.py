from dataclasses import replace
import re
from .ingredients import mentions


class RuleParser:
    """Small, explicit offline baseline; not a substitute for an LLM parser."""
    def parse(self, text, previous, history=None):
        needs = replace(previous, available=list(previous.available), excluded=list(previous.excluded))
        needs.query = text
        clauses = re.split(r'[，,。;；\n]|但是|但|\bbut\b', text)
        for clause in clauses:
            clause = clause.lower()
            found = mentions(clause)
            if re.search(r'不吃|不要|不能|忌|过敏|不喜欢|不放|不加|\b(no|without|avoid|exclude|allergic to|do not eat|don.t eat)\b', clause):
                needs.excluded = sorted(set(needs.excluded + found))
            elif re.search(r'家里|已有|我有|有|剩|食材|\b(have|available|leftover|use|using|ingredients)\b', clause):
                needs.available = sorted(set(needs.available + found))
        if re.search(r'时间不限|不限时间|取消时间|(?i:no time limit|any time|remove (?:the )?time limit)', text):
            needs.max_minutes = None
        else:
            match = re.search(r'(\d+)\s*(?:分钟|minutes?|mins?)', text)
            if match:
                needs.max_minutes = int(match[1])
        match = re.search(r'(?:最多|至多).*?(\d+)\s*种', text) or re.search(r'(?:at most|up to|no more than)\s*(\d+)\s*(?:extra |additional |missing )?ingredients?', text, re.I)
        if match:
            needs.max_missing = int(match[1])
        if '取消素食' in text or re.search(r'not vegetarian|remove vegetarian',text,re.I):
            needs.vegetarian = False
        elif '素食' in text or re.search(r'\bvegetarian\b',text,re.I):
            needs.vegetarian = True
        return needs


class TemplateExplainer:
    def explain(self, needs, candidates):
        result = {}
        for c in candidates:
            parts = []
            if c.matched:
                items = c.matched
                readable = items[0] if len(items)==1 else ', '.join(items[:-1]) + ' and ' + items[-1]
                parts.append('A good way to use your ' + readable + '.')
            missing = len(c.missing)
            parts.append('No extra shopping needed.' if not missing else
                         f'Pick up {missing} more ingredient' + ('.' if missing==1 else 's.'))
            result[c.recipe.recipe_id] = ' '.join(parts)
        return result
