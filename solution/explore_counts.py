import sys, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]; sys.path.insert(0, str(ROOT))
from challenge_utils import load_cases, load_counts
C = load_cases(ROOT)
for cid, case in C.items():
    cnt = load_counts(ROOT / case['measurements']); n = case['key_bits']; N = sum(cnt.values())
    # p1[i] = fraction of shots with c[i]==1 (c[i] is char at position n-1-i)
    p1 = [sum(v for w, v in cnt.items() if w[n-1-i] == '1') / N for i in range(n)]
    print(cid, 'distinct', len(cnt), 'max freq', max(cnt.values()))
    print('  ' + ' '.join(f'{i}:{p:.2f}' for i, p in enumerate(p1)))
