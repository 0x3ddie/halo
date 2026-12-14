"""Launch or resume the private, development-only paired Inkling evaluation on one H200."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

IMAGE="public.ecr.aws/whitecircle/halo@sha256:aaeab65bf047504335f83964f88e41575e0d7d4b7e3562392b68f297701425c5"
VOLUME="halo-inkling-raid-drafts"
SRC=Path(__file__).resolve().parent

def digest(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle",required=True,type=Path)
    parser.add_argument("--out",required=True,type=Path)
    parser.add_argument("--batch-size",type=int,default=12,choices=[1,2,3,4,6,12])
    parser.add_argument("--launch",action="store_true",help="start billed GPU work; default is local preflight only")
    a=parser.parse_args()
    bundle=a.bundle.resolve()
    b=json.loads((bundle/'bundle.json').read_text())
    assert b['split']=='dev' and b['sampling']['seeds']==[17,29,53]
    files=b['files']; actual={str(f.relative_to(bundle)) for f in bundle.rglob('*') if f.is_file()}
    if actual!=set(files)|{'bundle.json'} or any(digest(bundle/f)!=v for f,v in files.items()): raise ValueError('invalid or extraneous bundle file')
    if any((bundle/f).is_symlink() or '..' in Path(f).parts for f in files): raise ValueError("unsafe bundle path")
    if sys.version_info[:2]!=(3,12): raise ValueError('use the Python 3.12 Modal client')
    code={x:digest(SRC/x) for x in ('backend.py','json_protocol.py','modal_dev.py')}
    run='inkling-draft-dev-'+hashlib.sha256(json.dumps([digest(bundle/'bundle.json'),code,a.batch_size],sort_keys=True).encode()).hexdigest()[:16]
    print(json.dumps(dict(run=run,gpu='H200',count=1,batch_size=a.batch_size,code_sha256=code)),flush=True)
    if not a.launch: return
    import modal
    a.out.mkdir(exist_ok=True,parents=True)
    app=modal.App("inkling-draft-dev-evaluation"); volume=modal.Volume.from_name(VOLUME)
    image=modal.Image.from_registry(IMAGE).entrypoint([]).add_local_dir(bundle,'/raid-dev')
    for f in code: image=image.add_local_file(SRC/f,'/raid-eval-code/'+f)
    @app.function(image=image,gpu='H200',cpu=8,memory=98304,volumes={'/raid-volume':volume},timeout=21600,max_containers=1,retries=0,include_source=False,serialized=True,
                  env={'HF_HOME':'/raid-volume/hf-cache','HF_HUB_OFFLINE':'1','TRANSFORMERS_OFFLINE':'1','PYTHONUNBUFFERED':'1','PYTHONDONTWRITEBYTECODE':'1','PYTORCH_CUDA_ALLOC_CONF':'expandable_segments:True',
                       'TORCHINDUCTOR_CACHE_DIR':'/raid-volume/dev-kernel-cache'})
    def worker(run,bs):
        import sys
        from pathlib import Path
        sys.path[:0]=['/raid-eval-code','/raid-dev']
        from backend import load_backend
        from paired_drafts import run as run_drafts
        out=Path('/raid-volume/dev-evals')/run
        out.mkdir(parents=True,exist_ok=True)
        try:
            generate=load_backend(out,bs)
            run_drafts('/raid-dev',out,generate,after_save=volume.commit)
        finally:
            volume.commit()
        return run
    with modal.enable_output(), app.run(detach=True):
        call=worker.spawn(run,a.batch_size)
        (a.out/'modal-call.json').write_text(json.dumps(dict(run=run,volume=VOLUME,call_id=call.object_id,gpu='H200',backend_code_sha256=code),indent=2))
        print('Modal function call',call.object_id,'volume directory dev-evals/'+run,flush=True)
        assert call.get()==run
    for f in ('backend.json','drafts.json','turns.json'):
        target=a.out/f; temp=target.with_suffix('.part')
        temp.write_bytes(b''.join(volume.read_file(f'dev-evals/{run}/{f}'))); os.replace(temp,target)
    print('verified/downloaded',a.out,flush=True)

if __name__=='__main__': main()
