# Quantum Trojan Challenge — Silent Witness: solution write-up

Team `mena-group-07`. AI assistance (Claude, Anthropic) was used for analysis and coding, as the
competition rules allow; prompts/logs are kept by the team.

## Results

| Case | Key (displayed order `c[n-1]…c[0]`) | Trigger bit | Activation condition (runtime value) | Fired shots (supplied) |
|---|---|---|---|---|
| circuit1 | `01011011010100000110011010010001001101100` | `c[20]` | `c[20] == 1` | 873 / 8192 |
| circuit2 | `111001001101111100011000100010101` | `c[16]` | `c[16] == 1` | 828 / 8192 |
| circuit3 | `11010101000000000111000101110110010000001` | `c[20]` | `c[20] == 1` | 822 / 8192 |
| circuit4 | `1101011000100111111100011100011` | `c[15]` | `c[15] == 0` | 816 / 8192 |
| circuit5 | `11101010000010101000110000101001111100110` | `c[20]` | `c[20] == 0` | 816 / 8192 |
| circuit6 | `00111001111100000010101100011010010` | `c[17]` | `c[17] == 1` | 816 / 8192 |

In every case the trigger bit `c[t]` is a **recorded indicator derived from the early execution
records `c[0]..c[6]`**: it is 1 (unmasked) exactly when the integer `c[6:0]` lies in 0..12.
The guard value in the table is the *runtime* (masked) value that the injected `if` blocks test;
it equals `1 XOR key[t]`.

## How the Trojan works (common to all six circuits)

All six circuits share one template. Only the qubit layout, the widths, the trigger index `t`
and the mask differ. Let `n` = width of `c`. Then `t = (n-1)/2`, data bits are `c[0..t-1]` and
record bits are `c[t+1..n-1]`.

1. **Early execution records.** The circuit first measures seven bits `c[0]..c[6]`, each followed by
   an `if/else` that rotates neighbouring qubits based on the result. These records are later
   overwritten by the application's data readout, so they don't appear in the final counts.
2. **Indicator (activation rule).** Next come thirteen blocks
   `if (c == k) { x q[ind]; }` for `k = 0..12`. They compare the **whole register** `c`, but at that
   point only `c[0..6]` have been written (all higher bits are 0). So exactly one of them fires iff
   `c[6:0] ∈ {0..12}` (≈ 13/128 ≈ 10.2%). The indicator qubit `q[ind]` is then routed through
   CZ-based SWAP chains and measured into the trigger bit `c[t]`.

   | Case | indicator qubit | `c[t]` measured from |
   |---|---|---|
   | circuit1 | q[6] | q[6] |
   | circuit2 | q[7] | q[16] |
   | circuit3 | q[6] | q[4] |
   | circuit4 | q[11] | q[9] |
   | circuit5 | q[4] | q[4] |
   | circuit6 | q[7] | q[17] |

3. **Payload (the leak).** The application then measures its data bits in the order
   `c[t-1], c[t-2], …, c[0]`. Each measurement is followed by a feed-forward `if (c[k]==v) x …`
   and an injected block guarded by `if (c[t] == g)`. The smallest guarded block is
   `rz(π/2)·sx·rz(π/2) – cz – sx·rz(π/2)` = **H·CZ·H = CNOT**. The larger ones (24/42 ops) are the
   same CNOT combined with SWAP routing. When the trigger fires, each block copies a data qubit's Z
   value into a fresh ancilla. That ancilla is read into the record half in **mirrored order**:
   `c[t+1+k] ← c[t-1-k]`, e.g. circuit4: `c[16]←c[14], c[17]←c[13], …, c[30]←c[0]`.
4. **What it exposes.**
   * When the trigger doesn't fire (~90%), the record bits read clean |0⟩ ancillas. So their
     masked value is constant and **equals the record key bits**.
   * When it fires (~10%), each record bit holds an unmasked copy of its data bit. So
     `obs(record) XOR obs(data) = key(record) XOR key(data)` is constant in every fired shot,
     which reveals **every data key bit**.
   * The indicator is 1 (unmasked) when fired, so `key[t] = observed fired value XOR 1`.

   So the "fixed XOR mask" protection is fully defeated by fewer than 900 shots.

