# IVIK V0 Local Service — Synthetic Benchmark & Test Suite Record

This document records synthetic benchmark measurements for the IVIK V0 local
knowledge service (`python3 ivik.py bench`), observed bottlenecks, caveats,
reproduction steps for Weaver, and the full existing test suite results.

> **No SLOs:** Every latency and throughput figure below characterizes this
> specific host, filesystem, and synthetic workload only. None of these numbers
> are service-level objectives or guarantees.

## 1. Hardware & Environment

Recorded directly from the `bench` JSON report on the execution host:

| Field | Value |
|---|---|
| Platform | `Linux-7.0.14-x86_64-with-glibc2.43` |
| Machine | `x86_64` |
| Python | `3.14.4` (standard library only) |
| CPU count | `4` |
| Memory | `4,191,309,824` bytes (~3.90 GiB) |

## 2. Workload Description

Each `python3 ivik.py bench` run launches an isolated `serve` subprocess in a
fresh temporary directory under `/tmp` (isolated `IVIK_V0_STORE`,
`IVIK_V0_SOCKET`, and `IVIK_V0_TOKEN_FILE`; `IVIK_V0_METRICS_FILE` unset;
configured paths untouched) and runs six phases over the Unix-domain socket:

1. **`put_new`**: Sequential `PUT /v1/sources/bench-NNNNN` for `N` synthetic
   multi-paragraph Markdown documents (~334 bytes each; 33,376 bytes at
   `N=100`, 333,750 bytes at `N=1000`).
2. **`put_update`**: Sequential `PUT` updates (with `expected_revision: 1`) on
   `min(N, 20)` sources (20 updates in all runs below).
3. **`evidence_cold` & `index_rebuild`**: Deletes `store/index/` before each of
   3 sequential `POST /v1/evidence` queries, recording end-to-end HTTP latency
   (`evidence_cold`) and the server's `ivik_v0_index_build_seconds_total` delta
   (`index_rebuild`), then measures `store_bytes` and `index_bytes`.
4. **`evidence_warm`**: `R=200` concurrent `POST /v1/evidence` queries across
   `C` worker threads against the warm BM25 index (`evidence_rps` = `R / wall`).
5. **`assess_cold` & `assess_warm`**: 3 sequential `POST /v1/assess` requests
   followed by `R=200` concurrent `POST /v1/assess` requests across `C` worker
   threads against a 2-record in-scope bundle (`assess_rps` = `R / wall`).
6. **`delete`**: Sequential `DELETE /v1/sources/bench-NNNNN` on `min(N, 10)`
   sources (10 deletes in all runs below).

All four runs below completed with `errors: 0`.

## 3. Representative Benchmark Results (`requests=200`)

### 3.1 Summary: Throughput & Storage

| Scale (`sources`, `clients`) | Corpus bytes | Store bytes | Index bytes | `evidence_rps` | `assess_rps` | Errors |
|---|---:|---:|---:|---:|---:|---:|
| `100` sources, `1` client | 33,376 | 138,310 | 71,618 | 684.74 | 1,197.75 | 0 |
| `100` sources, `8` clients | 33,376 | 138,310 | 71,618 | 591.68 | 952.70 | 0 |
| `1000` sources, `1` client | 333,750 | 1,282,074 | 715,208 | 110.29 | 333.70 | 0 |
| `1000` sources, `8` clients | 333,750 | 1,282,074 | 715,208 | 101.77 | 292.27 | 0 |

### 3.2 Operation Latency Percentiles (ms)

#### 100 sources, 1 client (`--sources 100 --clients 1 --requests 200`)

| Operation | Count | p50 (ms) | p95 (ms) | p99 (ms) | max (ms) |
|---|---:|---:|---:|---:|---:|
| `put_new` | 100 | 1.469 | 1.614 | 1.675 | 1.894 |
| `put_update` | 20 | 1.484 | 1.578 | 1.624 | 1.636 |
| `delete` | 10 | 1.743 | 1.879 | 1.897 | 1.902 |
| `evidence_cold` | 3 | 9.830 | 13.153 | 13.449 | 13.523 |
| `evidence_warm` | 200 | 1.421 | 1.545 | 1.569 | 2.121 |
| `assess_cold` | 3 | 0.774 | 0.879 | 0.889 | 0.891 |
| `assess_warm` | 200 | 0.807 | 0.886 | 0.931 | 1.150 |
| `index_rebuild` | 3 | 8.703 | 12.079 | 12.380 | 12.455 |

