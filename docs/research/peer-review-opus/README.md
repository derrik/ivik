# Checks behind the peer review

These scripts produce the figures marked † in [PEER-REVIEW-OPUS.md](../PEER-REVIEW-OPUS.md). They are post hoc and exploratory. They read archived results only, with no model calls and no training. `out/` holds the output that the review was checked against.

```sh
./run.sh    # under a minute; rewrites out/, so `git diff out/` should be empty afterwards
```

| Script | What it checks | Used in |
|---|---|---|
| `a1_frames_gold`, `a2_frames_dedupe` | Overlap between IVIK's exchange frame and funes' published hits; roles of the annotated messages | Concerns 1, 5 |
| `a3_recompute` | 008 arms and contrasts, regrouped by session, with each corpus dropped in turn | Concerns 1, 5, 9 |
| `a4_chars_overlap`, `a5_overlap_excl` | Reply lengths, results by budget, and overlap between development and test questions | Concerns 1, 9; minor 1 |
| `e1_c4c1`, `g1_percorpus` | Fusion under the reranker; per-corpus contrasts | Concerns 1, 4, 9 |
| `b1_007`, `b2_007_gate`, `g2_007`, `g4_gate_detail`, `g5_store`, `g6_abl_exact` | 007 rates, the date rule, whole-store results and ablations | Concerns 2, 3, 8; minor 2, 6 |
| `c1_0067` | 006.7 reliability and efficiency | Claim audit; minor 2 |
| `d1_005g2` | 005G.2 by question category | Concern 4 |
| `f1_alpha1` | Alpha.1 contrasts and counts per question type | Concern 4; claim audit |
| `i1_links_pdf` | Manuscript links, and decimals in the PDF against the Markdown | Appendix A |
| `check_citations` | Selected quotations and line references in the review, and all its links | Whole review |
| `check_figures` | Computed figures in the review against `out/` and the archive | Whole review |

## What a rerun needs

- Full Git history, and `pdftotext`.
- `samples/experiment-008/.venv`, or another Python with its packages, set as `R8PY`.
- Experiment 008's data folder (`R8_HOME`, by default `~/.local/share/ivik-research/008`). It holds `huggingface/recall-eval` at `1ac8e08b` and `dacorvo/funes-recall-eval` at `e0750c56`, which are not in Git. Every `a`, `e1` and `g1` script needs the results of `a3_recompute`, the corpora, or both.
- Experiment 007's generated worlds (`IVIK_EXP007_HOME`, by default `~/.local/share/ivik/exp007`), for `g4_gate_detail` only.

`check_citations` uses line numbers from the manuscript at commit `8f1bd4f6`, so it will report mismatches once the manuscript is revised.
