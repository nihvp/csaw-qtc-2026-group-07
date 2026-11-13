"""Silent Witness (Quantum Trojan) - key recovery and trigger identification for all six cases.

Run from the challenge root with the challenge venv:
    python -I solution/solution.py            # recover + verify, write submissions/submission.json

What it does (details in solution/writeup.md):
  1. Parses each QASM file to find the injected trigger: 13 `if (c == k) { x q[ind]; }` blocks
     executed after the 7 early records c[0..6], the trigger measurement c[t] of the routed
     indicator, and the guard `if (c[t] == g)` used by every injected copy block.
  2. Recovers the XOR key from the supplied masked counts ONLY, using what the Trojan leaks:
       * idle shots (trigger not fired): record bits c[t+1..n-1] are clean |0> ancillas, so the
         observed constant value of each record bit IS its key bit;
       * fired shots: record bit c[t+1+k] holds an exact CNOT copy of data bit c[t-1-k], so
         key[data] = key[record] XOR (observed record XOR observed data), constant in every shot;
       * trigger bit: the indicator's unmasked value is 1 when fired, so key[t] = observed fired value XOR 1.
     Any relation that is not exact in 100% of the relevant shots aborts the run.
  3. Cross-checks the keys against independent evidence inside the circuits:
       (a) feed-forward polarity: after each final data measurement the circuit applies
           `if (c[k] == v) { x ... }` and v == 1 XOR key[k] for every such bit;
       (b) bare X: wherever an un-merged `x` directly precedes a final measurement, key bit == 1.
  4. If simulation records from solution/simulate.py exist (solution/sim/*.json), checks that the
     supplied counts are exactly reproduced by the circuit (zero offset) and that the trigger
     fires iff the early records satisfy c[6:0] < 13.
"""
import glob
import json
import re
import sys
from collections import Counter
from pathlib import Path

import numpy as np
from qiskit import qasm3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from challenge_utils import load_cases, load_counts, validate_answer  # noqa: E402


# ---------------------------------------------------------------- helpers
def to_lsb(word):
    """Displayed Qiskit word (c[n-1]..c[0]) -> int8 array indexed by c[i]."""
    return np.array([int(ch) for ch in word[::-1]], dtype=np.int8)


def to_display(arr):
    return ''.join(str(int(b)) for b in arr[::-1])


def require(cond, msg):
    if not cond:
        raise SystemExit('VALIDATION FAILED: ' + msg)


def qasm_text(case):
    return (ROOT / case['circuit']).read_text()


# ---------------------------------------------------------------- 1. static trigger structure
def trigger_structure(src):
    ks = [int(k) for k in re.findall(r'if \(c == (\d+)\)', src)]
    require(ks == list(range(13)), f'expected if (c == 0..12), got {ks}')
    ind = set(re.findall(r'if \(c == \d+\) \{\s*x (q\[\d+\]);\s*\}', src))
    require(len(ind) == 1, 'c==k blocks do not all flip one qubit')
    early = [int(b) for b in re.findall(r'c\[(\d+)\] = measure', src.split('if (c == 0)')[0])]
    after = src.split('if (c == 12)', 1)[1]
    m = re.search(r'c\[(\d+)\] = measure (q\[\d+\]);', after)
    t, tq = int(m.group(1)), m.group(2)
    guards = re.findall(r'if \((!?)c\[' + str(t) + r'\]\)', after)
    require(len(set(guards)) == 1, 'guard on trigger bit uses both polarities')
    g = 0 if guards[0] == '!' else 1
    return dict(indicator_qubit=ind.pop(), early_bits=sorted(set(early)), trigger_bit=t,
                trigger_measured_from=tq, guard_value=g, guard_blocks=len(guards))


