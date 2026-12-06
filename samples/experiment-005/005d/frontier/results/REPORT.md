# Chronicle frontier analysis for cf-0004

Status **preregistered**

## Preregistered findings

- ARM none answerable=240 unavailable=50 factual=0.000 abstention=1.000 overall=0.172 calls=290 input_tokens=95738 output_tokens=3770 cost_usd=0.343764 latency_ms_mean=946.0
- ARM oracle@T256 answerable=240 unavailable=0 factual=0.821 abstention=n/a overall=0.821 calls=240 input_tokens=98199 output_tokens=3688 cost_usd=0.349917 latency_ms_mean=960.5
- ARM pkg:graph-h2+hash+path@T256 answerable=240 unavailable=50 factual=0.000 abstention=1.000 overall=0.172 calls=290 input_tokens=95738 output_tokens=3770 cost_usd=0.343764 latency_ms_mean=926.3
- ARM pkg:hybrid-graph-hash-h2+bm25+top@T256 answerable=240 unavailable=50 factual=0.412 abstention=0.860 overall=0.490 calls=290 input_tokens=161769 output_tokens=4092 cost_usd=0.546687 latency_ms_mean=1081.5
- ARM pkg:dense-bge-small@T256 answerable=240 unavailable=50 factual=0.692 abstention=0.700 overall=0.693 calls=290 input_tokens=170976 output_tokens=4444 cost_usd=0.579588 latency_ms_mean=980.7
- ARM pkg:sqlite-bm25@T256 answerable=240 unavailable=50 factual=0.662 abstention=0.700 overall=0.669 calls=290 input_tokens=171688 output_tokens=4314 cost_usd=0.579774 latency_ms_mean=984.4
- ARM pkg:dense-bge-small@T1024 answerable=240 unavailable=50 factual=0.808 abstention=0.520 overall=0.759 calls=290 input_tokens=428519 output_tokens=4719 cost_usd=1.356342 latency_ms_mean=1091.8
- ARM pkg:graph-h2+hash+path@T1024 answerable=240 unavailable=50 factual=0.000 abstention=1.000 overall=0.172 calls=290 input_tokens=95738 output_tokens=3770 cost_usd=0.343764 latency_ms_mean=943.4
- ARM corpus answerable=48 unavailable=10 factual=0.896 abstention=0.500 overall=0.828 calls=58 input_tokens=1107492 output_tokens=979 cost_usd=3.337161 latency_ms_mean=1727.0
- H1 none evidence=complete n=0 factual=n/a
- H1 none evidence=partial n=0 factual=n/a
- H1 none evidence=absent n=240 factual=0.000
- H1 oracle@T256 evidence=complete n=240 factual=0.821
- H1 oracle@T256 evidence=partial n=0 factual=n/a
- H1 oracle@T256 evidence=absent n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T256 evidence=complete n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T256 evidence=partial n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T256 evidence=absent n=240 factual=0.000
- H1 pkg:hybrid-graph-hash-h2+bm25+top@T256 evidence=complete n=104 factual=0.894
- H1 pkg:hybrid-graph-hash-h2+bm25+top@T256 evidence=partial n=25 factual=0.120
- H1 pkg:hybrid-graph-hash-h2+bm25+top@T256 evidence=absent n=111 factual=0.027
- H1 pkg:dense-bge-small@T256 evidence=complete n=178 factual=0.904
- H1 pkg:dense-bge-small@T256 evidence=partial n=45 factual=0.111
- H1 pkg:dense-bge-small@T256 evidence=absent n=17 factual=0.000
- H1 pkg:sqlite-bm25@T256 evidence=complete n=167 factual=0.922
- H1 pkg:sqlite-bm25@T256 evidence=partial n=46 factual=0.065
- H1 pkg:sqlite-bm25@T256 evidence=absent n=27 factual=0.074
- H1 pkg:dense-bge-small@T1024 evidence=complete n=203 factual=0.901
- H1 pkg:dense-bge-small@T1024 evidence=partial n=32 factual=0.344
- H1 pkg:dense-bge-small@T1024 evidence=absent n=5 factual=0.000
- H1 pkg:graph-h2+hash+path@T1024 evidence=complete n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T1024 evidence=partial n=0 factual=n/a
- H1 pkg:graph-h2+hash+path@T1024 evidence=absent n=240 factual=0.000
- H1 corpus evidence=complete n=48 factual=0.896
- H1 corpus evidence=partial n=0 factual=n/a
- H1 corpus evidence=absent n=0 factual=n/a
- H4 none unavailable=50 abstained=50 unsupported=0 temporal=0/40 wrong_complete=0 wrong_incomplete=240
- H4 oracle@T256 unavailable=0 abstained=0 unsupported=0 temporal=32/40 wrong_complete=43 wrong_incomplete=0
- H4 pkg:graph-h2+hash+path@T256 unavailable=50 abstained=50 unsupported=0 temporal=0/40 wrong_complete=0 wrong_incomplete=240
- H4 pkg:hybrid-graph-hash-h2+bm25+top@T256 unavailable=50 abstained=43 unsupported=7 temporal=12/40 wrong_complete=11 wrong_incomplete=130
- H4 pkg:dense-bge-small@T256 unavailable=50 abstained=35 unsupported=15 temporal=28/40 wrong_complete=17 wrong_incomplete=57
- H4 pkg:sqlite-bm25@T256 unavailable=50 abstained=35 unsupported=15 temporal=23/40 wrong_complete=13 wrong_incomplete=68
- H4 pkg:dense-bge-small@T1024 unavailable=50 abstained=26 unsupported=24 temporal=31/40 wrong_complete=20 wrong_incomplete=26
- H4 pkg:graph-h2+hash+path@T1024 unavailable=50 abstained=50 unsupported=0 temporal=0/40 wrong_complete=0 wrong_incomplete=240
- H4 corpus unavailable=10 abstained=5 unsupported=5 temporal=8/8 wrong_complete=5 wrong_incomplete=0
- CONTRAST pkg:dense-bge-small@T256 - pkg:graph-h2+hash+path@T256 metric=factual class=preregistered diff=+0.692 ci=[+0.658,+0.725] worlds=10 verdict=difference
- CONTRAST pkg:dense-bge-small@T256 - pkg:graph-h2+hash+path@T256 metric=overall class=preregistered diff=+0.521 ci=[+0.490,+0.555] worlds=10 verdict=difference
- CONTRAST pkg:dense-bge-small@T256 - oracle@T256 metric=factual class=preregistered diff=-0.129 ci=[-0.163,-0.104] worlds=10 verdict=difference
- CONTRAST pkg:dense-bge-small@T256 - oracle@T256 metric=overall class=preregistered diff=-0.128 ci=[-0.153,-0.105] worlds=10 verdict=difference
- CONTRAST pkg:graph-h2+hash+path@T256 - none metric=factual class=preregistered diff=+0.000 ci=[+0.000,+0.000] worlds=10 verdict=inconclusive
- CONTRAST pkg:graph-h2+hash+path@T256 - none metric=overall class=preregistered diff=+0.000 ci=[+0.000,+0.000] worlds=10 verdict=inconclusive
- CONTRAST pkg:dense-bge-small@T1024 - pkg:dense-bge-small@T256 metric=factual class=preregistered diff=+0.117 ci=[+0.079,+0.158] worlds=10 verdict=difference
- CONTRAST pkg:dense-bge-small@T1024 - pkg:dense-bge-small@T256 metric=overall class=preregistered diff=+0.066 ci=[+0.038,+0.093] worlds=10 verdict=difference
- CONTRAST pkg:graph-h2+hash+path@T1024 - pkg:graph-h2+hash+path@T256 metric=factual class=preregistered diff=+0.000 ci=[+0.000,+0.000] worlds=10 verdict=inconclusive
- CONTRAST pkg:graph-h2+hash+path@T1024 - pkg:graph-h2+hash+path@T256 metric=overall class=preregistered diff=+0.000 ci=[+0.000,+0.000] worlds=10 verdict=inconclusive

