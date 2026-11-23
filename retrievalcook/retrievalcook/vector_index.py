"""Versioned, checksummed float32 cosine index. Queries never re-encode the corpus."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import uuid
from .embeddings import file_sha256

FORMAT_VERSION=1


def corpus_digest(recipes):
    digest=hashlib.sha256()
    for recipe in recipes:
        for text in (recipe.recipe_id,recipe.text):
            raw=text.encode();digest.update(struct.pack('>Q',len(raw)));digest.update(raw)
    return digest.hexdigest()


def signature(recipes,embedder):
    return {'format_version':FORMAT_VERSION,'corpus_sha256':corpus_digest(recipes),
            'count':len(recipes),'embedder':embedder.identity}


def cache_directory(root,identity):
    model_hash=hashlib.sha256(json.dumps(identity['embedder'],sort_keys=True).encode()).hexdigest()
    return Path(root)/(identity['corpus_sha256'][:16]+'-'+model_hash[:16])


def normalize_matrix(values,rows,dimension=None):
    import numpy as np
    matrix=np.asarray(values,dtype=np.float32)
    if matrix.ndim!=2 or matrix.shape[0]!=rows or matrix.shape[1]<1:raise ValueError('Embedding shape mismatch')
    if dimension is not None and matrix.shape[1]!=dimension:raise ValueError('Embedding dimension changed')
    norms=np.linalg.norm(matrix,axis=1,keepdims=True)
    if not np.isfinite(matrix).all() or not np.isfinite(norms).all() or (norms<=0).any():
        raise ValueError('Non-finite or zero embedding')
    return matrix/norms


class DenseIndex:
    def __init__(self,recipes,embedder,root):
        import numpy as np
        self.embedder=embedder;self.identity=signature(recipes,embedder)
        self.directory=cache_directory(root,self.identity)
        manifest_path=self.directory/'manifest.json'
        if not manifest_path.exists():
            raise ValueError('No matching vector index. Run .venv/bin/python scripts/build_index.py first.')
        self.manifest=json.loads(manifest_path.read_text())
        if self.manifest.get('identity')!=self.identity:raise ValueError('Vector index identity mismatch')
        for name in ['vectors.npy','recipe_ids.json']:
            if file_sha256(self.directory/name)!=self.manifest['sha256'][name]:raise ValueError('Corrupt vector index: '+name)
        ids=json.loads((self.directory/'recipe_ids.json').read_text())
        if ids!=[recipe.recipe_id for recipe in recipes]:raise ValueError('Vector index recipe order mismatch')
        self.matrix=np.load(self.directory/'vectors.npy',mmap_mode='r',allow_pickle=False)
        expected=(len(recipes),self.manifest['dimension'])
        if self.matrix.shape!=expected or self.matrix.dtype!=np.dtype('float32'):raise ValueError('Invalid vector matrix')

    def search(self,query,limit):
        import numpy as np
        vector=normalize_matrix(self.embedder.encode([query]),1,self.matrix.shape[1])[0]
        scores=self.matrix@vector
        if not np.isfinite(scores).all():raise ValueError('Non-finite dense scores')
        order=np.argsort(-scores,kind='stable')[:limit]
        return [(int(i),float(scores[i])) for i in order]


def build_index(recipes,embedder,root,batch_size=32,progress=None):
    import numpy as np
    if not recipes:raise ValueError('Cannot build an empty index')
    if len({r.recipe_id for r in recipes})!=len(recipes):raise ValueError('Duplicate recipe IDs')
    if batch_size<1:raise ValueError('batch_size must be positive')
    root=Path(root);root.mkdir(parents=True,exist_ok=True)
    identity=signature(recipes,embedder);destination=cache_directory(root,identity)
    if (destination/'manifest.json').exists():
        DenseIndex(recipes,embedder,root)  # verify before reusing
        return destination,False
    staging=root/('.building-'+uuid.uuid4().hex);staging.mkdir()
    try:
        matrix=None;dimension=None
        for start in range(0,len(recipes),batch_size):
            batch=recipes[start:start+batch_size]
            vectors=normalize_matrix(embedder.encode([r.text for r in batch]),len(batch),dimension)
            if matrix is None:
                dimension=vectors.shape[1]
                matrix=np.lib.format.open_memmap(staging/'vectors.npy',mode='w+',dtype='float32',shape=(len(recipes),dimension))
            matrix[start:start+len(batch)]=vectors
            if progress:progress(start+len(batch),len(recipes))
        matrix.flush();del matrix
        (staging/'recipe_ids.json').write_text(json.dumps([r.recipe_id for r in recipes]))
        manifest={'identity':identity,'dimension':dimension,'metric':'cosine','dtype':'float32',
                  'sha256':{name:file_sha256(staging/name) for name in ['vectors.npy','recipe_ids.json']}}
        (staging/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        # Only fully written artifacts become visible to serving processes.
        try:staging.rename(destination)
        except OSError:
            if not destination.exists():raise
            DenseIndex(recipes,embedder,root)
        return destination,True
    finally:
        if staging.exists():shutil.rmtree(staging)