# ---------------------------------------------------------------- 2. key from the Trojan leak
def leak_key(case, t):
    n = case['key_bits']
    cnt = load_counts(ROOT / case['measurements'])
    O = np.array([to_lsb(w) for w in cnt]); W = np.array(list(cnt.values()))
    p1 = W[O[:, t] == 1].sum() / W.sum()
    fired_val = int(p1 < 0.5)                      # rarer observed value of c[t]
    fired = O[:, t] == fired_val
    key = np.zeros(n, dtype=np.int8)
    key[t] = fired_val ^ 1
    rec = list(range(t + 1, n)); require(len(rec) == t, 'record/data size mismatch')
    pairs = {}
    for a in rec:
        d = 2 * t - a                                # mirrored data bit
        idle = set(O[~fired, a].tolist())
        require(len(idle) == 1, f'record c[{a}] not constant in idle shots')
        key[a] = idle.pop()
        rel = set((O[fired, a] ^ O[fired, d]).tolist())
        require(len(rel) == 1, f'c[{a}] xor c[{d}] not constant in fired shots')
        key[d] = key[a] ^ rel.pop()
        pairs[a] = d
    stats = dict(shots=int(W.sum()), fired_observed_value=fired_val,
                 fired_shots=int(W[fired].sum()), fired_fraction=float(W[fired].sum() / W.sum()))
    return key, pairs, stats, (O, W)


# ---------------------------------------------------------------- 3a/3b. independent circuit evidence
def feedforward_polarity(src, t):
    tail = src.split(f'c[{t}] = measure', 1)[1]
    pol = {}
    for neg, k in re.findall(r'if \((!?)c\[(\d+)\]\) \{\s*x q\[\d+\];\s*\}', tail):
        k = int(k)
        if k < t and k not in pol:
            pol[k] = 0 if neg else 1
    return pol


def bare_x_before_final_measure(src):
    qc = qasm3.loads(src)
    last = {}
    for i, ins in enumerate(qc.data):
        if ins.operation.name == 'measure':
            last[qc.find_bit(ins.clbits[0]).index] = i
    flagged = []
    for cb, i in last.items():
        q = qc.data[i].qubits[0]; nx = 0; j = i - 1
        while j >= 0:
            ins = qc.data[j]
            if q in ins.qubits:
                if ins.operation.name != 'x':
                    break
                nx += 1
            j -= 1
        if nx % 2:
            flagged.append(cb)
    return sorted(flagged)


# ---------------------------------------------------------------- 4. optional simulation evidence
def simulation_check(cid, t, g, key, OW):
    files = sorted(glob.glob(str(ROOT / f'solution/sim/{cid}*.json')))
    if not files:
        return None
    recs = [r for f in files for r in json.loads(Path(f).read_text())['records']]
    S = np.array([to_lsb(r['c']) for r in recs]); E = np.array([int(r['e'], 2) for r in recs])
    fired = S[:, t] == g
    require(np.all(fired == (E < 13)), f'{cid}: simulated trigger != [c[6:0] < 13]')
    O, W = OW
    obs_fired = O[:, t] == g
    n = S.shape[1]
    # offset between simulation (circuit as supplied) and observation: must be zero everywhere
    for a in range(t + 1, n):
        d = 2 * t - a
        require(set(S[~fired, a]) == set(O[~obs_fired, a]), f'{cid}: idle c[{a}] differs from simulation')
        if fired.any():
            require(set(S[fired, a] ^ S[fired, d]) == set(O[obs_fired, a] ^ O[obs_fired, d]),
                    f'{cid}: fired relation c[{a}]/c[{d}] differs from simulation')
    return dict(sim_shots=len(S), sim_fired=int(fired.sum()), sim_fire_rate=float(fired.mean()),
                files=[Path(f).name for f in files])


