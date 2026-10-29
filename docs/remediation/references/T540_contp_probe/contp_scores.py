"""Probe: run the ConTP head (upstream model/ConTP.py + the released ckpt + class embeddings) on saved ESM-2 mean embeddings.
usage: contp_scores.py <contp-src dir> <esm npz> <out tsv>.  Loads the ckpt with an allow-listed unpickler (no arbitrary code)."""
import sys, pickle, importlib.util, io, csv, numpy as np, torch, torch.nn.functional as F
src, npz, out = sys.argv[1:4]
spec = importlib.util.spec_from_file_location("contp_model", f"{src}/model/ConTP.py")
mod = importlib.util.module_from_spec(spec); spec.loader.exec_module(mod)
ALLOWED = {("collections", "OrderedDict"), ("collections", "defaultdict"), ("torch._utils", "_rebuild_tensor_v2"),
           ("torch", "FloatStorage"), ("typing", "Any"), ("builtins", "dict"), ("__builtin__", "dict")}
class Stub:  # omegaconf containers of the hyper-parameters: inert data
    def __init__(self, *a, **k): pass
    def __setstate__(self, s): self.state = s
class RestrictedUnpickler(pickle.Unpickler):
    def find_class(self, module, name):
        if (module, name) in ALLOWED: return super().find_class(module, name)
        if module.startswith("omegaconf."): return Stub
        raise pickle.UnpicklingError(f"refused global {module}.{name}")
class PickleShim:  # torch.load(pickle_module=...) wants Unpickler + load
    Unpickler = RestrictedUnpickler
    load = staticmethod(lambda f, **k: RestrictedUnpickler(f, **k).load())
    __name__ = "pickle"
def load_head(task):
    ck = torch.load(f"{src}/ckpt/lightning_logs/{task}/checkpoints/last.ckpt", map_location="cpu", weights_only=False, pickle_module=PickleShim)
    hp = {"hidden_dim": 640, "out_dim": 320, "esm_dim": 1280}
    m = mod.ConTP(hidden_dim=hp["hidden_dim"], out_dim=hp["out_dim"], esm_dim=hp["esm_dim"], dropout=0.0)
    sd = {k[len("model."):]: v for k, v in ck["state_dict"].items() if k.startswith("model.")}
    m.load_state_dict(sd, strict=True); m.eval()
    ce = torch.load(f"{src}/temp/inference_{task}/class_embeddings.pth", map_location="cpu", weights_only=True)
    sc = np.load(f"{src}/temp/inference_{task}/select_cluster.npy", allow_pickle=False)
    return m, ce, sc
z = np.load(npz, allow_pickle=False)
names = z["names"].tolist(); X = torch.from_numpy(z["emb"]).float()
sub_map = list(csv.DictReader(open(f"{src}/data/substrate_mapping.csv")))
tc_map = list(csv.DictReader(open(f"{src}/data/tc_mapping.csv")))
res = {}
for task in ("substrate", "tc"):
    m, ce, sc = load_head(task)
    with torch.no_grad():
        q = m(X)
        pred, dist = m.find_nearest_cluster(q, ce, return_dist=True)
    res[task] = (pred, dist, sc, ce.shape)
    print(task, "class_embeddings", tuple(ce.shape), "dist", tuple(dist.shape), "select_cluster", sc.shape)
pred_s, dist_s, _, _ = res["substrate"]
prob = torch.softmax(-dist_s, dim=1)
sp, si = torch.sort(prob, dim=1, descending=True)
pred_t, dist_t, sc_t, _ = res["tc"]
with open(out, "w") as f:
    w = csv.writer(f, delimiter="\t")
    w.writerow(["name", "sub_top1", "sub_top1_prob", "sub_top1_dist", "sub_min_dist", "n_labels_034", "labels_034", "tc_top1", "tc_top1_dist", "tc_top2", "tc_top2_dist", "tc_family3"])
    d_sorted, d_idx = torch.sort(dist_t, dim=1)
    for i, n in enumerate(names):
        k = int((sp[i] > 0.034).sum()) or 1
        labs = [sub_map[int(si[i, j])]["substrate"] for j in range(k)]
        t1 = tc_map[int(sc_t[int(d_idx[i, 0])])]["tcid"]; t2 = tc_map[int(sc_t[int(d_idx[i, 1])])]["tcid"]
        w.writerow([n, sub_map[int(si[i, 0])]["substrate"], f"{float(sp[i,0]):.5f}", f"{float(dist_s[i, int(si[i,0])]):.5f}", f"{float(dist_s[i].min()):.5f}",
                    k, ";".join(labs), t1, f"{float(d_sorted[i,0]):.5f}", t2, f"{float(d_sorted[i,1]):.5f}", ".".join(t1.split(".")[:3])])
print("wrote", len(names))
