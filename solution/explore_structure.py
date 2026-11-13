import sys
from pathlib import Path
from qiskit import qasm3
ROOT = Path(__file__).resolve().parents[1]
cid = sys.argv[1]
qc = qasm3.loads((ROOT/f'challenges/01_silent_witness/circuits/{cid}.qasm').read_text())
def cond_str(cond):
    tgt,val=cond
    if hasattr(tgt,'name') and tgt.__class__.__name__=='ClassicalRegister': return f'{tgt.name}=={val}'
    if hasattr(tgt,'op'): return str(tgt)
    return f'c[{qc.find_bit(tgt).index}]=={int(val)}'
out=[]
for inst in qc.data:
    op=inst.operation
    if op.name=='measure':
        out.append(f'M c[{qc.find_bit(inst.clbits[0]).index}]<-q{qc.find_bit(inst.qubits[0]).index}')
    elif op.name=='if_else':
        c=op.condition
        if hasattr(c,'type') or not isinstance(c,tuple):
            s=str(c)
        else: s=cond_str(c)
        body=op.blocks[0]; nb=len(body.data); names={}
        for i in body.data: names[i.operation.name]=names.get(i.operation.name,0)+1
        qs=sorted({qc.find_bit(q).index for q in inst.qubits})
        out.append(f'IF {s} [{nb} ops {names} on q{qs}]'+(' ELSE' if len(op.blocks)>1 else ''))
# compress
prev=None; rep=0
for o in out:
    if o==prev: rep+=1; continue
    if rep: print(f'   x{rep+1}')
    print(o); prev=o; rep=0
if rep: print(f'   x{rep+1}')
