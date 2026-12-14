#!/usr/bin/env bash
# Step-2 smoke test against an isolated, temporary ivik-alpha instance.
set -u
D=/tmp/claude-1000/-home-derrik-Code-ivik/b827893d-aab9-4654-b2b3-588043e334dc/scratchpad/alpha-spike/smoke2
rm -rf "$D"; mkdir -p "$D"
export IVIK_ALPHA_CONFIG=$D/none.json IVIK_ALPHA_DATA_DIR=$D/data \
       IVIK_ALPHA_TOKEN_FILE=$D/token IVIK_ALPHA_PORT=8197
A="$HOME/Code/ivik/ivik_alpha/scripts/ivik-alpha"
J() { python3 -c "import json,sys;r=json.load(sys.stdin);print($1)"; }
st() { $A status --json | J "r['result']['store']['compile_queue'], r['result']['neural']['state'], (r['result']['neural']['cache'] or {}).get('artifacts')"; }
$A start --wait-ready --timeout 300 --json | J "r['result']['status']['neural']['state'], r['result']['status']['neural']['error']"
add() { $A add --json --origin automatic "$@" | J "r['result']['outcome']"; }
add "Marlo Venn's favourite tea is smoked lapsang." --kind preference --subject "Marlo Venn" --attribute "favourite tea" --value "smoked lapsang" --observed-at 2026-03-01 --source-ref c1
add "Marlo Venn lived in Quessel." --subject "Marlo Venn" --attribute home --value Quessel --valid-from 2019-05-01 --observed-at 2026-01-10 --source-ref c2
add "Marlo Venn moved to Harrowby in June 2026." --subject "Marlo Venn" --attribute home --value Harrowby --valid-from 2026-06-01 --observed-at 2026-06-15 --source-ref c3
add "Perhaps Ilsa Venn works as a lighthouse keeper." --subject "Ilsa Venn" --attribute job --value "lighthouse keeper" --modality hedged --observed-at 2026-02-01 --source-ref c4
add "Ilsa Venn's boat is called the Gannet." --subject "Ilsa Venn" --attribute boat --value Gannet --observed-at 2026-02-01 --source-ref c5
add "Ilsa Venn's boat is called the Tern." --subject "Ilsa Venn" --attribute boat --value Tern --observed-at 2026-02-01 --source-ref c6
add "Ilsa Venn is Marlo Venn's sister." --observed-at 2026-01-01 --source-ref c7

echo "--- interruption: 20 more memories, stop at once, restart"
for i in $(seq 1 20); do echo "{\"text\": \"Filler note number $i about the harbour at Quessel.\", \"source\": {\"ref\": \"f$i\"}}"; done > $D/filler.jsonl
$A add --json --file $D/filler.jsonl | J "len(r['result']['results'])"
st; $A stop; echo "queue at rest:"; sqlite3 $D/data/store.db "select state,count(*) from compile_queue group by state" 2>/dev/null || python3 -c "
import sqlite3;print(sqlite3.connect('$D/data/store.db').execute('select state,count(*) from compile_queue group by state').fetchall())"
$A start --wait-ready --timeout 300 >/dev/null
for i in $(seq 1 120); do q=$($A status --json | J "r['result']['store']['compile_queue']"); case "$q" in *pending*|*running*) sleep 1;; *) break;; esac; done
echo "after restart:"; st

q() { echo "=== $*"; $A query --mode compare --as-of 2026-12-01 "$@" ; echo; }
q "What is Marlo Venn's favourite tea?" --subject "Marlo Venn" --attribute "favourite tea"
q "Where does Marlo Venn live?" --subject "Marlo Venn" --attribute home
q "Where did Marlo Venn live in 2024?" --subject "Marlo Venn" --attribute home --at 2024-01-01
q "What is Ilsa Venn's job?" --subject "Ilsa Venn" --attribute job
q "What is Ilsa Venn's boat called?" --subject "Ilsa Venn" --attribute boat
q "Why did Marlo Venn move to Quessel last year?" --subject "Marlo Venn" --attribute home --presumed Quessel
q "What is Marlo Venn's favourite ice cream?"
q "Who is Marlo Venn's sister?"

echo "--- forgetting"
TEA=$($A list --json --subject "Marlo Venn" --attribute "favourite tea" | J "r['result']['memories'][0]['id']")
ls $D/data/artifacts | grep -c "^$TEA" ; $A delete $TEA; echo "artifacts left for it: $(ls $D/data/artifacts | grep -c "^$TEA")"
$A query --mode neural "What is Marlo Venn's favourite tea?" --json | J "r['result']['reader']['answer'], r['result']['reader']['delivered']"
$A doctor | grep -E "artifacts|neural|healthy"
$A status --json | J "'rss_mib', r['result']['rss_mib'], r['result']['neural']['counters'], r['result']['counters']"
nvidia-smi --query-compute-apps=pid,process_name --format=csv,noheader
$A stop
echo DONE