#### 100 sources, 8 clients (`--sources 100 --clients 8 --requests 200`)

| Operation | Count | p50 (ms) | p95 (ms) | p99 (ms) | max (ms) |
|---|---:|---:|---:|---:|---:|
| `put_new` | 100 | 1.432 | 1.605 | 1.717 | 1.967 |
| `put_update` | 20 | 1.451 | 1.578 | 1.594 | 1.598 |
| `delete` | 10 | 1.750 | 2.078 | 2.228 | 2.266 |
| `evidence_cold` | 3 | 9.528 | 13.138 | 13.459 | 13.539 |
| `evidence_warm` | 200 | 1.500 | 68.900 | 159.456 | 208.197 |
| `assess_cold` | 3 | 0.878 | 1.039 | 1.053 | 1.057 |
| `assess_warm` | 200 | 0.798 | 25.720 | 156.234 | 208.208 |
| `index_rebuild` | 3 | 8.481 | 12.080 | 12.400 | 12.480 |

#### 1000 sources, 1 client (`--sources 1000 --clients 1 --requests 200`)

| Operation | Count | p50 (ms) | p95 (ms) | p99 (ms) | max (ms) |
|---|---:|---:|---:|---:|---:|
| `put_new` | 1000 | 2.636 | 3.909 | 4.226 | 11.866 |
| `put_update` | 20 | 3.820 | 4.128 | 4.170 | 4.181 |
| `delete` | 10 | 4.057 | 4.384 | 4.488 | 4.514 |
| `evidence_cold` | 3 | 84.605 | 118.695 | 121.726 | 122.483 |
| `evidence_warm` | 200 | 8.927 | 9.839 | 10.765 | 11.649 |
| `assess_cold` | 3 | 3.106 | 3.113 | 3.114 | 3.114 |
| `assess_warm` | 200 | 2.952 | 3.091 | 3.462 | 3.532 |
| `index_rebuild` | 3 | 79.829 | 113.768 | 116.785 | 117.539 |

#### 1000 sources, 8 clients (`--sources 1000 --clients 8 --requests 200`)

| Operation | Count | p50 (ms) | p95 (ms) | p99 (ms) | max (ms) |
|---|---:|---:|---:|---:|---:|
| `put_new` | 1000 | 2.604 | 3.921 | 4.254 | 9.811 |
| `put_update` | 20 | 3.835 | 4.081 | 4.157 | 4.176 |
| `delete` | 10 | 4.126 | 4.619 | 4.933 | 5.011 |
| `evidence_cold` | 3 | 82.982 | 117.460 | 120.524 | 121.290 |
| `evidence_warm` | 200 | 8.993 | 355.626 | 1,777.862 | 1,960.059 |
| `assess_cold` | 3 | 3.009 | 3.155 | 3.168 | 3.172 |
| `assess_warm` | 200 | 3.000 | 166.340 | 625.671 | 682.912 |
| `index_rebuild` | 3 | 78.234 | 112.764 | 115.833 | 116.601 |

## 4. Observed Bottlenecks

1. **Exclusive store-directory `flock(2)` serialization:** Moving from 1 to 8
   concurrent clients slightly reduces throughput (`685 -> 592` evidence rps at
   100 sources; `110 -> 102` at 1000 sources) while expanding p95/p99 tail
   latency sharply (`evidence_warm` p99 rises from `10.8 ms` to `1,777.9 ms` at
   1000 sources). All store reads and writes hold a single exclusive `flock(2)`
   with non-blocking polling (`LOCK_NB`), so concurrent callers queue and
   contend rather than executing in parallel.
2. **Full BM25 index rebuild & per-request JSON load:** `index_rebuild` p50
   scales roughly linearly with corpus size (`8.5–8.7 ms` at 100 sources ->
   `78.2–79.8 ms` at 1000 sources), and `index/bm25.json` accounts for more
   than half of total store bytes (`715 KiB` of `1.28 MiB` at 1000 sources).
   Because `bm25.json` is parsed from disk on every `evidence` request and
   invalidated by any ledger write, warm `evidence` latency grows linearly with
   corpus size (`1.42 ms -> 8.93 ms` p50) and mixed read/write workloads will
   pay the full rebuild cost after every mutation.
