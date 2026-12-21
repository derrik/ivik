# Replaying the revised IVIK report

This supplement accompanies [Appendices A–D](../REPORT.md) and the [response to reviewers](../RESPONSE-TO-REVIEWERS.md). The appendices link to the frozen protocols, implementations and run outputs by Git object. Historical results stay in place. The additional files here recover some inputs and make selected retrospective checks possible offline.

## From a checkout containing this revision

Start at the repository root with Git-tracked files present. The checks below use a standard Python 3.11 interpreter with assertions enabled, gzip, tar, cmp and GNU sha256sum. They require no model, external corpus, credentials or network. The checksum list covers the compressed files and scripts. It checks transport integrity. Earlier independent digests exist for the original 002 response stream and 006.7 trace file.

```bash
p=docs/research/revised/reproduction
(cd "$p" && sha256sum -c SHA256SUMS)
python3 -B "$p/counts.py"
python3 -B "$p/replay.py" --full
python3 -B samples/experiment-005/005e/scripts/manifest.py samples/experiment-005/005e --check
```

- [counts.py](counts.py) reads individual saved rows. It checks 005G.2 correction counts, 006.7 before and after exclusions, 007 unsupported answers and first rejection reasons, Alpha world differences, Alpha.1 verification and sample overlap. It prints 008 subgroup and omission estimates without intervals. For the reviewer interval procedures and auxiliary inputs see the [Opus analysis directory](../../peer-review-opus/README.md) and the links in the manuscript. Keep those scripts' output separate from the archived copies.
- [replay.py](replay.py) checks 002 and 006.7 file identities, frozen 008 code, split membership, cluster assignment, per-question discovery, arm totals, per-set results, gains, losses, exact paired tests and curve differences. With `--full` it also runs the original cluster sign flips and bootstrap and checks Holm-adjusted decisions against [confirm-test.json](../../../../samples/experiment-008/runs/test/confirm-test.json). Without the flag it skips the resampling and adjustment. Expected primary differences rounded to six decimals are +0.042268, +0.055155 and +0.020103. All three frozen primary decisions must pass. Secondary contrasts remain descriptive.
- The [005E checker](../../../../samples/experiment-005/005e/scripts/manifest.py) interprets a trailing `!` as the decompressed contents. A generic file checker will misinterpret these entries.

### Reconstruct the 002 investigation

The response stream and the result and world files come from the original local frontier run. The tarball uses relative paths under the run directory. Recreate only the inputs required for the [003 investigation](../../../../samples/experiment-003/scripts/investigate_exp002.py). The temporary directory can be discarded afterwards.

```bash
p=docs/research/revised/reproduction
scratch=$(mktemp -d)
mkdir -p "$scratch/frontier/fr-0002"
tar -xzf "$p/002-worlds.tar.gz" -C "$scratch/frontier/fr-0002"
gzip -dc "$p/002-records.jsonl.gz" > "$scratch/frontier/fr-0002/records.jsonl"
python3 -B samples/experiment-003/scripts/investigate_exp002.py "$scratch" "$scratch/result.json"
cmp "$scratch/result.json" samples/experiment-003/exp002-investigation.json
```

The comparison should produce no differences. The uncompressed SHA-256 of [002-records.jsonl.gz](002-records.jsonl.gz) is `6dd99aef907c785b9a3c31e45b007a997505d4ab9ca442763712150e10f11455`, recorded in the [investigation](../../../../samples/experiment-003/exp002-investigation.json). It covers the response stream. The [supporting tarball](002-worlds.tar.gz) has a new packaging digest.

The uncompressed [006.7-traces.json.gz](006.7-traces.json.gz) matches [traces.sha256](../../../../samples/experiment-006.7/runs/heldout/traces.sha256), `80419cf71f7ea3bdecc77d973b907f156dad79f85dbb0f8f3f4b6c1e3a3c0c2c`. Use `gzip -dc` to inspect the JSON. The traces record the reuse workload. Timings and the cost model remain separate evidence. No timing is remeasured by this check.

### What 008 replay establishes

