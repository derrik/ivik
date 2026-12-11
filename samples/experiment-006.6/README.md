# Experiment 006.6: learned modular knowledge delivery at 4B

006.6 follows up 006.4 and 006.5 on a backbone that can reason from
text: Qwen3-4B-Instruct-2507, in bf16 on Weaver's GPU. The compiler is
a learned, per-document one. Each document is encoded once, by the
frozen backbone with rank-16 LoRA active only during encoding.
Documents are assembled at query time in any combination and read by
the unmodified backbone. It is compared with text delivery, exact
prefix caching, untrained modular assembly and a symbolic answer key.

**Result.** Held-out: 8 worlds, 480 questions per condition, unseen
names and templates. See `RESULTS.md`.
- **At 6 documents** (the training width) it is non-inferior to text:
  - accuracy +0.008 [−0.015, +0.029];
  - edit-following −0.013 [−0.035, +0.008].
- **At 24 documents** both are inconclusive:
  - accuracy −0.035 [−0.081, +0.002];
  - edit-following −0.056 [−0.094, −0.023].

  The second interval excludes zero.
- **Against prefix caching:**
  - 0.074× stored bytes;
  - 0.357× compile time;
  - equal time to first token;
  - on a no-repeat stream, 63× less storage and 3.4× faster to first
    tokens.

  The preregistered efficiency verdict is not claimed, because it also
  requires the 24-document result.
- **Eight-slot compression** failed.
- **One bug** was found by the independent replay, fixed and rerun.
  This is disclosed as deviation 1 in `PREREGISTRATION.md`.

| File | Contents |
| --- | --- |
| `PLAN.md` | Working plan, written before any model was run |
| `SELECTION.md` | Backbone screen: Qwen3-4B-2507, Qwen3.5-4B, Qwen3-8B, Qwen3-14B (CPU/GPU split), Gemma-4-E4B |
| `suite.py` | v2 suite: 10 workloads × 6 questions per world, disjoint train/dev/held-out name inventories and template families, answer key, symbolic control, counterfactual edits, `widen()` |
| `engine.py` | Backbone wrapper: header/doc/question layout, prefix encoding, per-document encoding, batched RoPE re-rotation and assembly, greedy generation |
| `interfaces.py` | Learned compilers: LoRA hooks, modular and compressed (8-slot) kinds, save/load |
| `train.py` | `pool` (text-teacher continuations and top-32 log-probs on train worlds) and `train` (distillation, whole-step OOM discard, `--widths`, `--init`, `--grad-docs`) |
| `evaluate.py` | All arms, counterfactuals, artifact accounting, world-cluster bootstrap contrasts |
| `replay.py` | Independent second path: rebuilds worlds, key and state from scratch, decodes with HF `generate()` |
| `costbench.py` | Miss/hit TTFT, decode ms/token and bytes by bundle size, plus the no-repeat stream |
| `analyze.py` | Preregistered criteria V1-V4, H1-H6, E1-E4 and verdicts |
| `screen.py` | Backbone screen harness |
| `scripts/leakage.py` | Leakage audit of the training pools against held-out/dev identifiers and templates |
| `scripts/heldout.sh`, `heldout.sha256` | The preregistered held-out pipeline and its frozen digests |
| `scripts/heldout-corrected.sh`, `heldout-corrected.sha256` | Deviation 1: corrected 24-document condition and replays |
| `PREREGISTRATION.md` | Design, criteria and digests, committed before held-out evaluation; deviation 1 appended before the corrected run |
| `DEVLOG.md` | Chronological development record, including bugs and fixes |
| `RESULTS.md` | Held-out results |
| `runs/` | `screen/`, `dev-baseline/`, `dev-learned/`, `dev-wide/`, `dev-wide-trained/`, `costbench/`, `heldout/` (as-run), `heldout-corrected/` |

**Not committed.** The compilers (`modular.pt`, `modular-wide.pt` and
`compressed.pt`, 47 MB each) and the training pools (`pool.pt`,
`pool-wide.pt`) live in `~/.local/share/ivik/exp0066/`. Their sha256
digests are in `scripts/heldout.sha256`.
