# Experiment 006.2 artifacts

Compact, digest-addressed artifacts of the Beyond Facts workload baselines
(see [docs/experiment-006.2.md](../../docs/experiment-006.2.md) for the
protocol, results and the ranked neural-interface experiments). Earlier
experiment artifacts are unchanged.

| File | Contents |
| --- | --- |
| `config-frozen-deterministic.json` | frozen protocol, `reader=deterministic`, digest `8290652e0a3c275dc44e236a47b3859f74aa5304ba1738bcc9dc3d4510b2bff7` (the file name is its SHA-256) |
| `config-frozen-local.json` | frozen protocol, `reader=local` (Weaver), digest `115c7310a40f9540cb292a1e42563ac378446754242f17ddaea20564f5846b13` |
| `report-dev-pilot.json` | development pilot bf-0001, seeds 3 and 7, 2 worlds, 84 questions, deterministic reader |
| `report-frozen-run.json` | frozen run bf-0003, digest `8290652e…`, 5 entropy-seeded held-out worlds, 210 questions, deterministic reader |
| `stdout-dev-pilot.txt` | exact stdout of the development pilot |
| `stdout-frozen-run.txt` | exact stdout of the frozen run |
| `environment.json` | hardware, Python version and Weaver availability of the executing machine |

Weaver was not available on the executing machine (see `environment.json`);
both recorded runs used the deterministic reader. Reproduce with:

```bash
python3 ivik.py freeze-retrieval --workloads
IVIK_HOME=$HOME python3 ivik.py run-retrieval --workloads --seeds 3,7
IVIK_HOME=$HOME python3 ivik.py run-retrieval --workloads \
  --config 8290652e0a3c275dc44e236a47b3859f74aa5304ba1738bcc9dc3d4510b2bff7 --fresh-worlds 5
```

For a Weaver run, export `IVIK_LOCAL_LLM_URL=http://127.0.0.1:PORT/v1/chat/completions`
and pass `--reader local` (development) or use `config-frozen-local.json`'s
digest; the run fails closed with `error: local reader unavailable` when the
endpoint is unset, not loopback, or not answering.