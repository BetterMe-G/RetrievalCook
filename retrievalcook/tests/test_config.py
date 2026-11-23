import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from retrievalcook.config import load_environment


class ConfigTests(unittest.TestCase):
    def test_dotenv_no_evaluation_and_environment_precedence(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'.env'
            path.write_text('CHAT_MODEL="file-model"\nMODEL_API_KEY=literal$(not-evaluated)#value\nUNRELATED=no\n')
            with patch.dict(os.environ,{'CHAT_MODEL':'process-model'},clear=True):
                load_environment(path)
                self.assertEqual(os.environ['CHAT_MODEL'],'process-model')
                self.assertEqual(os.environ['MODEL_API_KEY'],'literal$(not-evaluated)#value')
                self.assertNotIn('UNRELATED',os.environ)
