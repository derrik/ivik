# Deviations from the preregistration (005D evaluation)

1. **Evaluation driver path bug (fixed before any evaluation result was
   read).**

   **What happened.** The frozen `scripts/run-evaluation.sh` assigned
   `OUT=$2` before sourcing the 005E `environment.sh`, which exports
   `OUT=samples/experiment-005/005e`. The first launch (commit `a5790c8`,
   2026-12-05 08:48 local time) therefore:
   - wrote the 20 seeds, the 20 held-out studies and the measurements of
     three candidates on one world (`sqlite-bm25`, `dense-hash`,
     `dense-minilm`) as **untracked** files under the 005E directory;
   - overwrote no tracked 005E file (checked with `git status`).

   **What was done.**
   - The run was stopped within about 20 seconds.
   - The untracked files were deleted unread.
   - The driver now assigns `OUT` after sourcing `environment.sh`. Nothing
     else changed: no seed, candidate, budget, metric or analysis.
   - The evaluation was restarted from scratch.

   **Seeds.** They depend only on the preregistration commit `a5790c8`, so
   the restarted run uses the same 20 seeds. The seed list was visible in
   the aborted run's file listing; that gives no information about results.

2. **Presentation-only change to `scripts/tables.py` after the freeze**,
   made before any evaluation result was read. It adds the S3 mechanism,
   S5 v4-category and S7 resource tables. The metrics, estimands and
   bootstrap settings are all computed by `analyze.py`, which is unchanged
   since the freeze.