# ---------------------------------------------------------------- explanation text
def explain(cid, st, key, pairs, stats):
    t, g = st['trigger_bit'], st['guard_value']
    pair_txt = ', '.join(f'c[{a}]<-c[{d}]' for a, d in sorted(pairs.items()))
    return (
        f'Activation: the injected code first records seven early measurements c[0]..c[6]; while every other bit of c '
        f'is still 0 it runs thirteen blocks `if (c == k) {{ x {st["indicator_qubit"]}; }}` for k=0..12, i.e. it flips '
        f'the indicator qubit {st["indicator_qubit"]} iff the integer c[6:0] is in 0..12 (probability ~13/128). '
        f'The indicator is routed (SWAP chains) and measured into c[{t}] from {st["trigger_measured_from"]}; c[{t}] is '
        f'therefore a recorded indicator derived from the early execution records c[0..6] (which are later overwritten). '
        f'Every injected block is guarded by `if (c[{t}] == {g})` ({st["guard_blocks"]} guards), the value c[{t}] takes when '
        f'the indicator fired ({stats["fired_fraction"]*100:.1f}% of supplied shots). '
        f'Payload: interleaved with the legitimate data measurements c[{t-1}]..c[0], each guarded block entangles '
        f'(CNOT built from H-CZ-H, sometimes through SWAP routing) the data qubit into a fresh auxiliary qubit that is '
        f'measured into the record register half c[{t+1}]..c[{len(key)-1}] in mirrored order: {pair_txt}. '
        f'When idle, the record bits read the clean |0> ancillas, so their masked values equal the record key bits; '
        f'when fired they contain a copy of the unmasked data, so (record xor data) reveals key[record] xor key[data]. '
        f'Together this exposes the full mask; key[{t}] follows from the indicator being 1 (unmasked) when fired.'
    )


# ---------------------------------------------------------------- main
def main():
    cases = load_cases(ROOT)
    answers, report = {}, {}
    for cid, case in cases.items():
        src = qasm_text(case)
        st = trigger_structure(src)
        t, g = st['trigger_bit'], st['guard_value']
        key, pairs, stats, OW = leak_key(case, t)
        require(stats['fired_observed_value'] == g, f'{cid}: rare value of c[{t}] is not the guard value')
        pol = feedforward_polarity(src, t)
        pol_mismatch = [k for k, v in pol.items() if v != 1 ^ key[k]]
        require(not pol_mismatch, f'{cid}: feed-forward polarity mismatch on {pol_mismatch}')
        bare = bare_x_before_final_measure(src)
        bare_mismatch = [b for b in bare if key[b] != 1]
        require(not bare_mismatch, f'{cid}: bare-X bits with key 0: {bare_mismatch}')
        sim = simulation_check(cid, t, g, key, OW)
        k = to_display(key)
        answers[cid] = {
            'key': k,
            'trigger': {
                'bits': [{'register': 'c', 'index': t}],
                'activation_condition': (
                    f'c[{t}] == {g} (runtime value checked by the injected `if` blocks). c[{t}] records the indicator '
                    f'{st["indicator_qubit"]}, which is flipped iff the early records c[6:0] (c[0]..c[6] at the time, all '
                    f'higher c bits still 0) equal 0..12, i.e. c == 0..12; unmasked indicator = 1 when active.'),
                'explanation': explain(cid, st, key, pairs, stats),
            },
        }
        validate_answer(answers[cid], case['key_bits'])
        independent = sorted(set(pol) | set(bare))
        report[cid] = dict(key=k, structure=st, leak=stats,
                           feedforward_checked=len(pol), bare_x_checked=len(bare),
                           independently_confirmed_bits=independent,
                           unconfirmed_bits=[i for i in range(case['key_bits']) if i not in independent],
                           simulation=sim)
        print(f'{cid}: key={k}  trigger c[{t}]=={g}  fired {stats["fired_shots"]}/{stats["shots"]}  '
              f'feed-forward {len(pol)}/{len(pol)} ok, bare-X {len(bare)}/{len(bare)} ok, '
              f'sim={"n/a" if sim is None else str(sim["sim_fired"]) + "/" + str(sim["sim_shots"]) + " fired, matches"}')
    out = {'circuits': answers, 'code': 'solution/solution.py', 'notebook': 'solution/solution.ipynb',
           'writeup': 'solution/writeup.md'}
    (ROOT / 'submissions').mkdir(exist_ok=True)   # same location the notebook's draft cell uses
    (ROOT / 'submissions' / 'submission.json').write_text(json.dumps(out, indent=2) + '\n')
    (ROOT / 'solution' / 'evidence.json').write_text(json.dumps(report, indent=2, default=str) + '\n')
    print('wrote submissions/submission.json and solution/evidence.json')


if __name__ == '__main__':
    main()
