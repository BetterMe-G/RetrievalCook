from pathlib import Path
import json
import math
import unittest
from retrievalcook.models import Recipe
from retrievalcook.retrieval import Retriever
from retrievalcook.ingredients import tokens


class RetrievalTests(unittest.TestCase):
    def test_inverted_index_preserves_reference_bm25_rrf(self):
        path=Path(__file__).resolve().parents[1]/'data/demo.json'
        retriever=Retriever([Recipe(**r) for r in json.loads(path.read_text())])
        for query in ['egg tomato','chicken rice','tofu mushroom garlic','notfound','egg egg']:
            scores=[]
            for i,doc in enumerate(retriever.docs):
                score=0
                for term in set(tokens(query)):
                    tf=doc.get(term,0)
                    idf=math.log(1+(len(retriever.docs)-retriever.df[term]+0.5)/(retriever.df[term]+0.5))
                    score+=idf*tf*2.2/(tf+1.2*(0.25+0.75*sum(doc.values())/(retriever.average or 1)))
                if score>0:scores.append((i,score))
            scores.sort(key=lambda x:(-x[1],x[0]))
            expected=[(i,1/(60+rank)) for rank,(i,_) in enumerate(scores,1)]
            self.assertEqual(retriever.search(query,limit=100),expected)
