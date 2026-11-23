"""Own one local server process and restart it when backend code/data manifest changes."""
from pathlib import Path
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[1]


def signature():
    paths=list((ROOT/'retrievalcook').glob('*.py'))+[ROOT/'data/processed/manifest.json',ROOT/'.env',ROOT/'models/minilm/manifest.json']+list((ROOT/'data/indexes').glob('*/manifest.json'))
    return tuple((str(p),p.stat().st_mtime_ns) for p in sorted(paths) if p.exists())


def main():
    child=None
    def stop():
        if child is not None and child.poll() is None:
            child.terminate()
            try:child.wait(timeout=5)
            except subprocess.TimeoutExpired:child.kill();child.wait()
    try:
        last=None
        while True:
            current=signature()
            if current!=last:
                stop();last=current
                child=subprocess.Popen([sys.executable,'-m','retrievalcook.server',*sys.argv[1:]],cwd=ROOT)
            if child.poll() is not None:return child.returncode
            time.sleep(1)
    except KeyboardInterrupt:return 0
    finally:stop()


if __name__=='__main__':sys.exit(main())