3. **Full ledger replay & `fsync` per mutation:** Every operation reads
   `ledger.jsonl` under the lock, and every mutation `fsync`s both the revision
   file and ledger. At 1000 sources, `put_update` (~`3.8 ms`) and `assess_warm`
   (~`3.0 ms`) reflect the growing ledger replay cost.

## 5. Caveats

- Synthetic English prose with uniform document length (~334 bytes) and small
  vocabulary does not represent larger, noisier, or skewed real corpora.
- Measurements run over a local Unix-domain socket with warm OS page cache;
  real cold-disk or encrypted-filesystem `fsync` latency will be higher.
- `evidence_warm` and `assess_warm` measure read-only steady-state bursts with
  no interleaved writes; interleaved writes trigger full index rebuilds.
- Each request uses `Connection: close` (one Unix socket connection per call).

## 6. Repeating on Weaver

Because `bench` creates and deletes its own temporary store, socket, and token
under `/tmp`, it can be run safely on Weaver even while a live V0 service is
running:

```bash
cd /path/to/ivik
mkdir -p /tmp/ivik-bench-weaver

python3 ivik.py bench --out /tmp/ivik-bench-weaver/s100_c1.json  --sources 100  --clients 1 --requests 200
python3 ivik.py bench --out /tmp/ivik-bench-weaver/s100_c8.json  --sources 100  --clients 8 --requests 200
python3 ivik.py bench --out /tmp/ivik-bench-weaver/s1000_c1.json --sources 1000 --clients 1 --requests 200
python3 ivik.py bench --out /tmp/ivik-bench-weaver/s1000_c8.json --sources 1000 --clients 8 --requests 200
```

Inspect the JSON reports (including the `hardware` block) and compare against
the baseline tables above.

## 7. Existing Test Suite Results

Full run of all repository test suites on this host (`python3 -m unittest discover -s <dir> -t <dir>`):

| Suite | Exit | Ran | Outcome | Notes |
|---|---:|---:|---|---|
| `ivik_alpha/tests` | 1 | 9 | FAILED (`errors=9`) | Baseline: missing optional `pytest` dependency in this stdlib-only environment. |
| `samples/experiment-007` | 5 | 0 | NO TESTS RAN | Baseline: no `test*.py` unittest modules in directory. |
| `samples/experiment-008/report` | 1 | 1 | FAILED (`errors=1`) | Baseline: `ModuleNotFoundError: No module named 'r8'`. |
| `samples/experiment-008/tests` | 1 | 2 | FAILED (`errors=2`) | Baseline: missing `r8` and `pytest`. |
| `tests/anvil/p191463e` | 0 | 6 | OK | Passed. |
| `tests/anvil/p191c582` | 0 | 2 | OK | Passed. |
| `tests/anvil/p47bbd65` | 0 | 2 | OK | Passed. |
| `tests/anvil/p49ec5da` | 0 | 3 | OK | Passed. |
| `tests/anvil/p4d372f0` | 0 | 2 | OK | Passed. |
| `tests/anvil/p60ae0f0` | 0 | 11 | OK | Passed. |
| `tests/anvil/p748f559` | 0 | 6 | OK | Passed. |
| `tests/anvil/p87540e9` | 0 | 2 | OK | Passed. |
| `tests/anvil/p8a4d7aa` | 0 | 6 | OK | Passed. |
| `tests/anvil/p9c873ad` | 0 | 7 | OK | Passed. |
| `tests/anvil/p9d31901` | 0 | 4 | OK | Passed. |
| `tests/anvil/pa1bf509` | 0 | 5 | OK | Passed. |
| `tests/anvil/pb23ab45` | 0 | 1 | OK | Passed. |
| `tests/anvil/pc869b43` | 0 | 7 | OK | Passed. |
| `tests/anvil/p3423c59` | 0 | 6 | OK | Passed (V0 service public smoke suite). |
| `tests/public` | 0 | 7 | OK | Passed. |
| `tests/unit` | 0 | 656 | OK (`skipped=11`) | All V0 unit tests passed; 11 skips are optional `torch`/`numpy`/model-artifact tests and a pinned-revision check. |

Summary across all runnable core suites (`tests/anvil/*`, `tests/public`, `tests/unit`): **733 tests ran, 722 passed, 0 failures, 0 errors, 11 skipped**. Baseline errors in `ivik_alpha/tests` and `samples/experiment-008/*` are pre-existing environment/dependency mismatches (`pytest`, `r8`) untouched by this work.