The [original hit lists](../../../../samples/experiment-008/runs/test/hits.tar.gz) store message identifiers, ranks and aggregate character counts. Recomputing per-question budget crossings from those lists requires the gold annotations and message lengths. [008-outcomes.json.gz](008-outcomes.json.gz) is a **new derived table** for the held-out split. It contains no message bodies. The authors' original statistical script remains unchanged.

- Index `sets[set_name][question_id]`. In `arms` order, each `reached` entry gives the cumulative number of Python string characters through the end of the first returned annotated message. A null means no match. A budget succeeds when the entry is present and no larger than the budget. Hit rank comes from the original summaries.
- `cluster` follows the frozen procedure, including translation pairing. `first` describes the first listed gold message as user, closing report or other. `same_session` and `same_message` indicate any overlap between the question's annotations and development annotations within its set. These extra fields support retrospective analyses.
- The adapter supplies the outcomes function in memory and calls [confirm.py](../../../../samples/experiment-008/r8/confirm.py) for the statistics. The original pipeline still reads the source corpus. Matching aggregates and ranks cannot independently establish every offset or the validity of an annotation. Full verification of the offsets calls for the underlying data.

## Checks requiring local resources

[export_008.py](export_008.py) rebuilds the table from the frozen hit lists, original sources and trusted corpus and structure caches. It checks code hashes, total characters, ranks and budget counts. It compares the decompressed bytes when the table already exists. It writes a new file only if absent. Use the [008 environment](../../../../samples/experiment-008/pyproject.toml) with its lockfile, the [source revisions](../../../../samples/experiment-008/provenance/src-revisions.txt) and [source hashes](../../../../samples/experiment-008/provenance/src-sha256.txt). Only load trusted local pickle files. These caches are outside Git.

```bash
export R8_HOME="$HOME/.local/share/ivik-research/008"
root=$PWD
(cd "$R8_HOME/src" && sha256sum -c "$root/samples/experiment-008/provenance/src-sha256.txt")
samples/experiment-008/.venv/bin/python -B docs/research/revised/reproduction/export_008.py
```

The paths above assume the study's original layout, including `src/huggingface_recall-eval`, `cache/corpus` and `cache/structure`. Use the corresponding interpreter if the environment is elsewhere. Some review scripts also need saved arrays, source files or the original study environments. See [dependencies and execution order](../../peer-review-opus/README.md).

### Model file identification

Compare SHA-256 values of local file contents with the large-file metadata at the exact revisions below. These matches were checked again during revision. The Hugging Face CLI metadata queries require network access. No model needs to be loaded.

```bash
hf models list loom-fun/Qwen4-35B-A3B-GGUF --revision 900d704785a9c33062361bf7d773655f99d30fe6 --format json
hf models list Qwen/Qwen3-4B-Instruct-2507 --revision cdbee75f17c01a7cc42f958dc650907174af0554 --format json
```

| File | SHA-256 |
|---|---|
| [Qwen4-35B-A3B-Q4_K_M.gguf](https://huggingface.co/loom-fun/Qwen4-35B-A3B-GGUF/blob/900d704785a9c33062361bf7d773655f99d30fe6/Qwen4-35B-A3B-Q4_K_M.gguf) | `064e8f1ca0dd253ca8e6ee0120824aec43c005163654e69f7f770bf640197dea` |
| [Qwen3-4B-Instruct-2507](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507/tree/cdbee75f17c01a7cc42f958dc650907174af0554) · model-00001-of-00003.safetensors | `75311d91bb08cf0b882913da464a1e722a31fb44db35208663487efb7a3d8ed6` |
| model-00002-of-00003.safetensors | `0b48adbb1f60e901153d91907ba11ce63bd4b8b584482e730f48808d055dfba1` |
| model-00003-of-00003.safetensors | `7dd39ccca5e4de123c74c14af44c9bf2eb75df33b4614382af0134528e060d5d` |

The first file matches the [007 freeze](../../../../samples/experiment-007/frozen.json) and [008 freeze](../../../../samples/experiment-008/freeze.json). Its original conversion procedure, parent weights and historical download path remain uncertain. The last three identify the bf16 backbone. Trained adapters, local training pools, serving state and most runtime caches are separate dependencies. Archived responses support rescoring under their stated rubrics. They cannot guarantee regeneration of identical responses, independent human labels, cost or latency.
