import sys
from collections import Counter
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from challenge_utils import load_cases, load_counts
C = load_cases(ROOT)
TRIG = {'circuit1':20,'circuit2':16,'circuit3':20,'circuit4':15,'circuit5':20,'circuit6':17}
for cid, case in C.items():
    cnt = load_counts(ROOT / case['measurements']); n = case['key_bits']; t = TRIG[cid]
    bit = lambda w,i: w[n-1-i]
    for tv in '01':
        sub = {w:v for w,v in cnt.items() if bit(w,t)==tv}; N = sum(sub.values())
        p1 = [sum(v for w,v in sub.items() if bit(w,i)=='1')/N for i in range(n)]
        print(f'{cid} obs c[{t}]={tv} shots={N} distinct={len(sub)}')
        print('   ' + ''.join('1' if p>0.99 else '0' if p<0.01 else '?' for p in reversed(p1)), ' '.join(f'{i}:{p1[i]:.2f}' for i in range(n) if 0.01<=p1[i]<=0.99)[:600])
        top = Counter({w[:n-t]:0 for w in sub})
        lo = Counter()
        for w,v in sub.items(): lo[w[n-t:]]+=v
        print('   top low-words:', lo.most_common(4))