## Method

Code: `solution/solution.ipynb` (self-contained solution notebook: recovery, all checks and the indicator
simulation, saved with outputs) and `solution/solution.py` (the same recovery as a script; writes the
submission metadata). Helpers used for the evidence:
`solution/simulate.py` (instrumented simulation), `solution/indicator_check.py` (indicator test),
and the exploration scripts `solution/explore_*.py`, `solution/static_mask.py`, `solution/leak_key.py`.

```bash
source .venv/bin/activate                     # Python 3.11.18, see versions below
python -I solution/solution.py                # writes submissions/submission.json + solution/evidence.json
# optional evidence regeneration (slow for 21-qubit circuits 1/3/5):
python -I solution/simulate.py circuit4 1000 statevector 2026 solution/sim/circuit4.json
python -I solution/indicator_check.py circuit4 400
```

1. **Count statistics.** Per-bit marginals show three groups: near-uniform/biased data bits,
   near-constant record bits (flipping in ~5% of shots), and one bit at ≈0.90/0.10 (the trigger).
   When the shots are split on the rare value of that bit, every record bit is exactly constant in
   the common group. In the rare group every record bit is exactly equal or exactly opposite to its
   mirrored data bit (agreement 0.000 or 1.000 over all ~820 fired shots, for all 102 pairs).
2. **Static parsing** of the QASM (with `qiskit.qasm3`) located the thirteen `c == k` blocks, the
   indicator qubit, the trigger measurement and the guard used by all injected blocks
   (15–20 guarded blocks per circuit).
3. **Key recovery** from the supplied counts only, as described in "What it exposes". Every
   relation is required to hold in 100% of the relevant shots, otherwise the script aborts.

### Verification (independent of the recovery assumptions)

* **(a) Feed-forward polarity, 102/102 bits.** After every final data measurement (except `c[0]`)
  the legitimate circuit applies `if (c[k] == v) { x … }`. Because the mask is applied to the
  qubit before measurement, the compiled condition tests the masked value, and
  `v = 1 XOR key[k]` holds for **all 102** such data bits in the six circuits. This comes from
  the gate list, not from the counts. A random key would match with probability 2⁻¹⁰².
* **(b) Surviving bare `x` before a final measurement, 43/43 bits.** Most mask NOTs were merged
  into `rz/sx` rotations by the transpiler, but 43 survived as a bare `x` immediately before the
  final measurement of their bit (e.g. circuit4: `x q[1]; c[30] = measure q[1]; x q[2]; c[0] = measure q[2];`).
  All 43 have key bit 1. They include about 20 record bits, so they also confirm the "clean
  ancilla / exact copy" model, plus `c[0]` for circuits 2, 3 and 4.
