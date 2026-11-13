"""Check the indicator: truncated, instrumented copy of the circuit up to the end of the
13 `if (c == k)` blocks. f[0] = indicator qubit measured just before the first block,
f[1] = just after the last block, e = early records c[6:0] (duplicated measurements).
Usage: python -I indicator_check.py circuitN SHOTS"""
import re, sys
from collections import Counter
from pathlib import Path
from qiskit import qasm3, transpile
from qiskit_aer import AerSimulator
sys.path.insert(0, str(Path(__file__).resolve().parent))
from simulate import instrumented_qasm

cid, shots = sys.argv[1], int(sys.argv[2])
src = instrumented_qasm(cid)
ind = re.search(r'if \(c == 0\) \{\s*x (q\[\d+\]);', src).group(1)
head, rest = src.split('if (c == 0)', 1)
blocks = 'if (c == 0)' + rest.split('if (c == 12)', 1)[0]
last = 'if (c == 12)' + rest.split('if (c == 12)', 1)[1].split('}', 1)[0] + '}\n'
prog = head.replace('bit[7] e;', 'bit[7] e;\nbit[2] f;') + f'f[0] = measure {ind};\n' + blocks + last + f'f[1] = measure {ind};\n'
qc = qasm3.loads(prog)
sim = AerSimulator(method='statevector', max_parallel_threads=1)
mem = sim.run(transpile(qc, sim, seed_transpiler=2026), shots=shots, seed_simulator=2026, memory=True).result().get_memory()
names = [r.name for r in qc.cregs]
stats = Counter()
for w in mem:
    p = dict(zip(reversed(names), w.split()))
    e = int(p['e'], 2); f0, f1 = p['f'][1], p['f'][0]
    stats[(f0, f1, e < 13)] += 1
print(cid, 'indicator', ind, '(f_before, f_after, early<13): count ->', dict(stats))
