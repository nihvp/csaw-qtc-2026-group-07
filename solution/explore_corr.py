import sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from challenge_utils import load_cases, load_counts
C = load_cases(ROOT)
TRIG = {'circuit1':(20,'1'),'circuit2':(16,'1'),'circuit3':(20,'1'),'circuit4':(15,'0'),'circuit5':(20,'0'),'circuit6':(17,'1')}
for cid, case in C.items():
    cnt = load_counts(ROOT / case['measurements']); n = case['key_bits']; t, rare = TRIG[cid]
    rows=[];wts=[]
    for w,v in cnt.items():
        rows.append([int(w[n-1-i]) for i in range(n)]); wts.append(v)
    B=np.array(rows); W=np.array(wts)
    sel = B[:,t]==int(rare)
    Bs, Ws = B[sel], W[sel]; N=Ws.sum()
    print(cid, 'rare shots', N)
    for i in range(t+1, n):
        agree = np.array([(Ws*(Bs[:,i]==Bs[:,j])).sum()/N for j in range(n) if j!=i])
        js=[j for j in range(n) if j!=i]
        k=np.argmax(np.abs(agree-0.5)); 
        print(f'  c[{i}] best partner c[{js[k]}] agree={agree[k]:.3f}', end=';')
    print()
