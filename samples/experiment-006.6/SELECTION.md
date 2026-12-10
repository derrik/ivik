# 006.6 phase 1: backbone selection (2026-12-09/10)

**Selected:** **Qwen/Qwen3-4B-Instruct-2507**, revision
`cdbee75f17c01a7cc42f958dc650907174af0554` (Apache-2.0), in bf16 on the
RTX 4070 Ti SUPER, with non-thinking chat.

| File | sha256 |
|---|---|
| model-00001-of-00003.safetensors | `75311d91bb08cf0b882913da464a1e722a31fb44db35208663487efb7a3d8ed6` |
| model-00002-of-00003.safetensors | `0b48adbb1f60e901153d91907ba11ce63bd4b8b584482e730f48808d055dfba1` |
| model-00003-of-00003.safetensors | `7dd39ccca5e4de123c74c14af44c9bf2eb75df33b4614382af0134528e060d5d` |
| config.json | `5beea1a4a34c62782bfb2f911c606741a3bab8f92d80a118fa053c28af12e8ba` |
| tokenizer.json | `aeb13307a71acd8fe81861d94ad54ab689df773318809eed3cbe794b4492dae4` |

## Screen

All runs use development seeds only (`screen.py`, `runs/screen/`). Two
arms:
- `none`: the question alone;
- `text`: the delivery bundle.

Settings: greedy decoding, a 768-token budget, and the same system
prompt for every model.

**006.6 suite, dev split.** Dev names and templates, 60 questions per
world. Gate: text ≥ 0.60 overall and ≥ 0.50 on each of chain,
reference, procedure and induction.

| Model | Placement | Worlds | none | text | chain | reference | procedure | induction | Gate |
|---|---|---|---|---|---|---|---|---|---|
| **Qwen3-4B-Instruct-2507** | GPU | 6 | 0.003 | **0.986** | 1.00 | 0.94 | 1.00 | 0.92 | **pass** |
| Qwen3.5-4B | GPU | 6 | 0.000 | 0.972 | 1.00 | 1.00 | 0.97 | 0.75 | pass |
| Qwen3-8B (thinking off) | GPU 12 GiB + CPU | 3 | – | 0.933 | 0.89 | 1.00 | 1.00 | 0.44 | fail |
| Qwen3-14B (thinking off) | GPU 11 GiB + CPU | 1 | – | 0.850 | 1.00 | 1.00 | 1.00 | 0.17 | fail (conflict 0.33) |
| Gemma-4-E4B-it | GPU + CPU | – | – | – | – | – | – | – | not completed |

**How Qwen3-4B fails.** Only 5 of its 360 text answers are wrong:
- 3 induction replies ran out of the 768-token budget;
- 2 reference answers are off by exactly 100, an arithmetic slip.

**How the larger models fail.**
- Qwen3-14B applies the *overruled* source in conflicts.
- Qwen3-8B slips on arithmetic and abandons induction ("the pattern is
  not consistent").
- Both are the April 2025 hybrid checkpoints with thinking disabled.
  Thinking mode would probably help, at the cost of long traces. That
  is a cost every arm would pay, and the teacher for distillation would
  pay it too.

**006.4 legacy suite, dev seeds 1-8, text.**
- Qwen3-4B-2507: 0.858. Composition, procedural execution, revision,
  conflict and rule application are all 1.00; induction is 0.15.
- Qwen3.5-4B: 0.972.
- For comparison, the 0.5B model scored 0.342 held-out on this suite,
  with composition, procedure and induction near 0.
- Qwen3-4B's legacy induction failures come from the legacy document,
  which lists two example series (`ind`, `ind2`) in one document.

## Selection rationale

- **Reasoning.** It has the highest dev text accuracy (0.986) and
  passes the gate with margin on every hard workload. The larger
  references are not better on this suite.
- **Knowledge use.** The none arm is 0.003 and text is 0.986, so
  answers come from the delivered documents. The unseen names and keyed
  constants leave nothing to recall.
- **Architectural access.** Every one of its 36 layers is full softmax
  attention, with GQA (8 KV heads × 128). That makes per-document KV,
  re-rotation, modular assembly and memory-slot compression applicable
  at every layer.
  - Qwen3.5 has 24 of 32 layers with linear attention.
  - Gemma-4 uses 512-token sliding windows.
- **Training.** About 8 GB of bf16 weights fit on the card, with room
  for activations and adapter or encoder-LoRA training. The 8B and 14B
  need a CPU split, which made screening alone take 18-31 minutes for
  60-180 questions.

## Deviations and incidents

**Attempt 1** (`runs/screen/attempt1/`) is kept but superseded:
- The v2 screen gave revised questions the *pre-revision* documents,
  a screen bug. Revision scored 0.500.
- A 384-token budget plus "only the provided documents … briefly"
  truncated or refused induction.
- Gemma, 8B and 14B ran out of GPU memory at load.

**The fixes:**
- `suite.docs_for`;
- the system prompt "using the provided documents. Think step by step";
- a 768-token budget;
- lower `--gpu-mem`.

All models were rerun with the same settings.

**Other changes:**
- Gemma-4-E4B was stopped after 1.5 h unfinished under the split.
- Qwen3-14B was cut to 1 world for time.
- Neither is a candidate, so neither change affects the selection.

**The GPU.** `coder.service` was stopped at 21:03 on 2026-12-09 with the
user's authorization. Anvil had no running attempts. The workbench API's
472 MB on the card was left alone.
