# Chronicle frontier tournament status

The frontier study is awaiting authorized execution. Run these commands from the
repository root. Use the same `IVIK_HOME` for the mock checks and the live runs.
The main stage requires the pinned Qwen3 tokenizer.

Complete a mock pipeline check for each stage.

```sh
python3 ivik.py run-frontier --chronicle --stage preflight --provider mock
python3 ivik.py run-frontier --chronicle --stage main --provider mock
```

With authorization and `IVIK_LLM_API_KEY` set in the operator's environment,
run the preflight before proceeding to the main stage.

```sh
python3 ivik.py run-frontier --chronicle --stage preflight --provider anthropic-messages --live
python3 ivik.py run-frontier --chronicle --stage main --provider anthropic-messages --live
```

To resume an interrupted live run, replace `cf-NNNN` with its ID from
`python3 ivik.py list-runs --chronicle`.

```sh
python3 ivik.py run-frontier --chronicle --resume cf-NNNN --provider anthropic-messages --live
```
