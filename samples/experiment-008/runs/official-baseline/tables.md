
BM25

| set | questions | hit@1 | hit@5 | found@8 | MRR | reply chars p50 |
|---|---:|---:|---:|---:|---:|---:|
| funes-memory | 240 | 42 | 89 | 112 | 0.261 | 16.3k |
| sharegpt, English | 100 | 23 | 90 | 94 | 0.513 | 7.9k |
| sharegpt, Chinese | 100 | 13 | 79 | 85 | 0.403 | 3.7k |
| swe-chat, Portuguese | 36 | 10 | 23 | 28 | 0.444 | 20.9k |
| swe-chat, Chinese | 100 | 11 | 52 | 67 | 0.299 | 4.3k |
| thomasmustier-pi-sessions | 100 | 27 | 51 | 58 | 0.369 | 17.3k |

BM25's first 30 messages, reranked by BAAI/bge-reranker-v2-m3

| set | questions | gold in BM25's first 30 | hit@1 | hit@5 | found@8 | MRR | reply chars p50 |
|---|---:|---:|---:|---:|---:|---:|---:|
| funes-memory | 240 | 161 | 69 | 129 | 140 | 0.391 | 20.4k |
| sharegpt, English | 100 | 97 | 38 | 95 | 96 | 0.624 | 9.5k |
| sharegpt, Chinese | 100 | 97 | 40 | 94 | 96 | 0.626 | 4.9k |
| swe-chat, Portuguese | 36 | 29 | 16 | 28 | 29 | 0.575 | 21.2k |
| swe-chat, Chinese | 100 | 79 | 26 | 69 | 75 | 0.440 | 6.8k |
| thomasmustier-pi-sessions | 100 | 77 | 37 | 66 | 74 | 0.491 | 18.7k |

The hits are in /home/derrik/.local/share/ivik-research/008/runs/official-baseline/hits.