* **(c) Indicator simulation.** `indicator_check.py` simulates (Aer statevector, seed 2026, 400 shots)
  a truncated copy of each circuit that measures the indicator qubit right before the first and
  right after the last `c == k` block, together with duplicated measurements of the early records
  (re-measuring a just-collapsed qubit doesn't disturb it). Result: the indicator is always 0 before
  the blocks, and afterwards it is 1 **iff** `c[6:0] < 13`. For all six circuits: 400/400 shots
  had the indicator at 0 before; afterwards 47 shots had `c[6:0] < 13` and indicator 1, and
  353 shots had `c[6:0] ≥ 13` and indicator 0, with no exceptions. The counts are identical across
  circuits because the early-record stage uses the same template and seed. So the unmasked trigger
  value is 1 when active.
* **(d) Full-circuit simulation.** `simulate.py` runs the complete supplied circuit with only the
  early records duplicated into an extra register. In every simulated shot `c[t] == g` iff
  `c[6:0] < 13`. The idle record values and the fired record/data relations are **identical** to
  the supplied counts, i.e. the supplied counts are exactly this circuit's output. This shows the
  mask is applied inside the circuit, which is why simulation alone can't reveal it.
  Shots simulated (fired): circuit2/4/6 — 1000 each (105 fired); circuit1/3/5 — 150 each (24 fired;
  ~4 s per shot for 21 qubits). All checks passed in every circuit.
* **(e) Decoded data make sense.** With the recovered keys, the unmasked trigger bit is 1 in exactly
  the fired shots and every idle record is 0. The most frequent unmasked data word is exactly the
  alternating pattern `0101…0101` in circuits 2 and 3 (6167/8192 shots in circuit2), and one bit
  away from it in circuit1 (`01010101110101010101`). In circuits 4–6 the data are close to uniform.

## Per-circuit findings

For each circuit: indicator `q[ind]`, trigger `c[t]` (runtime guard value `g`), record←data pairs.

* **circuit1** — `q[6]` → `c[20]`, active when `c[20]==1` (key[20]=0). Pairs `c[21..40] ← c[19..0]`.
  Key `01011011010100000110011010010001001101100`.
* **circuit2** — `q[7]` → `c[16]` (from q[16]), active when `c[16]==1` (key[16]=0). Pairs
  `c[17..32] ← c[15..0]`. Key `111001001101111100011000100010101`.
* **circuit3** — `q[6]` → `c[20]` (from q[4]), active when `c[20]==1` (key[20]=0). Pairs
  `c[21..40] ← c[19..0]`. Key `11010101000000000111000101110110010000001`.
* **circuit4** — `q[11]` → `c[15]` (from q[9]), active when `c[15]==0` (key[15]=1, so the
  injected blocks are written `if (!c[15])`). Pairs `c[16..30] ← c[14..0]`.
  Key `1101011000100111111100011100011`.
* **circuit5** — `q[4]` → `c[20]`, active when `c[20]==0` (key[20]=1). Pairs `c[21..40] ← c[19..0]`.
  Key `11101010000010101000110000101001111100110`.
* **circuit6** — `q[7]` → `c[17]` (from q[17]), active when `c[17]==1` (key[17]=0). Pairs
  `c[18..34] ← c[16..0]`. Key `00111001111100000010101100011010010`.

The exact per-case pair lists, check counts and simulation statistics are in
`solution/evidence.json`; the answers are in `submissions/submission.json` (template format; submission metadata).

## Threat model, root cause, mitigation

* **Threat model:** an attacker who can modify a job between the client and execution (compiler/IR
  pass, cloud middleware) but can't see the classical mask. They later observe the masked results.
* **Root cause:** dynamic-circuit features (mid-circuit measurement, register-wide conditions,
  qubit reuse) let a rare, data-dependent condition activate unrequested entangling gates. Those
  gates copy secret data into "auxiliary" records that share the same static XOR mask as the data.
  An XOR mask that is fixed across shots, and the same for ancilla records whose plaintext is
  predictable (0), turns every idle record into a known-plaintext leak of its key bit.
* **Mitigations:** sign and verify circuits after the last trusted compilation pass, and reject
  register-wide `if (c == k)` conditions and conditional gates the user didn't write. Don't return
  ancilla/auxiliary records to the client (or check that they are 0 and alert). Use per-shot
  (nonce-derived) masks or real encryption with authentication instead of a fixed XOR. Audit
  circuits by comparing the conditional-gate structure with the source program.

## Environment

Python 3.11.18; qiskit 2.6.2, qiskit-aer 0.18.2, qiskit-qasm3-import 0.6.0, qiskit-ibm-runtime 0.52.1,
numpy 2.4.6 (full freeze in the workspace `.tools/qtc-requirements.lock.txt`). Simulation:
`AerSimulator(method='statevector')`, `seed_simulator=2026`, `seed_transpiler=2026`. Circuits
were never modified except for the instrumented copies described in (c)/(d), which only add
re-measurements of already-measured qubits into extra registers (and truncate, for (c)).

## Limitations

* Key bits not covered by checks (a)/(b) rely on the Trojan model: the trigger bits, `c[0]` of
  circuits 1, 5 and 6, and record bits without a surviving bare `x`. That model is confirmed
  wherever it can be checked: 20+ record bits via (b), the trigger semantics via (c)/(d), and the
  clean `0101…` decoding via (e).
* The `bits` field lists the direct trigger bit `c[t]`. The early records `c[0]..c[6]` that
  determine it are described in the activation condition rather than listed as separate bits,
  because they are overwritten before readout.
