"""Download fixed public model artifacts, verify weights, and preserve download provenance."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parents[1]
MODEL='sentence-transformers/all-MiniLM-L6-v2'
REVISION='1110a243fdf4706b3f48f1d95db1a4f5529b4d41'
WEIGHT_SHA256='4278337fd0ff3c68bfb6291042cad8ab363e1d9fbc43dcb499fe91c871902474'
FILES={'onnx/model_qint8_arm64.onnx':'model.onnx','tokenizer.json':'tokenizer.json',
       '1_Pooling/config.json':'pooling.json','sentence_bert_config.json':'sentence_bert_config.json',
       'config.json':'config.json'}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--endpoint',default='https://hf-mirror.com')
    parser.add_argument('--output',type=Path,default=ROOT/'models/minilm')
    args=parser.parse_args();args.output.mkdir(parents=True,exist_ok=True)
    for source,target in FILES.items():
        path=args.output/target
        if not path.exists():
            partial=path.with_suffix(path.suffix+'.part')
            url=f'{args.endpoint.rstrip("/")}/{MODEL}/resolve/{REVISION}/{source}'
            subprocess.run(['curl','-L','--fail','--continue-at','-','--connect-timeout','10','--max-time','900',url,'-o',str(partial)],check=True)
            partial.rename(path)
        if target=='model.onnx' and hashlib.sha256(path.read_bytes()).hexdigest()!=WEIGHT_SHA256:
            raise ValueError('Model checksum mismatch; remove the damaged local model and download it again.')
    manifest={'model':MODEL,'revision':REVISION,'artifact':'onnx/model_qint8_arm64.onnx',
              'license':'Apache-2.0','source':f'https://huggingface.co/{MODEL}',
              'sha256':{target:hashlib.sha256((args.output/target).read_bytes()).hexdigest() for target in FILES.values()}}
    (args.output/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    print('Embedding model verified:',args.output)


if __name__=='__main__':main()
