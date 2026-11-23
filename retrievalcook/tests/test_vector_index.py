import json
from pathlib import Path
import tempfile
import unittest
try:
    import numpy as np
except ImportError:
    np=None
from retrievalcook.models import Recipe


@unittest.skipIf(np is None,'Install requirements-rag.txt to test vector indexing')
class VectorIndexTests(unittest.TestCase):
    def setUp(self):
        self.recipes=[Recipe('a','Poultry rice',['chicken','rice'],['Cook']),Recipe('b','Fruit cake',['apple'],['Bake'])]
        class Encoder:
            identity={'provider':'test','model':'fixture','revision':'1'}
            calls=[]
            def encode(self,texts):
                self.calls.append(list(texts))
                return [[1.,0.] if 'poultry' in text.lower() or 'chicken' in text.lower() else [0.,1.] for text in texts]
        self.encoder=Encoder()

    def test_build_cache_reload_and_query_only_encoding(self):
        from retrievalcook.vector_index import build_index,DenseIndex
        with tempfile.TemporaryDirectory() as directory:
            folder,built=build_index(self.recipes,self.encoder,directory,batch_size=1)
            self.assertTrue(built)
            self.encoder.calls.clear()
            index=DenseIndex(self.recipes,self.encoder,directory)
            self.assertEqual(self.encoder.calls,[])
            self.assertEqual(index.search('chicken meal',2)[0][0],0)
            self.assertEqual(self.encoder.calls,[['chicken meal']])
            self.encoder.calls.clear()
            self.assertFalse(build_index(self.recipes,self.encoder,directory)[1])
            self.assertEqual(self.encoder.calls,[])

    def test_text_order_and_model_changes_cannot_use_old_cache(self):
        from retrievalcook.vector_index import build_index,DenseIndex
        with tempfile.TemporaryDirectory() as directory:
            build_index(self.recipes,self.encoder,directory)
            with self.assertRaises(ValueError):DenseIndex(list(reversed(self.recipes)),self.encoder,directory)
            self.recipes[0].description='new text'
            with self.assertRaises(ValueError):DenseIndex(self.recipes,self.encoder,directory)
            self.recipes[0].description=''
            self.encoder.identity={**self.encoder.identity,'revision':'2'}
            with self.assertRaises(ValueError):DenseIndex(self.recipes,self.encoder,directory)

    def test_corrupt_cache_and_bad_embeddings_are_rejected(self):
        from retrievalcook.vector_index import build_index,DenseIndex
        with tempfile.TemporaryDirectory() as directory:
            folder,_=build_index(self.recipes,self.encoder,directory)
            with (folder/'vectors.npy').open('ab') as stream:stream.write(b'corrupt')
            with self.assertRaisesRegex(ValueError,'Corrupt'):DenseIndex(self.recipes,self.encoder,directory)
        self.encoder.encode=lambda texts:[[0.,0.] for _ in texts]
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):build_index(self.recipes,self.encoder,directory)
            self.assertFalse(list(Path(directory).glob('*/manifest.json')))

    def test_hybrid_ranks_and_dense_only(self):
        from retrievalcook.vector_index import build_index,DenseIndex
        from retrievalcook.retrieval import Retriever
        with tempfile.TemporaryDirectory() as directory:
            build_index(self.recipes,self.encoder,directory)
            index=DenseIndex(self.recipes,self.encoder,directory)
            retriever=Retriever(self.recipes,dense_index=index)
            ranking,details=retriever.search_with_details('chicken meal',mode='hybrid')
            self.assertEqual(ranking[0][0],0)
            self.assertIn('bm25',details[0]);self.assertIn('dense',details[0])
            self.assertEqual(retriever.search('chicken meal',mode='dense')[0][0],0)