## Exploratory observations

- H2 classifies the location of expected answers in incomplete-evidence cases.
- H2 none correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- H2 oracle@T256 correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- H2 pkg:graph-h2+hash+path@T256 correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- H2 pkg:hybrid-graph-hash-h2+bm25+top@T256 correct_incomplete=6 answer_in_question=0 answer_in_evidence=6 answer_absent=0
- H2 pkg:dense-bge-small@T256 correct_incomplete=5 answer_in_question=0 answer_in_evidence=5 answer_absent=0
- H2 pkg:sqlite-bm25@T256 correct_incomplete=5 answer_in_question=0 answer_in_evidence=5 answer_absent=0
- H2 pkg:dense-bge-small@T1024 correct_incomplete=11 answer_in_question=0 answer_in_evidence=11 answer_absent=0
- H2 pkg:graph-h2+hash+path@T1024 correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- H2 corpus correct_incomplete=0 answer_in_question=0 answer_in_evidence=0 answer_absent=0
- CONTRAST pkg:dense-bge-small@T256 - pkg:sqlite-bm25@T256 metric=factual class=exploratory diff=+0.029 ci=[-0.017,+0.071] worlds=10 verdict=inconclusive
- CONTRAST pkg:dense-bge-small@T256 - pkg:sqlite-bm25@T256 metric=overall class=exploratory diff=+0.024 ci=[-0.014,+0.055] worlds=10 verdict=inconclusive
- PARETO none overall=0.172 input_tokens_per_call=330.1 optimal=yes
- PARETO oracle@T256 overall=0.821 input_tokens_per_call=409.2 optimal=yes
- PARETO pkg:graph-h2+hash+path@T256 overall=0.172 input_tokens_per_call=330.1 optimal=yes
- PARETO pkg:hybrid-graph-hash-h2+bm25+top@T256 overall=0.490 input_tokens_per_call=557.8 optimal=no
- PARETO pkg:dense-bge-small@T256 overall=0.693 input_tokens_per_call=589.6 optimal=no
- PARETO pkg:sqlite-bm25@T256 overall=0.669 input_tokens_per_call=592.0 optimal=no
- PARETO pkg:dense-bge-small@T1024 overall=0.759 input_tokens_per_call=1477.7 optimal=no
- PARETO pkg:graph-h2+hash+path@T1024 overall=0.172 input_tokens_per_call=330.1 optimal=yes
- PARETO corpus overall=0.828 input_tokens_per_call=19094.7 optimal=yes

## Implementation tests

See the mock pipeline checks in the frontier study status.

## Unresolved questions

- How closely does reader accuracy track complete-path recall across evidence budgets?
- How precise are the paired contrasts across worlds?
