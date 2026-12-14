"""Single-device, on-policy GRPO for the final scout decision."""
import hashlib
import json
from pathlib import Path
import sys
import modal
from suite_modal import IMAGE, REV, volume
from pair_models import CK, SHA

app = modal.App("clashbench-entry-grpo")
image = modal.Image.from_registry(IMAGE).entrypoint([])

@app.function(image=image, gpu="H200", cpu=6, memory=98304, timeout=3600,
              volumes={"/raid-volume":volume}, serialized=True, include_source=False,
              retries=0, max_containers=2,
              env={"HF_HUB_OFFLINE":"1","PYTORCH_CUDA_ALLOC_CONF":"expandable_segments:True"})
def train(rows, warm, run_id):
    import torch
    from transformers import AutoConfig, AutoTokenizer, Inkling2LoopForConditionalGeneration, GenerationConfig, LogitsProcessorList
    from peft import PeftModel, LoraConfig, get_peft_model
    from halo.models.families.inkling2 import apply_inkling2_patches
    from halo.models.attention.inkling2_relative_flex import register_inkling2_relative_flex
    from halo.trainers.grpo.objective.advantages import group_relative_advantages
    torch.manual_seed(491)
    path=Path("/raid-volume/hf-cache/hub/models--thinkingmachines--Inkling-2-Mini/snapshots")/REV
    tok=AutoTokenizer.from_pretrained(path,local_files_only=True)
    tok.pad_token="<|endoftext|>"
    tok.padding_side="left"
    apply_inkling2_patches()
    cfg=AutoConfig.from_pretrained(path,local_files_only=True)
    model=Inkling2LoopForConditionalGeneration.from_pretrained(path,config=cfg,dtype=torch.bfloat16,
        device_map={"":"cuda:0"},attn_implementation=register_inkling2_relative_flex(),
        experts_implementation="grouped_mm",local_files_only=True)
    if warm:
        assert hashlib.sha256((Path(CK)/"adapter_model.safetensors").read_bytes()).hexdigest()==SHA
        model=PeftModel.from_pretrained(model,CK,is_trainable=True)
    else:
        model=get_peft_model(model,LoraConfig(r=16,lora_alpha=32,lora_dropout=0,
              target_modules=r".*language_model\.layers\.\d+\.self_attn\.(q_proj|k_proj|v_proj|relative_position_bias|o_proj)\.linear",
              task_type="CAUSAL_LM"))
    params=[p for p in model.parameters() if p.requires_grad]
    assert sum(p.numel() for p in params)==7716864
    model.enable_input_require_grads()
    model.gradient_checkpointing_enable(gradient_checkpointing_kwargs={"use_reentrant":True})
    opt=torch.optim.AdamW(params,lr=2e-5,weight_decay=0.0)
    def single(x):
        a=tok.encode(str(x),add_special_tokens=False)
        assert len(a)==1
        return a[0]
    nums=[single(i) for i in range(92)]
    comma=single(",")
    prefix=[tok.convert_tokens_to_ids(x) for x in ("<|message_model|>","<|content_text|>")]+[single("[")]
    name="sft-grpo" if warm else "grpo"
    out=Path("/raid-volume/runs")/run_id/name
    assert not out.exists()
    log=[]
    print(name,"loaded",len(rows),flush=True)
    for step,pair in enumerate(rows):
        # Generate the model's own report, with no target coordinates supplied.
        model.eval()
        ids=[tok.apply_chat_template(r["messages"],tokenize=True,add_generation_prompt=True,
             return_dict=True)["input_ids"]+prefix for r in pair]
        batch=tok.pad({"input_ids":ids},padding=True,return_attention_mask=True,return_tensors="pt").to("cuda")
        width=batch.input_ids.shape[1]
        class Grammar:
            def __call__(self,input_ids,scores):
                pos=input_ids.shape[1]-width
                allowed=[comma] if pos%2 else nums[:44 if pos<4 else 92]
                mask=torch.full_like(scores,-torch.inf)
                mask[:,allowed]=scores[:,allowed]
                return mask
        with torch.no_grad():
            gen=model.generate(**batch,generation_config=GenerationConfig(do_sample=False,use_cache=True,
                max_new_tokens=12,pad_token_id=tok.pad_token_id),logits_processor=LogitsProcessorList([Grammar()]),
                logits_to_keep=1,disable_compile=True)
        assert gen.shape[1]==width+12
        # One-token action. Group members share the exact same context and forward.
        model.train()
        opt.zero_grad(set_to_none=True)
        records=[]
        for j,r in enumerate(pair):
            tokens=torch.tensor([ids[j]+gen[j,width:].tolist()],device="cuda")
            logits=model(input_ids=tokens,attention_mask=torch.ones_like(tokens),use_cache=False,
                         logits_to_keep=1).logits[0,-1,nums[:4]].float()
            logp=logits.log_softmax(-1)
            old=logp.detach()
            torch.manual_seed(10000+step*2+j)
            actions=torch.multinomial(old.exp(),32,replacement=True)
            rewards=torch.tensor(r["reward"],device="cuda")[actions]
            adv=group_relative_advantages(rewards,32,"group",std_floor=0.1).detach()
            ratio=(logp[actions]-old[actions]).exp()
            loss=-torch.minimum(ratio*adv,ratio.clamp(.8,1.2)*adv).mean()
            (loss/2).backward()
            records.append(dict(seed=r["seed"],prob=old.exp().tolist(),samples=actions.bincount(minlength=4).tolist(),
                                reward=rewards.mean().item(),spread=rewards.std().item()))
        norm=float(torch.nn.utils.clip_grad_norm_(params,1.,error_if_nonfinite=True))
        if norm:
            opt.step()
        log.append(dict(step=step+1,grad=norm,records=records))
        print(name,step+1,"grad",norm,flush=True)
    assert sum(x["grad"]>0 for x in log)>=len(rows)//2
    model.save_pretrained(out,safe_serialization=True,save_embedding_layers=False)
    digest=hashlib.sha256((out/"adapter_model.safetensors").read_bytes()).hexdigest()
    assert digest!=SHA
    result=dict(path=str(out),sha256=digest,log=log,revision=REV,start=SHA if warm else "base")
    (out/"training.json").write_text(json.dumps(result))
    volume.commit()
    return result

def selected(path):
    pairs=[json.loads(line) for line in path.read_text().splitlines()]
    assert len(pairs)==48 and all(a["seed"]==b["seed"]==3100000+i for i,(a,b) in enumerate(pairs))
    def margin(pair):
        a,b=[r["reward"] for r in pair]
        return min(max(a)-x+max(b)-y for x,y in zip(a,b))
    import random
    # Include high-regret edits and controls in the same run.
    chosen=sorted(pairs,key=margin,reverse=True)
    chosen=chosen[:18]+chosen[-6:]
    random.Random(491).shuffle(chosen)
    return chosen

if __name__=="__main__":
    import time
    out=Path(sys.argv[1])
    rows=selected(out/"train.jsonl")
    run_id="entry-grpo-"+str(int(time.time()))
    with modal.enable_output(),app.run(detach=True):
        calls={name:train.spawn(rows,name=="sft-grpo",run_id) for name in ("grpo","sft-grpo")}
        print({k:v.object_id for k,v in calls.items()},flush=True)
        for name,call in calls.items():
            result=call.get()
            (out/(name+"-train.json")).write_text(json.dumps(result,indent=2))
            print(name,result["path"],result["sha256"],flush=True)
