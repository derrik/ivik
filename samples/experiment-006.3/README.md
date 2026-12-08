# Experiment 006.3 artifacts

Compact artifacts of the application suite (see
[docs/experiment-006.3.md](../../docs/experiment-006.3.md) for the design,
diagnosis and the KBLaM-style comparison protocol). The 006.2 artifacts are
unchanged.

| File | Contents |
| --- | --- |
| `config-frozen-deterministic.json` | frozen application protocol, `reader=deterministic`, digest `1d8518bb609c4e39d1b14974cecc131e8b56a8992823db4221cb4f7d3f69b813` (the file name is its SHA-256) |
| `config-frozen-local.json` | frozen application protocol, `reader=local` (Weaver), digest `8e98a239fbf4a8e97508f21a98e74c36543e857a3335cda8caa0d21a1cdaeb6a` |
| `report-dev-pilot.json` | development pilot ap-0001, seeds 3 and 7, 2 worlds, 72 questions, deterministic reader |
| `stdout-dev-pilot.txt` | exact stdout of the development pilot |
| `report-frozen-run.json` | frozen run ap-0002, digest `1d8518bb…`, 5 entropy-seeded held-out worlds, 180 questions, deterministic reader |
| `stdout-frozen-run.txt` | exact stdout of the frozen run |
| `mock_weaver.py` | loopback mock of the Weaver endpoint used for the mechanism check below (not a model) |
| `report-local-mock.json` | mechanism-check run ap-0003 against the mock: identity verification, greedy request bodies, reply cache and token accounting (`prompt_tokens=3600 completion_tokens=72` per arm per world); fixed reply `42`, **not** a model result |
| `stdout-local-mock.txt` | exact stdout of the mechanism-check run |
| `environment.json` | hardware, Python version and Weaver availability of the executing machine |

Weaver was not available on the executing machine (see `environment.json`);
both recorded result runs used the deterministic reader. The local reader
was exercised end to end against `mock_weaver.py` only to verify the
mechanism. Reproduce with the commands in
[docs/experiment-006.3.md §8](../../docs/experiment-006.3.md).