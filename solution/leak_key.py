"""Key recovery from the Trojan leak, using ONLY the supplied counts.
Model (to be justified separately): unmasked idle records are 0; when the trigger fires the
record bit c[t+1+k] receives an exact copy (CNOT) of data bit c[t-1-k]; the indicator's
unmasked value is 1 when it fires (it is set by X gates under c[6:0] in 0..12)."""
import re, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from challenge_utils import load_cases, load_counts
TRIG = {'circuit1':20,'circuit2':16,'circuit3':20,'circuit4':15,'circuit5':20,'circuit6':17}

def leak_key(cid, case):
    n = case['key_bits']; t = TRIG[cid]
    cnt = load_counts(ROOT / case['measurements'])
    O = np.array([[int(ch) for ch in w[::-1]] for w in cnt], dtype=np.int8); W = np.array(list(cnt.values()))
    rare = int(W[O[:, t] == 1].sum() < W.sum() / 2)
    fired = O[:, t] == rare
    key = np.zeros(n, dtype=np.int8); key[t] = rare ^ 1
    for a in range(t + 1, n):
        v = set(O[~fired, a]); assert len(v) == 1, (cid, a); key[a] = v.pop()
        d = 2 * t - a
        r = set(O[fired, a] ^ O[fired, d]); assert len(r) == 1, (cid, a, d); key[d] = key[a] ^ r.pop()
    return key

def feedforward_polarity(cid, t):
    """For each data bit k: polarity v of the first `if (c[k]==v) { x q[..]; }` after the
    trigger measurement (single-X feed-forward that follows the final data measurement)."""
    src = (ROOT / f'challenges/01_silent_witness/circuits/{cid}.qasm').read_text()
    tail = src.split(f'c[{t}] = measure', 1)[1]
    pol = {}
    for neg, k in re.findall(r'if \((!?)c\[(\d+)\]\) \{\s*x q\[\d+\];\s*\}', tail):
        k = int(k)
        if k < t and k not in pol: pol[k] = 0 if neg else 1
    return pol

if __name__ == '__main__':
    C = load_cases(ROOT)
    for cid, case in C.items():
        key = leak_key(cid, case); t = TRIG[cid]
        pol = feedforward_polarity(cid, t)
        agree = [k for k in pol if pol[k] == 1 ^ key[k]]
        print(cid, ''.join(map(str, key[::-1])))
        print(f'   feed-forward polarity == 1^key on {len(agree)}/{len(pol)} data bits; missing: {sorted(set(range(t))-set(pol))}',
              'mismatch:', sorted(k for k in pol if pol[k] != 1 ^ key[k]))
