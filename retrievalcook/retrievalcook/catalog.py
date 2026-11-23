from collections import Counter
from .ingredients import normalize
from .pantry import is_basic_seasoning
from .categories import CATEGORIES, PREFERRED, categorize


class IngredientCatalog:
    def __init__(self, recipes):
        self.counts=Counter(x for r in recipes for x in set(r.ingredients))
        self.items=[{'id':key,'label':key,'frequency':count,'category':categorize(key)}
                    for key,count in self.counts.most_common() if not is_basic_seasoning(key)]

        self.categories=[{'id':key,'label':label,'count':sum(item['category']==key for item in self.items)}
                         for key,label in CATEGORIES]

    def search(self, query='', limit=20, category='all'):
        if category not in {'all',*(key for key,_ in CATEGORIES)}:
            raise ValueError('Unknown ingredient category')
        preferred = PREFERRED.get(category, [PREFERRED[key][i] for i in range(2) for key,_ in CATEGORIES])
        priority={value:i for i,value in enumerate(preferred)}
        query=query.strip().lower()
        english=normalize(query)
        def rank(item):
            text=item['id'];label=item['label'].lower()
            if not query:return (priority.get(text,len(priority)),-item['frequency'],text)
            if text==english or label==query:return (0,-item['frequency'],text)
            if text.startswith(english) or label.startswith(query):return (1,-item['frequency'],text)
            if english in text or query in label:return (2,-item['frequency'],text)
            return None
        candidates=[(rank(item),item) for item in self.items if category=='all' or item['category']==category]
        return [item for score,item in sorted((x for x in candidates if x[0] is not None),key=lambda x:x[0])[:limit]]
