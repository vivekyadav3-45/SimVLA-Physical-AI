"""Optional local pretrained causal-LM LoRA research. Requires separately installed torch/transformers/peft.
No model download unless user explicitly supplies a local model directory already downloaded.
Candidate plans are never sent to the robot.
"""
import argparse,json,random
from pathlib import Path
from training320 import parse,save
def prompt(text):return 'Convert the factory command into a JSON task plan.\nCommand: '+text+'\nJSON:'
def train(model_path,data,output,epochs=2):
    import torch
    from transformers import AutoTokenizer,AutoModelForCausalLM
    from peft import LoraConfig,get_peft_model
    model_path=Path(model_path)
    if not model_path.is_dir():raise ValueError('Provide a local Hugging Face causal model directory')
    rows=[json.loads(x) for x in Path(data).read_text().splitlines()]
    # Hold out entire (parts,robots,cart) combinations, not wording variants.
    groups=sorted({(r['output']['parts'],r['output']['robots'],r['output']['cart']) for r in rows})
    if len(groups)<5:raise ValueError('Generate full language dataset first')
    held=set(groups[::5]);tr=[r for r in rows if (r['output']['parts'],r['output']['robots'],r['output']['cart']) not in held];te=[r for r in rows if (r['output']['parts'],r['output']['robots'],r['output']['cart']) in held]
    device='cuda' if torch.cuda.is_available() else 'cpu'
    tok=AutoTokenizer.from_pretrained(str(model_path),local_files_only=True,trust_remote_code=False)
    if tok.pad_token_id is None:tok.pad_token=tok.eos_token
    base=AutoModelForCausalLM.from_pretrained(str(model_path),local_files_only=True,trust_remote_code=False)
    model=get_peft_model(base,LoraConfig(r=8,lora_alpha=16,lora_dropout=.05,target_modules='all-linear',task_type='CAUSAL_LM')).to(device)
    opt=torch.optim.AdamW([p for p in model.parameters() if p.requires_grad],lr=2e-4)
    random.seed(42);torch.manual_seed(42);losses=[]
    for ep in range(epochs):
        model.train();random.shuffle(tr);total=0.
        for row in tr:
            a=tok(prompt(row['instruction']),add_special_tokens=True)['input_ids']
            b=tok(' '+json.dumps(row['output'],separators=(',',':')),add_special_tokens=False)['input_ids']+[tok.eos_token_id]
            ids=torch.tensor([a+b],device=device);labels=ids.clone();labels[:,:len(a)]=-100
            opt.zero_grad();loss=model(input_ids=ids,labels=labels).loss;loss.backward();torch.nn.utils.clip_grad_norm_(model.parameters(),1.);opt.step();total+=float(loss.detach())
        losses.append(total/len(tr));print('epoch',ep+1,'loss',losses[-1],flush=True)
    model.eval();valid=correct=0
    for row in te:
        ids=tok(prompt(row['instruction']),return_tensors='pt').to(device)
        with torch.no_grad():seq=model.generate(**ids,max_new_tokens=100,do_sample=False,pad_token_id=tok.pad_token_id)
        response=tok.decode(seq[0,ids['input_ids'].shape[1]:],skip_special_tokens=True).strip()
        try:obj=json.loads(response);valid+=int(isinstance(obj,dict));correct+=int(obj==parse(row['instruction']))
        except (ValueError,TypeError):pass
    out=Path(output);out.mkdir(parents=True,exist_ok=False);model.save_pretrained(str(out));tok.save_pretrained(str(out))
    result=dict(scope='synthetic constrained command JSON; no physical deployment',device=device,train=len(tr),test=len(te),losses=losses,valid_json_rate=valid/len(te),exact_match=correct/len(te));save(out/'evaluation.json',result);return result
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('model');p.add_argument('dataset');p.add_argument('output');p.add_argument('--epochs',type=int,default=2);a=p.parse_args();print(json.dumps(train(a.model,a.dataset,a.output,a.epochs),indent=2))
