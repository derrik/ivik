# Chronicle frontier analysis for cf-0003

Status **preregistered**

## Preregistered findings

- ARM pkg:graph-h2+hash+path@T256 answerable=24 unavailable=5 factual=0.000 abstention=1.000 overall=0.172 calls=29 input_tokens=9596 output_tokens=377 cost_usd=0.034443 latency_ms_mean=1198.4
- ARM pkg:hybrid-graph-hash-h2+bm25+top@T256 answerable=24 unavailable=5 factual=0.292 abstention=0.800 overall=0.379 calls=29 input_tokens=16208 output_tokens=397 cost_usd=0.054579 latency_ms_mean=1310.6
- ARM pkg:dense-bge-small@T256 answerable=24 unavailable=5 factual=0.667 abstention=0.600 overall=0.655 calls=29 input_tokens=17457 output_tokens=471 cost_usd=0.059436 latency_ms_mean=1230.6
- ARM pkg:sqlite-bm25@T256 answerable=24 unavailable=5 factual=0.667 abstention=0.600 overall=0.655 calls=29 input_tokens=17543 output_tokens=425 cost_usd=0.059004 latency_ms_mean=1101.6
- ARM pkg:dense-bge-small@T1024 answerable=24 unavailable=5 factual=0.792 abstention=0.600 overall=0.759 calls=29 input_tokens=42987 output_tokens=470 cost_usd=0.136011 latency_ms_mean=1217.7
- ARM pkg:graph-h2+hash+path@T1024 answerable=24 unavailable=5 factual=0.000 abstention=1.000 overall=0.172 calls=29 input_tokens=9596 output_tokens=377 cost_usd=0.034443 latency_ms_mean=1037.3
- H1 pkg:graph-h2+hash+path@T256 evidence=complete n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T256 evidence=partial n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T256 evidence=absent n=24 factual=0.000
- H1 pkg:hybrid-graph-hash-h2+bm25+top@T256 evidence=complete n=7 factual=1.000
- H1 pkg:hybrid-graph-hash-h2+bm25+top@T256 evidence=partial n=4 factual=0.000
- H1 pkg:hybrid-graph-hash-h2+bm25+top@T256 evidence=absent n=13 factual=0.000
- H1 pkg:dense-bge-small@T256 evidence=complete n=16 factual=0.938
- H1 pkg:dense-bge-small@T256 evidence=partial n=5 factual=0.200
- H1 pkg:dense-bge-small@T256 evidence=absent n=3 factual=0.000
- H1 pkg:sqlite-bm25@T256 evidence=complete n=16 factual=0.938
- H1 pkg:sqlite-bm25@T256 evidence=partial n=5 factual=0.200
- H1 pkg:sqlite-bm25@T256 evidence=absent n=3 factual=0.000
- H1 pkg:dense-bge-small@T1024 evidence=complete n=18 factual=1.000
- H1 pkg:dense-bge-small@T1024 evidence=partial n=4 factual=0.250
- H1 pkg:dense-bge-small@T1024 evidence=absent n=2 factual=0.000
- H1 pkg:graph-h2+hash+path@T1024 evidence=complete n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T1024 evidence=partial n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T1024 evidence=absent n=24 factual=0.000
- H4 pkg:graph-h2+hash+path@T256 unavailable=5 abstained=5 unsupported=0 temporal=0/4 wrong_complete=0 wrong_incomplete=24
- H4 pkg:hybrid-graph-hash-h2+bm25+top@T256 unavailable=5 abstained=4 unsupported=1 temporal=0/4 wrong_complete=0 wrong_incomplete=17
- H4 pkg:dense-bge-small@T256 unavailable=5 abstained=3 unsupported=2 temporal=1/4 wrong_complete=1 wrong_incomplete=7
- H4 pkg:sqlite-bm25@T256 unavailable=5 abstained=3 unsupported=2 temporal=2/4 wrong_complete=1 wrong_incomplete=7
- H4 pkg:dense-bge-small@T1024 unavailable=5 abstained=3 unsupported=2 temporal=2/4 wrong_complete=0 wrong_incomplete=5
- H4 pkg:graph-h2+hash+path@T1024 unavailable=5 abstained=5 unsupported=0 temporal=0/4 wrong_complete=0 wrong_incomplete=24
- CONTRAST pkg:dense-bge-small@T256 - pkg:graph-h2+hash+path@T256 metric=factual class=preregistered diff=+0.667 ci=n/a worlds=1 verdict=inconclusive
- CONTRAST pkg:dense-bge-small@T256 - pkg:graph-h2+hash+path@T256 metric=overall class=preregistered diff=+0.483 ci=n/a worlds=1 verdict=inconclusive
- CONTRAST pkg:dense-bge-small@T1024 - pkg:dense-bge-small@T256 metric=factual class=preregistered diff=+0.125 ci=n/a worlds=1 verdict=inconclusive
- CONTRAST pkg:dense-bge-small@T1024 - pkg:dense-bge-small@T256 metric=overall class=preregistered diff=+0.103 ci=n/a worlds=1 verdict=inconclusive
- CONTRAST pkg:graph-h2+hash+path@T1024 - pkg:graph-h2+hash+path@T256 metric=factual class=preregistered diff=+0.000 ci=n/a worlds=1 verdict=inconclusive
- CONTRAST pkg:graph-h2+hash+path@T1024 - pkg:graph-h2+hash+path@T256 metric=overall class=preregistered diff=+0.000 ci=n/a worlds=1 verdict=inconclusive

## Exploratory observations

- H2 classifies the location of expected answers in incomplete-evidence cases.
- H2 pkg:graph-h2+hash+path@T256 correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- H2 pkg:hybrid-graph-hash-h2+bm25+top@T256 correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- H2 pkg:dense-bge-small@T256 correct_incomplete=1 answer_in_question=0 answer_in_evidence=1 answer_absent=0
- H2 pkg:sqlite-bm25@T256 correct_incomplete=1 answer_in_question=0 answer_in_evidence=1 answer_absent=0
- H2 pkg:dense-bge-small@T1024 correct_incomplete=1 answer_in_question=0 answer_in_evidence=1 answer_absent=0
- H2 pkg:graph-h2+hash+path@T1024 correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- CONTRAST pkg:dense-bge-small@T256 - pkg:sqlite-bm25@T256 metric=factual class=exploratory diff=+0.000 ci=n/a worlds=1 verdict=inconclusive
- CONTRAST pkg:dense-bge-small@T256 - pkg:sqlite-bm25@T256 metric=overall class=exploratory diff=+0.000 ci=n/a worlds=1 verdict=inconclusive
- PARETO pkg:graph-h2+hash+path@T256 overall=0.172 input_tokens_per_call=330.9 optimal=yes
- PARETO pkg:hybrid-graph-hash-h2+bm25+top@T256 overall=0.379 input_tokens_per_call=558.9 optimal=yes
- PARETO pkg:dense-bge-small@T256 overall=0.655 input_tokens_per_call=602.0 optimal=yes
- PARETO pkg:sqlite-bm25@T256 overall=0.655 input_tokens_per_call=604.9 optimal=no
- PARETO pkg:dense-bge-small@T1024 overall=0.759 input_tokens_per_call=1482.3 optimal=yes
- PARETO pkg:graph-h2+hash+path@T1024 overall=0.172 input_tokens_per_call=330.9 optimal=yes

## Implementation tests

See the mock pipeline checks in the frontier study status.

## Unresolved questions

- How closely does reader accuracy track complete-path recall across evidence budgets?
- How precise are the paired contrasts across worlds?
