"""Local pretrained sentence embeddings, using the model's original Rust tokenizer.
Mean pooling + L2 normalization follows the all-MiniLM-L6-v2 model card.
"""
import hashlib
import json
import os
from pathlib import Path

MODEL_ID='sentence-transformers/all-MiniLM-L6-v2'
MODEL_REVISION='1110a243fdf4706b3f48f1d95db1a4f5529b4d41'


def file_sha256(path):
    digest=hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):digest.update(chunk)
    return digest.hexdigest()


class LocalEmbedder:
    def __init__(self, directory, threads=4):
        import numpy as np
        import onnxruntime as ort
        from tokenizers import Tokenizer
        ort.disable_telemetry_events()
        self.np=np
        directory=Path(directory)
        self.identity={
            'provider':'local-onnx', 'model':MODEL_ID, 'revision':MODEL_REVISION,
            'artifact':'model_qint8_arm64.onnx', 'model_sha256':file_sha256(directory/'model.onnx'),
            'tokenizer_sha256':file_sha256(directory/'tokenizer.json'),
            'max_length':256,'pooling':'attention-mask-mean','normalization':'l2',
        }
        settings=json.loads((directory/'pooling.json').read_text())
        if not settings.get('pooling_mode_mean_tokens') or settings.get('word_embedding_dimension')!=384:
            raise ValueError('Unexpected MiniLM pooling configuration')
        self.tokenizer=Tokenizer.from_file(str(directory/'tokenizer.json'))
        self.tokenizer.enable_truncation(max_length=256)
        self.tokenizer.enable_padding(pad_id=0,pad_token='[PAD]')
        options=ort.SessionOptions()
        options.intra_op_num_threads=threads;options.inter_op_num_threads=1
        options.log_severity_level=3
        self.session=ort.InferenceSession(str(directory/'model.onnx'),sess_options=options,providers=['CPUExecutionProvider'])
        self.input_names={entry.name for entry in self.session.get_inputs()}

    def encode(self,texts):
        np=self.np
        if not texts:return np.empty((0,384),dtype=np.float32)
        encoded=self.tokenizer.encode_batch(list(texts))
        ids=np.asarray([entry.ids for entry in encoded],dtype=np.int64)
        mask=np.asarray([entry.attention_mask for entry in encoded],dtype=np.int64)
        types=np.asarray([entry.type_ids for entry in encoded],dtype=np.int64)
        feeds={key:value for key,value in {'input_ids':ids,'attention_mask':mask,'token_type_ids':types}.items() if key in self.input_names}
        output=self.session.run(None,feeds)[0]
        if output.ndim!=3 or output.shape[-1]!=384:raise ValueError('Unexpected MiniLM output shape')
        weights=mask[:,:,None].astype(np.float32)
        vectors=(output*weights).sum(axis=1)/np.maximum(weights.sum(axis=1),1e-9)
        norms=np.linalg.norm(vectors,axis=1,keepdims=True)
        if not np.isfinite(vectors).all() or (norms<=0).any():raise ValueError('Invalid local embeddings')
        return (vectors/norms).astype(np.float32)
