"""One HF/PEFT stack for both arms, using generic object syntax only on the visible channel."""
import contextlib
import hashlib
import json
import time
from pathlib import Path
from json_protocol import viable, complete, token_bytes

MODEL = "thinkingmachines/Inkling-2-Mini"
REV = "fcd43a4241eb71e9f56f5f4d4bb125438cc613d9"
SHA = "b48dab8e6fa59f96ba04006d608dad245cb5b30dada2718681d000d08b9a8b95"
CHECKPOINT = "/raid-volume/runs/20261207-112517Z-226c82ace8d3-f80545/adapter/checkpoint-229"
TEMP = 0.2
LIMIT = 4096

class Pick:
    """Seeded categorical sampling via Gumbel max. Walk candidates in decreasing Gumbel
    score and choose the first legal byte-prefix. This is exact sampling over all legal
    tokens, including tokens below the first candidate window. No top-k truncation."""
    def __init__(self, seed, batch, vocab, ids):
        import torch
        self.torch=torch
        self.generators=[torch.Generator(device='cuda').manual_seed(seed) for _ in range(batch)]
        self.vocab,self.ids=vocab,ids
        self.states=['role']*batch; self.values=[b'']*batch
        self.steps=0; self.started=time.monotonic()
        self.visible_steps=[0]*batch; self.thinking_steps=[0]*batch

    def next(self,row,token):
        s=self.states[row]; role,thought,text,close,eos=self.ids
        raw=self.vocab.get(token)
        if s=='done': return 'done' if token==eos else None
        if s=='role': return 'type' if token==role else None
        if s=='type': return 'think' if token==thought else 'json' if token==text else None
        if s=='think':
            if token==close: return 'role'
            return 'think' if raw else None
        if s=='end': return 'done' if token==eos else None
        if s=='json':
            if token==close and complete(self.values[row]): return 'end'
            if raw and viable(self.values[row]+raw): return 'json'
        return None

    def __call__(self,input_ids,scores):
        torch=self.torch
        width=scores.shape[1]
        # Seed each request independently, reset for each correction as on the original endpoint.
        # Sampling in FP32 on one identical decoding path for both base and tuned.
        noise=torch.stack([torch.empty(width,device=scores.device,dtype=torch.float32).exponential_(generator=g) for g in self.generators])
        perturbed=scores.float()/TEMP - noise.log_()
        picked=[]
        starts=[0]*len(self.states)
        for i,s in enumerate(self.states):
            if s=='role': picked.append((self.ids[0],'type'))
            elif s=='type':
                choices=[self.ids[1],self.ids[2]]; token=choices[perturbed[i,choices].argmax().item()]
                picked.append((token,self.next(i,token)))
            elif s=='done' or s=='end': picked.append((self.ids[-1],'done'))
            else: picked.append(None)
        for k in (4,32,256,2048,16384,width):
            left=[i for i,p in enumerate(picked) if p is None]
            if not left: break
            top=perturbed[left].topk(min(k,width), dim=-1).indices.tolist()
            for i,tokens in zip(left,top):
                for t in tokens[starts[i]:]:
                    future=self.next(i,t)
                    if future:
                        picked[i]=(t,future); break
                starts[i]=len(tokens)
        if any(x is None for x in picked): raise RuntimeError("No grammar-legal token under Inkling protocol")
        result=torch.full_like(scores,-float('inf'))
        for i,(t,future) in enumerate(picked):
            if self.states[i]=='json' and future=='json':
                self.values[i]+=self.vocab[t]; self.visible_steps[i]+=1
            if self.states[i]=='think' and future=='think': self.thinking_steps[i]+=1
            self.states[i]=future; result[i,t]=0
        self.steps+=1
        if self.steps==1 or self.steps%128==0:
            print(f"decode step {self.steps}/{LIMIT}; channels {self.states}; {time.monotonic()-self.started:.1f}s",flush=True)
        return result

