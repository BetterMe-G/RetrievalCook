from pathlib import Path
import importlib.util
import unittest

ROOT=Path(__file__).resolve().parents[1]
AVAILABLE=(ROOT/'models/minilm/model.onnx').exists() and importlib.util.find_spec('onnxruntime') is not None


@unittest.skipUnless(AVAILABLE,'Local pretrained model and RAG dependencies required')
class LocalEmbeddingsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from retrievalcook.embeddings import LocalEmbedder
        cls.embedder=LocalEmbedder(ROOT/'models/minilm')

    def test_dimensions_normalization_and_padding(self):
        import numpy as np
        batch=self.embedder.encode(['Chicken and rice.','A longer sentence about a vegetarian mushroom and spinach supper.'])
        alone=self.embedder.encode(['Chicken and rice.'])
        self.assertEqual(batch.shape,(2,384))
        np.testing.assert_allclose(np.linalg.norm(batch,axis=1),1,atol=1e-5)
        # Int8 dynamic quantization may vary slightly with batch padding.
        self.assertGreater(float(batch[0]@alone[0]),0.99)
        self.assertEqual(self.embedder.encode([]).shape,(0,384))

    def test_original_tokenizer_truncates_to_model_limit(self):
        encoding=self.embedder.tokenizer.encode('mushroom rice soup ' * 1000)
        self.assertEqual(len(encoding.ids),256)
