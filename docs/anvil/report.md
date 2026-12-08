# Anvil report: IVIK Experiment 006: Mutable Neural Memory

**Project:** p47bbd65 · **Status:** succeeded · **anvil/p47bbd65:** `d1b0b7f7ac70`

all tasks verified and final acceptance passed

**Intent:** # IVIK — Experiment 006: Neural Memory

Investigate whether mutable neural memory can provide a more effective knowledge mechanism than IVIK's existing external retrieval and acquired-knowledge architectures.

Revisit the research that originally inspired IVIK, particularly mutable inference-time memory and knowledge injection without conventional model retraining. Explore practical implementations suitable for our local hardware.

Compare neural memory against our strongest raw retrieval and comprehended-knowledge baselines. Investigate factual recall, compositional reasoning, knowledge updates, deletion, interference, abstention, latency, memory consumption and computational cost.

Determine whether neural memory is best understood as an alternative knowledge representation, a complementary mechanism, or an unsuitable architecture for IVIK's objectives.

Use our established scientific methodology, preserving reproducibility, independent evaluation, candidate isolation and architectural neutrality. Prioritize local experimentation on Weaver and keep the research bounded.

Design, implement and verify the appropriate experimental infrastructure. Execute feasible experiments and document findings, limitations and recommended next steps.

The objective is discovery, not proving that neural memory works.

Please review ./docs/preprints202611.3172.v1.pdf for more context / inspiration

**Extends existing code** from `d3b0c8a198bd`: its tests that passed then (in tests/anvil/p191463e, tests/anvil/p60ae0f0, tests/anvil/p748f559, tests/anvil/p8a4d7aa, tests/anvil/p9c873ad, tests/anvil/p9d31901, tests/anvil/pa1bf509, tests/anvil/pc869b43, tests/public, tests/unit) were required to keep passing. Changes to existing tests are listed under Issues.

Run it: `python3 ivik.py ...` — see `docs/anvil/spec.md` for usage.

Anvil fast-forwards `main` to this branch as the project finishes. If it could not (for example, `main` had new commits), `anvil status` says why; then merge it yourself: `git merge anvil/p47bbd65`.

## Tasks

| Task | Title | State | Implementation attempts |
|---|---|---|---|
| T1 | Freeze the experiment protocol | verified | 1 |
| T2 | Build and verify the CPU comparison | verified | 6 |
| T3 | Add the Weaver comparison and publish the pilot | verified | 1 |

## Final acceptance (verdict: pass)

| Criterion | Status | Checks | Failed | Text |
|---|---|---|---|---|
| AC1 | satisfied | 3 | 0 | In a fresh IVIK_HOME, freeze-retrieval --neural-memory twice exits 0 with identical FROZEN lines whose digest matches the written config bytes. The file declares the cpu profile and has no evaluation seeds. The same freeze in another IVIK_HOME produces the same digest and a path rooted there. |
| AC2 | satisfied | 4 | 0 | Given run-retrieval --neural-memory --seeds 1,2 in an empty IVIK_HOME on a supported host, exit 0 prints development, profile=cpu, WORLD 1 then WORLD 2 and five ARM lines in the specified order. Every arm has the same nonempty set of probe IDs and positive denominators for recall, composition, update, deletion, interference and abstention. |
| AC3 | satisfied | 1 | 0 | For a one-world CPU run, recorded probes cover the historical and current target and a fixed unrelated probe set at all three phases. Evaluator expectations for the current target are explicit abstention, new value, explicit abstention. On both neural arms the trace shows one initial fit/build, one incremental write and one incremental delete with zero gradient steps, and unchanged encoder fingerprints. A stale or unrelated value after deletion scores as failure. |
| AC4 | satisfied | 1 | 0 | Run with the same one-world development seed under two empty IVIK_HOME roots. The stored seed, corpus and probe hashes, candidate outputs, scored outcomes and paired point estimates reproduce. The report exposes raw numerators and denominators and separate build, write, delete and query timing, CPU time, peak worker RSS and serialized state size per arm. |
| AC5 | satisfied | 3 | 0 | After freezing a cpu config, run-retrieval --neural-memory --config DIGEST --fresh-worlds 1 reports protocol=frozen and records held-out families and one seed from the defined range. Change the stored file bytes under the original digest and rerun. The second invocation exits 2 with 'error: invalid neural memory config: <digest>' and empty stdout. |
| AC6 | satisfied | 1 | 0 | With no reachable local endpoint or no installed pinned BGE artifact, freeze-retrieval --neural-memory --profile weaver exits 2, prints only 'error: weaver profile unavailable' on stderr and leaves an empty IVIK_HOME without a config or run. |
| AC7 | satisfied | 1 | 0 | With Weaver prerequisites available, a --profile weaver development run prints profile=weaver and appends raw-bge and connected-local-llm ARM lines. Its report records BGE and local model identities, shared local reader and budget, paired probe outcomes, and the associated embedding, extraction and reader costs. It records zero paid calls and retains a replayable reply cache. |

_Passing means the candidate behaved as the listed tests check, for the inputs they exercise, in an isolated sandbox. It is evidence, not proof of correctness; criteria without tests are not judged._

## Usage by role

| Role | Harness | Model | Attempts | Succeeded | Input tokens | Output tokens | Reported cost | Time |
|---|---|---|---|---|---|---|---|---|
| architect | codex |  | 1 | 1 | 946439 | 7932 | $0.00 | 197s |
| implementer | pi | qwen4-35b-a3b | 6 | 3 | 28155673 | 453430 | $0.00 | 9824s |
| implementer | codex |  | 2 | 2 | 5856436 | 42811 | $0.00 | 1069s |
| test_author | codex |  | 1 | 1 | 638885 | 10214 | $0.00 | 252s |
| verifier | verifier |  | 7 | 7 | 0 | 0 | $0.00 | 1189s |

## Issues

- **existing_tests_changed** T1 T1 changed existing tests: tests/unit/test_neural_freeze.py
- **worker_failed** T2 attempt 1 timed_out: agent exceeded 2700s; sandbox stopped
- **verification_failed** T2 attempt 2 failed verification: 3 existing test(s) that passed when the project started no longer pass
- **verification_failed** T2 attempt 3 failed verification: 4 acceptance criteria not satisfied
- **worker_failed** T2 attempt 4 failed: implement task produced no commit
- **worker_failed** T2 attempt 5 timed_out: agent exceeded 2700s; sandbox stopped
- **existing_tests_changed** T2 T2 changed existing tests: tests/unit/test_neural_memory_weights.py
- **existing_tests_changed** T3 T3 changed existing tests: tests/unit/test_neural_weaver.py

## Human decisions

- Task T2 failed: 3 attempts without passing verification; last: attempt 3 failed verification: 4 acceptance criteria not satisfied → **retry**
