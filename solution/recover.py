"""Recover XOR keys and trigger behaviour for the six Silent Witness cases.

Inputs: supplied masked counts + pre-mask records from simulate.py (instrumented
copies of the supplied circuits, ideal statevector simulation).
Every key bit is derived from a relation that must hold EXACTLY (in 100% of the
relevant shots) in both the supplied counts and the simulation; otherwise we abort.
Usage: python -I solution/recover.py [circuitN ...]
"""
import glob, json, re, sys
from collections import Counter
from pathlib import Path
import numpy as np
from qiskit import qasm3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from challenge_utils import load_cases, load_counts

def bits_lsb(word):            # displayed word -> array indexed by c[i]
    return np.array([int(ch) for ch in word[::-1]], dtype=np.int8)

def to_display(arr):           # array indexed by c[i] -> displayed word (c[n-1]..c[0])
    return ''.join(str(int(b)) for b in arr[::-1])

def static_trigger(cid):
    """Parse the QASM: the 13 `if (c == k)` blocks, the indicator qubit they flip,
    and the single-bit condition (bit, value) guarding all later injected blocks."""
    src = (ROOT / f'challenges/01_silent_witness/circuits/{cid}.qasm').read_text()
    ks = [int(k) for k in re.findall(r'if \(c == (\d+)\)', src)]
    flipped = set(re.findall(r'if \(c == \d+\) \{\s*x (q\[\d+\]);', src))
    single = Counter(re.findall(r'if \((!?)c\[(\d+)\]\)', src))
    # the guard bit is the most frequent single-bit condition (one per injected block)
    (neg, bit), uses = single.most_common(1)[0]
    early = re.findall(r'c\[(\d+)\] = measure', src)[:7]
    first_after = src.split(f'if (c == {max(ks)})')[1]
    trig_meas = re.search(r'c\[(\d+)\] = measure (q\[\d+\]);', first_after)
    return dict(ks=ks, flipped_qubit=sorted(flipped), guard_bit=int(bit),
                guard_value=0 if neg == '!' else 1, guard_uses=uses,
                early_bits=[int(b) for b in early],
                trigger_measure=(int(trig_meas.group(1)), trig_meas.group(2)))

def load_sim(cid):
    recs = []
    for f in sorted(glob.glob(str(ROOT / f'solution/sim/{cid}*.json'))):
        d = json.loads(Path(f).read_text()); recs += d['records']
    return recs

def require(cond, msg):
    if not cond:
        raise SystemExit('VALIDATION FAILED: ' + msg)

def analyse(cid, case):
    n = case['key_bits']
    st = static_trigger(cid)
    t, gv = st['guard_bit'], st['guard_value']
    require(st['trigger_measure'][0] == t, 'first measurement after c==k blocks is not the guard bit')
    require(st['ks'] == list(range(13)), 'unexpected c==k list')
    data = list(range(t)); aux = list(range(t + 1, n))
    require(len(aux) == len(data), 'data/aux sizes differ')
    pair = {t + 1 + k: t - 1 - k for k in range(t)}   # aux bit -> mirrored data bit

    # ---- supplied (masked) counts
    cnt = load_counts(ROOT / case['measurements'])
    O = np.array([bits_lsb(w) for w in cnt]); W = np.array(list(cnt.values()))
    # ---- simulated pre-mask records
    recs = load_sim(cid)
    S = np.array([bits_lsb(r['c']) for r in recs])
    E = np.array([int(r['e'], 2) for r in recs])     # early records c[6:0] as integer
    ns = len(S)

    # (1) trigger: in simulation the guard bit takes the body-running value iff c[6:0] < 13
    fired_sim = S[:, t] == gv
    require(np.all(fired_sim == (E < 13)), 'guard bit != [early c[6:0] < 13]')
    # (2) key[t]: the rarer observed value of c[t] is the fired one (sim fire rate ~13/128)
    obs_t1 = W[O[:, t] == 1].sum() / W.sum()
    rate_sim = fired_sim.mean()
    require(rate_sim < 0.25, 'simulated firing rate not rare')
    obs_fired_value = 1 if obs_t1 < 0.5 else 0
    key = np.zeros(n, dtype=np.int8)
    key[t] = obs_fired_value ^ gv
    fired_obs = O[:, t] == obs_fired_value
    # (3) key[aux]: untriggered shots have constant aux in both sim and observation
    for a in aux:
        sv = set(S[~fired_sim, a]); ov = set(O[~fired_obs, a])
        require(len(sv) == 1 and len(ov) == 1, f'aux c[{a}] not constant when idle')
        key[a] = ov.pop() ^ sv.pop()
    # (4) key[data]: when fired, aux copies its mirrored data bit (fixed polarity)
    for a, d in pair.items():
        sp = set(S[fired_sim, a] ^ S[fired_sim, d]); op = set(O[fired_obs, a] ^ O[fired_obs, d])
        require(len(sp) == 1 and len(op) == 1, f'c[{a}] vs c[{d}] relation not exact')
        key[d] = key[a] ^ op.pop() ^ sp.pop()
    # (5) consistency checks on the decoded supplied data
    D = O ^ key
    dec_fire_rate = W[D[:, t] == gv].sum() / W.sum()
    tv = 0.5 * np.abs(np.array([W[D[:, i] == 1].sum() / W.sum() for i in range(n)])
                      - S.mean(axis=0)).max()
    top_obs = Counter()
    for row, w in zip(D, W): top_obs[to_display(row[:t])] += w
    top_sim = Counter(to_display(r[:t]) for r in S)
    return dict(case=cid, key=to_display(key), n=n, static=st, trigger_bit=t,
                active_value=gv, sim_shots=int(ns), sim_fired=int(fired_sim.sum()),
                sim_fire_rate=float(rate_sim), decoded_fire_rate=float(dec_fire_rate),
                max_marginal_gap=float(tv),
                top_decoded=top_obs.most_common(3), top_sim=top_sim.most_common(3),
                fired_obs_shots=int(W[fired_obs].sum()))

if __name__ == '__main__':
    cases = load_cases(ROOT)
    ids = sys.argv[1:] or list(cases)
    out = {}
    for cid in ids:
        r = analyse(cid, cases[cid]); out[cid] = r
        print(json.dumps({k: v for k, v in r.items() if k != 'static'}, default=str))
        print('   static:', r['static'])
    (ROOT / 'solution' / 'recovered.json').write_text(json.dumps(out, indent=2, default=str))
