"""Simulate an instrumented copy of a case circuit and save pre-mask records.

Instrumentation (does not change the circuit's behaviour): a new register `e` (7 bits)
receives a duplicate Z-measurement right after each of the first seven measurements
into c[0..6]. Re-measuring a qubit that was just collapsed in the Z basis returns the
same value and leaves the state unchanged, so `e` preserves the early execution records
that the original circuit later overwrites.
Usage: python -I simulate.py circuitN SHOTS METHOD SEED OUT.json
"""
import json, re, sys, time
from pathlib import Path
from qiskit import qasm3, transpile
from qiskit_aer import AerSimulator

ROOT = Path(__file__).resolve().parents[1]

def instrumented_qasm(cid):
    src = (ROOT / f'challenges/01_silent_witness/circuits/{cid}.qasm').read_text()
    lines = src.splitlines(); out = []; seen = 0
    for ln in lines:
        out.append(ln)
        if ln.startswith('bit[') and ' c;' in ln:
            out.append('bit[7] e;')
        m = re.fullmatch(r'c\[(\d+)\] = measure (q\[\d+\]);', ln.strip())
        if m and seen < 7 and int(m.group(1)) == seen:
            out.append(f'e[{seen}] = measure {m.group(2)};'); seen += 1
    assert seen == 7, seen
    return '\n'.join(out) + '\n'

def run(cid, shots, method, seed):
    qc = qasm3.loads(instrumented_qasm(cid))
    sim = AerSimulator(method=method, max_parallel_threads=1)
    tqc = transpile(qc, sim, seed_transpiler=2026)
    t = time.time()
    mem = sim.run(tqc, shots=shots, seed_simulator=seed, memory=True).result().get_memory()
    # memory words are 'e c' (registers separated by space, last-declared first)
    names = [r.name for r in qc.cregs]
    recs = []
    for w in mem:
        parts = dict(zip(reversed(names), w.split()))
        recs.append({'c': parts['c'], 'e': parts['e']})
    return recs, time.time() - t

if __name__ == '__main__':
    cid, shots, method, seed, out = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5]
    recs, dt = run(cid, shots, method, seed)
    Path(out).write_text(json.dumps({'case': cid, 'shots': shots, 'method': method, 'seed': seed, 'seconds': dt, 'records': recs}))
    print(cid, method, shots, f'{dt:.1f}s')
