---
id: pinned-releases
title: Run IVIK's services from pinned releases
---
# Run IVIK's services from pinned releases

Done. Approved, built and switched over on Weaver on 2026-12-23. Both stores are unchanged, and every acceptance criterion below has been checked.

## Goal

IVIK V0, its MCP adapter and IVIK Alpha run from one release of `main`. Editing `~/Code/ivik` or switching its branch no longer affects anything that is running.

| Part | Runs today from |
| --- | --- |
| V0 service | `~/Code/ivik-v0`, a clone at `ef09069` |
| MCP adapter, which Workbench starts for each request | `~/Code/ivik-mcp`, a clone at `2680ab9` |
| Alpha service and the `ivik-alpha` command | `~/Code/ivik`, the working checkout |
| V0's nightly backup and its metrics, sent every minute | A script in Workbench's working checkout |

## Design

**One deploy script**, `scripts/deploy.sh [COMMIT]`, with the same rules as Workload Manager's: only commits on `main`, built from the commit and not from the checkout, one folder per release in `~/.local/lib/ivik/`, and a `current` link that moves last. Naming an older commit rolls back.

**A release holds only what runs:** `ivik.py`, `ivik/`, `ivik_alpha/`, and `samples/experiment-006.7`, which Alpha imports. That is about 30 MB instead of the repository's 436 MB. V0 uses only Python's standard library. Alpha gets its own environment in the release, built from a new lock file with the exact versions running today.

**The service units live in `deploy/`** and the script installs them. A service looks up `current` once, when it starts, so it never loads code from two releases.

**Each deployment** runs V0's unit tests, backs up V0's store, switches, restarts both services and waits for them to report ready. If one does not, it switches back and says so. Data is never rolled back automatically.

**Backup and metrics move here from Workbench,** so that running IVIK no longer needs Workbench. The schedule, the seven days of snapshots, the list of metrics allowed out and their names stay the same. Existing snapshots stay valid, and the Grafana dashboard keeps working.

**Data, tokens, the socket and settings stay where they are.**

## What needs Derrik's approval

- V0 moves from the reviewed commit `ef09069` to `main`. Three files differ: the MCP adapter, its client, and the command that starts it. The adapter already runs from `main` today. The service, its store and its authentication are identical.
- Both services restart once for the switch, and once for every later deployment.

## Steps

1. Add the deploy script, the units, the lock file, and the backup and metrics commands, with tests. Nothing uses them yet.
2. Try all of it in a scratch folder, with separate data and sockets.
3. Once merged, switch Weaver: back up both stores, stop both services, deploy `main`, install the units, start.
4. Workbench then starts the adapter from `~/.local/lib/ivik/current` and drops its own IVIK deployment script. That is part of [Workbench's plan](https://github.com/derrik/workbench/blob/main/intents/pinned-releases.md). Until then `~/Code/ivik-mcp` keeps working.
5. Ask Derrik before deleting `~/Code/ivik-v0` and `~/Code/ivik-mcp`.

## Acceptance criteria

- No IVIK process, unit, timer or command on Weaver refers to `~/Code`.
- Both stores hold the same content before and after the switch.
- V0's readiness, `/v1/check`, a backup and a restore into a scratch store pass. Metrics still reach Prometheus.
- Alpha is healthy and Workbench's comparison with Lisa's memory still runs.
- A release that fails to start is replaced by the previous one without help.
- Going back to the previous release works and is tested on Weaver.

## Not included

Changing what IVIK does, retiring Alpha, or the research environments in `~/.local/share/ivik-alpha`.
