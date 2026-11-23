from collections import Counter, defaultdict
import math
from .ingredients import tokens


def cosine(a,b):
    if len(a)!=len(b) or not len(a):raise ValueError('Embedding dimensions must match and be nonzero')
    denominator=math.sqrt(sum(x*x for x in a)*sum(x*x for x in b))
    return sum(x*y for x,y in zip(a,b))/denominator if denominator else 0.0


class Retriever:
    def __init__(self,recipes,embedder=None,dense_index=None):
        self.recipes=recipes
        self.dense_index=dense_index
        self.embedder=embedder or (dense_index.embedder if dense_index else None)
        self.docs=[Counter(tokens(r.text)) for r in recipes]
        self.df=Counter(t for doc in self.docs for t in doc)
        self.average=sum(sum(d.values()) for d in self.docs)/max(len(self.docs),1)
        self.postings=defaultdict(list);self.length_norm=[]
        for i,doc in enumerate(self.docs):
            self.length_norm.append(1.2*(0.25+0.75*sum(doc.values())/(self.average or 1)))
            for term,frequency in doc.items():self.postings[term].append((i,frequency))
        # In-memory injection remains useful for small tests. Serving uses DenseIndex.
        self.vectors=self.embedder.encode([r.text for r in recipes]) if self.embedder and not dense_index else None
        if self.vectors is not None and len(self.vectors)!=len(recipes):raise ValueError('Embedding response count mismatch')

    def bm25(self,query,limit):
        scores=Counter()
        for term in set(tokens(query)):
            idf=math.log(1+(len(self.docs)-self.df[term]+0.5)/(self.df[term]+0.5))
            for i,tf in self.postings.get(term,()):scores[i]+=idf*tf*2.2/(tf+self.length_norm[i])
        return sorted(scores.items(),key=lambda x:(-x[1],x[0]))[:limit]

    def search_with_details(self,query,limit=100,mode='hybrid'):
        if mode not in {'bm25','dense','hybrid'}:raise ValueError('Unknown retrieval mode')
        if mode=='dense' and not self.embedder:raise ValueError('Dense retrieval is not configured')
        branches={}
        if mode!='dense':branches['bm25']=self.bm25(query,limit)
        if mode!='bm25' and self.embedder:
            if self.dense_index:branches['dense']=self.dense_index.search(query,limit)
            else:
                vector=self.embedder.encode([query])[0]
                branches['dense']=sorted(((i,cosine(vector,v)) for i,v in enumerate(self.vectors)),key=lambda x:(-x[1],x[0]))[:limit]
        scores=Counter();details={}
        for name,ranking in branches.items():
            for rank,(i,raw_score) in enumerate(ranking,1):
                scores[i]+=1/(60+rank)
                details.setdefault(i,{})[name]={'rank':rank,'score':raw_score}
        return sorted(scores.items(),key=lambda x:(-x[1],x[0])),details

    def search(self,query,limit=100,mode='hybrid'):
        return self.search_with_details(query,limit,mode)[0]
