# Step 2 smoke run (2026-12-13)

`smoke_neural.sh` ran an isolated instance (temporary data dir, port 8197)
with the real reader and the 006.7 C2 compiler on CPU. Raw output:
`smoke_neural.log`.

Checked:
- **Interruption.** The service was stopped with 1 compile job running and
  26 pending; after restart all 27 were `done`.
- **Compare mode** on 8 fictional questions.
- **Forgetting.** Deleting a memory removed its artifact; the next
  neural query did not deliver it; doctor found 0 orphaned artifacts.
- **GPU.** No process of ours on the GPU.

The log predates one verification fix. Q1's neural answer ("The provided
documents do not contain information about Marlo Venn's favourite
tea…") was verified `pass`. With the fix (new abstention phrasings, and
a `states_established_value` check on the queried key) the same answer
is `disagrees`. Unit tests cover these phrasings.

Single run; these answers are a demonstration, not an evaluation.
