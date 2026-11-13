"""Static key extraction: for the FINAL write of each c[i], count the X gates applied to
that qubit immediately before the measurement (no other operation on that qubit in between).
Odd count -> key bit 1. Also reports every final measurement's preceding ops for audit."""
import sys
from pathlib import Path
from qiskit import qasm3
ROOT = Path(__file__).resolve().parents[1]

def mask_from_circuit(cid):
    qc = qasm3.loads((ROOT / f'challenges/01_silent_witness/circuits/{cid}.qasm').read_text())
    data = qc.data
    last = {}
    for idx, inst in enumerate(data):
        if inst.operation.name == 'measure':
            last[qc.find_bit(inst.clbits[0]).index] = idx
    n = qc.num_clbits
    key = [0] * n; detail = {}
    for cb in range(n):
        idx = last[cb]; q = data[idx].qubits[0]; nx = 0; j = idx - 1; before = None
        while j >= 0:
            ins = data[j]
            if q in ins.qubits:
                if ins.operation.name == 'x':
                    nx += 1
                else:
                    before = ins.operation.name; break
            j -= 1
        key[cb] = nx % 2
        detail[cb] = (qc.find_bit(q).index, nx, before)
    return ''.join(str(b) for b in reversed(key)), detail, sorted(last.values())

if __name__ == '__main__':
    for cid in sys.argv[1:]:
        k, det, _ = mask_from_circuit(cid)
        print(cid, k)
        print('   ', {cb: det[cb] for cb in sorted(det)})
