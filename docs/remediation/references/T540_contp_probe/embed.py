"""Probe: ESM-2 650M mean embeddings (upstream ConTP's ESMWrapper.forward recipe) of a FASTA, to an .npz, resumable.
usage: embed.py <fasta> <out.npz> <device cpu|mps> <threads> [max_proteins]   (env MAXLEN, default 1022: the longest protein embedded)
Run with the python of an environment that has torch and fair-esm (the probe used funsuite-deeploc2 read only, with `-I`); ESM-2 650M must already be in the
torch hub cache (fair-esm would download it otherwise: this is a probe, a build never lets that happen)."""
import sys, time, numpy as np, torch, esm
fasta, out, device, threads = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
limit = int(sys.argv[5]) if len(sys.argv) > 5 else None
torch.set_num_threads(threads)
names, seqs = [], []
for line in open(fasta):
    if line.startswith(">"):
        names.append(line[1:].strip()); seqs.append("")
    else:
        seqs[-1] += line.strip()
order = sorted(range(len(seqs)), key=lambda i: len(seqs[i]))
import os
order = [i for i in order if len(seqs[i]) <= int(os.environ.get("MAXLEN", "1022"))]
if limit: order = order[:limit]
model, alphabet = esm.pretrained.load_model_and_alphabet("esm2_t33_650M_UR50D")
model.eval().to(device)
bc = alphabet.get_batch_converter()
done = {}
try:
    z = np.load(out, allow_pickle=False)
    done = dict(zip(z["names"].tolist(), z["emb"]))
    print("resuming with", len(done))
except FileNotFoundError:
    pass
todo = [i for i in order if names[i] not in done]
t0 = time.time(); ntok = 0
BUDGET = 6000  # tokens per batch
i = 0; since_save = 0
while i < len(todo):
    batch = [todo[i]]
    j = i + 1
    while j < len(todo) and (len(batch) + 1) * (len(seqs[todo[j]]) + 2) <= BUDGET:
        batch.append(todo[j]); j += 1
    data = [(names[k], seqs[k]) for k in batch]
    _, _, toks = bc(data)
    with torch.no_grad():
        res = model(toks.to(device), repr_layers=[33], return_contacts=False)
    rep = res["representations"][33]
    for b, k in enumerate(batch):
        done[names[k]] = rep[b, 1:len(seqs[k]) + 1].mean(0).float().cpu().numpy()
        ntok += len(seqs[k])
    i = j; since_save += len(batch)
    if since_save >= 100 or i >= len(todo):
        ks = list(done)
        np.savez(out, names=np.array(ks), emb=np.stack([done[k] for k in ks]))
        since_save = 0
        print(f"{len(done)} done, {ntok} aa, {time.time()-t0:.0f}s, {ntok/(time.time()-t0):.0f} aa/s", flush=True)
print("finished", len(done))