def load_backend(savedir, batchsize):
    import torch, transformers, peft
    from transformers import AutoTokenizer, Inkling2LoopForConditionalGeneration, AutoConfig, GenerationConfig, LogitsProcessorList
    from peft import PeftModel
    from halo.models.families.inkling2 import apply_inkling2_patches
    from halo.models.attention.inkling2_relative_flex import register_inkling2_relative_flex
    sd=Path(savedir)
    ck=Path(CHECKPOINT)
    assert hashlib.sha256((ck/'adapter_model.safetensors').read_bytes()).hexdigest()==SHA
    base_dir=Path("/raid-volume/hf-cache/hub/models--thinkingmachines--Inkling-2-Mini/snapshots")/REV
    required={"tokenizer.json":"7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6",
              "chat_template.jinja":"53a9035f3255945704b5857657cfb00c1165090c0641c4f782a0cbf268cc16dc",
              "tokenizer_config.json":"bf09342d285139fd37ce10c70878af1d52cb390e9901e10248654293a80ee636",
              "special_tokens_map.json":"c16f44b3594563d82743ddb0417a2be1bfe3e2000dfad2da4b8f32554593e1a0"}
    assert all(hashlib.sha256((base_dir/n).read_bytes()).hexdigest()==h for n,h in required.items())
    index=base_dir/"model.safetensors.index.json"
    shards=set(json.loads(index.read_text())["weight_map"].values()) if index.exists() else {"model.safetensors"}
    assert shards and all((base_dir/n).is_file() and (base_dir/n).stat().st_size>0 for n in shards)
    tok=AutoTokenizer.from_pretrained(base_dir,local_files_only=True)
    tok.padding_side="left"; tok.pad_token="<|endoftext|>"
    cfg=AutoConfig.from_pretrained(base_dir,local_files_only=True)
    apply_inkling2_patches()
    attention=register_inkling2_relative_flex()
    print("loading pinned base and adapter",flush=True)
    base=Inkling2LoopForConditionalGeneration.from_pretrained(base_dir,config=cfg,dtype=torch.bfloat16,device_map={"":"cuda:0"},attn_implementation=attention,experts_implementation="grouped_mm",local_files_only=True)
    model=PeftModel.from_pretrained(base,str(ck),is_trainable=False).eval()
    metadata=dict(base=MODEL,revision=REV,adapter_sha256=SHA,device=torch.cuda.get_device_name(0),
        attention=attention,transformers=transformers.__version__,torch=torch.__version__,peft=peft.__version__,
        batch_size=batchsize,temperature=TEMP,top_p=1,max_tokens=LIMIT,constrained_final="generic RFC 8259 object syntax; no schema; Inkling thinking channel unrestricted by JSON",
        tokenizer_chat_template_sha256=hashlib.sha256(tok.chat_template.encode()).hexdigest(),
        sampling="independent identically seeded per-row Gumbel max over all legal token IDs, reset each request")
    assert sum(p.numel() for n,p in model.named_parameters() if '.lora_' in n)==7_716_864
    assert all(p.device.type=='cuda' for p in model.parameters())
    for path in [sd/'backend.json']:
        if path.exists() and json.loads(path.read_text())!=metadata: raise ValueError("resume backend identity mismatch")
        path.write_text(json.dumps(metadata,indent=2))
    names=("<|message_model|>","<|content_thinking|>","<|content_text|>","<|end_message|>","<|content_model_end_sampling|>")
    ids=tuple(tok.convert_tokens_to_ids(n) for n in names)
    assert len(set(ids))==5 and ids[-1]==model.generation_config.eos_token_id
    tj=json.loads((Path(base_dir)/'tokenizer.json').read_text())
    assert tj['model']['type']=='BPE' and tj['decoder']['type']=='ByteLevel'
    vocab=token_bytes(tj['model']['vocab'])
    assert len(vocab)==len(tj['model']['vocab']) and not any(i in vocab for i in ids)
    generation=GenerationConfig(do_sample=False,use_cache=True,max_new_tokens=LIMIT,eos_token_id=ids[-1],pad_token_id=tok.pad_token_id)
    def infer(arm,seed,chats):
        if arm not in ('base','tuned'): raise ValueError(arm)
        with (model.disable_adapter() if arm=='base' else contextlib.nullcontext()),torch.inference_mode():
            rendered=[tok.apply_chat_template(chat,tokenize=True,add_generation_prompt=True,return_dict=True)['input_ids'] for chat in chats]
            end=[]
            for j in range(0,len(chats),batchsize):
                rows=rendered[j:j+batchsize]
                batch=tok.pad({'input_ids':rows},padding=True,return_attention_mask=True,return_tensors="pt").to('cuda')
                assert all(len(t)+LIMIT<=cfg.text_config.max_position_embeddings for t in rows)
                print(f"generating {arm}/{seed} rows {j}..{j+len(rows)-1}; prompt tokens {[len(t) for t in rows]}",flush=True)
                sampler=Pick(seed,len(rows),vocab,ids)
                actual=model.generate(**batch,generation_config=generation,logits_processor=LogitsProcessorList([sampler]),logits_to_keep=1,disable_compile=True)
                completion=actual[:,batch.input_ids.shape[1]:].tolist()
                for i,(val,tokens) in enumerate(zip(sampler.values,completion,strict=True)):
                    finish='stop' if ids[-1] in tokens else 'length'
                    end.append(val.decode('utf-8',errors='replace'))
                    print(f"{arm}/{seed} row {j+i}: {finish}, {sampler.thinking_steps[i]} thinking, {sampler.visible_steps[i]} content tokens",flush=True)
                del actual,batch,sampler
        return end
    return infer
