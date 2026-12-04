# Deviation: size-10 scaling run aborted by a worker timeout (attempt 1)

**What happened.**
- The evaluation driver (`scripts/run-evaluation.sh`) completed the
  primary 20-world evaluation. Its diagnostics, gates and tables finished at
  05:13:36Z.
- It then started `config-005a-size10.json` (5 fresh worlds). At 05:15:34Z,
  during the first world, `run-retrieval` raised
  `WorkerError: candidate worker timed out` in `worker.ingest`. The
  traceback is in `attempt1-run-evaluation.out`. `run-retrieval` does not
  catch a worker error, so the whole run aborted with no report, and
  `set -e` stopped the driver.
- No results of that attempt were read. Its incomplete home is kept at
  `~/.local/share/ivik/exp005a-eval/failed-attempt1-scaling-size10` and
  is not archived.

**Diagnosis.** `CandidateProcess` has a fixed 30 s timeout per worker call.
Measured afterwards on a quiet machine (development seed 1):

| Size | In-process ingest | In the sandboxed worker |
|---|---|---|
| 10 | 13.4 s | 17.3 s |
| 20 | 19.8 s | 24.9 s |

Both worker times are for dense-qwen3-0.6b, the slowest retriever. They
are below the limit. At 05:13–05:15Z, however, I was running the
primary-report analysis (`scripts/analyze.py`, rebuilding 20 worlds)
concurrently on the same CPU. That contention is the most likely cause of
the timeout. bge-small and MiniLM ingest in about 1–2 s and cannot have
timed out.

**Action.**
- No code or configuration changed.
- The three scaling configurations (size 10, size 20, mutations 12) and the
  resource measurement were rerun in full, on new fresh worlds, with no
  other work running (`RUNS=` in the driver).
- The primary evaluation was unaffected. It had finished before the
  failure, and its report and diagnostics are complete.

**Residual risk.**
- Size 20 leaves only about 5 s of headroom for Qwen3 ingest in the worker.
- Latency figures in the primary run may include small perturbations from
  brief 005B harness development runs during it (04:59–05:04Z,
  stdlib-only, a few seconds each).

## Attempt 2: size 20 timed out again; Qwen3 excluded at size 20

- **The rerun.** Started at 05:19:24Z. Size 10 finished with all 27
  retrievers (report, diagnostics, gates and tables at 05:24:45Z).
- **Size 20 timed out.** At 05:25:49Z, during world 1, the size-20 run
  raised the same `WorkerError` in `worker.ingest`
  (`attempt2-run-evaluation.out`).
- **I was not running anything.** This time I was only polling the log.
- **The machine was not quiet.** It was running two `llama-server`
  processes (Workbench; one serves Anvil), an `rsync`, and other user
  services, with a load average of about 10 on 16 threads. These are the
  user's workloads and were not stopped.
- **Which retriever.** The traceback does not name the candidate. It failed
  about 64 s into world 1, which is consistent with the sixth candidate,
  dense-qwen3-0.6b. Qwen3 (and hybrid-qwen3, which ingests the same
  embeddings) is the only retriever whose ingest approaches 30 s; the next
  slowest, bge-small, takes about 1 s at size 20.
- **Conclusion.** With 24.9 s of quiet in-worker ingest against a fixed 30 s
  limit, Qwen3 at size 20 cannot run reliably on this shared machine.
  Raising the limit would change `ivik/runner/process.py`, and with it every
  frozen source hash.

**Action (deviation from PLAN.md).**
- The size-20 scaling configuration is re-frozen as
  `config-005a-size20-noqwen.json`. It holds the same settings and source
  hashes with 25 retrievers: dense-qwen3-0.6b and hybrid-qwen3-0.6b are
  removed. `config-005a-size20.json` stays archived, unused.
- Size 10 and mutations-12 (size 5) keep all 27 retrievers.
- The two Qwen3 retrievers are reported as "skipped at size 20: ingest
  exceeds the worker's 30 s timeout under shared load", not dropped
  silently.
- The resource measurement (`scripts/resources.py`) runs in-process with no
  timeout, so it still measures Qwen3's RAM and ingest time at size 20.
- The incomplete home is kept at
  `~/.local/share/ivik/exp005a-eval/failed-attempt2-scaling-size20` and is
  not archived; no result of it was read.
