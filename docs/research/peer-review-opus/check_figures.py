"""Tie each derived or reviewer-computed number in the review to its exact place in fresh output or an archive file."""
from audit_paths import ROOT, OUT, WORK
import re
O=str(OUT)+"/"; R=str(ROOT)+"/"
o=lambda f:open(O+f+".txt",encoding="utf-8").read(); a=lambda p:open(R+p,encoding="utf-8").read().replace("−","-")
a3,g1,a5,e1,a1,a2,a4=[o(x) for x in ("a3_recompute","g1_percorpus","a5_overlap_excl","e1_c4c1","a1_frames_gold","a2_frames_dedupe","a4_chars_overlap")]
c1,d1,f1,b1,b2,g2,g4,g5=[o(x) for x in ("c1_0067","d1_005g2","f1_alpha1","b1_007","b2_007_gate","g2_007","g4_gate_detail","g5_store")]
def sect(t,start,end=None):
    i=t.index(start); return t[i:(t.index(end,i+1) if end else None)]
H1,H2,H3=sect(a5,"\nH1\n","\nH2\n"),sect(a5,"\nH2\n","\nH3\n"),sect(a5,"\nH3\n")
L1,L2,L3=sect(a3,"  H1 per-corpus","  H2 per-corpus"),sect(a3,"  H2 per-corpus","  H3 per-corpus"),sect(a3,"  H3 per-corpus","By structural role")
K2E=sect(g1,"== C5+K2E - C5+E","== C5+E - X-funes"); EF=sect(g1,"== C5+E - X-funes","== C5+K2E - X-funes"); LK=sect(g1,"== C5+L1E - C5+E")
T5=a("samples/experiment-005/005d/evaluation/analysis/tables-T256.md"); tab=a("samples/experiment-006.7/RESULTS.md")
tests=[
("E +.055, window +.035", "+0.0552 [+0.0341,+0.0780]" in a3 and "+0.0351 [+0.0136,+0.0580]" in e1 and .60<.0351/.0552<.667),
("H2 survives regroup, overlap, every corpus drop", "gold session  +0.0552 [+0.0336,+0.0787]" in a3 and "n=291 +0.0550 [+0.0310,+0.0815]" in H2 and all(float(x)>0 for x in re.findall(r"without \S+\s+\+\d\.\d+ \[([+-]\d\.\d+)",L2))),
("funes 347 vs 345, +.042 [.011,.074]", "found@8 347->345" in EF and "+0.0423 [+0.0111,+0.0740]" in EF),
("frames 89.0% of 5,408; pi 99.2%", "TOTAL 5408 4812 89.0%" in a2 and "794 (99.2%)" in a2),
("chars 16,029 vs 27,383", "mean 16029 vs 27383" in a4),
("per-corpus table H1", all(x in L1 for x in ("0.0967","0.032","-0.004","-0.0667","0.03)"))),
("per-corpus table H2", all(x in L2 for x in ("0.0617","0.092","0.0333","0.088"))),
("per-corpus table H3", all(x in L3 for x in ("0.005","-0.002","0.048","0.0111"))),
("drop funes H1/H2/H3", "funes-memory               +0.0179 [-0.0142,+0.0500]" in L1 and "funes-memory               +0.0522 [+0.0281,+0.0797]" in L2 and "funes-memory               +0.0269 [+0.0059,+0.0485]" in L3),
("drop pi H1/H2/H3", "pi-sessions  +0.0465 [+0.0120,+0.0810]" in L1 and "pi-sessions  +0.0438 [+0.0217,+0.0683]" in L2 and "pi-sessions  +0.0104 [-0.0085,+0.0288]" in L3),
("drop swe-zh H3 +.016 [-.002,+.033]", "swe-chat-zh                +0.0160 [-0.0018,+0.0331]" in L3),
("H1 falls >half, H3 about half", 1-.0179/.0423>.5 and .45<1-.0104/.0201<.55),
("claims on E without funes +.018 [-.015,+.052]", "without funes-memory         n=268 +0.0179 [-0.0150,+0.0521]" in K2E),
("H1 by budget p", all(x in a4 for x in ("@2k +53 -34 net +19 McNemar p=0.053","@4k +43 -36 net +7 McNemar p=0.500","@8k +41 -28 net +13 McNemar p=0.148","@16k +36 -13 net +23 McNemar p=0.001","@32k +26 -6 net +20 McNemar p=0.001"))),
("overlap 34 messages, 97 sessions", 32+2==34 and 83+2+12==97 and "session  83 exchange  39 any gold msg  32" in a5 and "session  12 exchange   6 any gold msg   2" in a5 and "session   2 exchange" in a5),
("overlap-free H1 .035 H2 .055 H3 .027, CIs>0", "n=291 +0.0351 [+0.0027" in H1 and "n=291 +0.0550 [+0.0310" in H2 and "n=291 +0.0268 [+0.0071" in H3),
("gold roles 350/388 = 90%", "'260 (67.0%)'" in a1 and "'90 (23.2%)'" in a1 and round(350/388*100)==90),
("role shares 28% to 55%", all(x in a1 for x in ("(16.8%)","(10.9%)","(30.1%)","(25.3%)")) and round(16.8+10.9)==28 and round(30.1+25.3)==55),
("other roles n=38 -.016 [-.053,+.026]; 2 tool", "n= 38 -0.0158 [-0.0526,+0.0263]" in a3 and "'other (tool)': '2 (0.5%)'" in a1),
("fusion +.003 [-.016,+.022], 294=294, 13/13", "+0.0031 [-0.0155,+0.0221]" in e1 and "294->294 (+13/-13)" in e1),
("reranker +.109 [.076,.142]; links pi -.046 [.010,.088]", "+0.1088 [+0.0764,+0.1419]" in e1 and "-0.0460 [-0.0880,-0.0100]" in LK),
("corrections local 36/42/23/24, sonnet 40/44/23, delivery 42/50/25/26", "local bm25/bge/store/gold [36, 42, 23, 24]   sonnet bm25/bge/store [40, 44, 23]" in d1 and "factual 25/50 vs 42/50" in d1 and "factual 26/50 vs 50/50" in d1),
("sonnet +.114 [.029,.186] elsewhere, -.340", "+0.114 boot95 [+0.029,+0.186]" in d1 and "23/50 vs 40/50  diff -0.340" in d1),
("concern 2 rows", "0.888 [0.870,0.907] unsupported=0.017" in b2 and "over_abstention=0.228" in b2 and "'decision': '0.921" in g5 and "'decision': '0.882" in g5 and "'decision': '0.731" in g5),
("gate 43/43/41, 8/8", all(x in g4 for x in ("answerable 43","value correct 43","contains the answer 41","non-answerable 8\n","also withhold 8"))),
("gate share about a third; all accuracy loss", .30<.078/.227<.37 and .888>=.887),
("year-4 example: year 0 plus two year-6 citations", "year 4, who heads the Fishofaer Concord" in g4 and '["doc-0013.md", 0,' in g4 and g4.split("EX")[1].count('"doc-0016.md", 6')==2),
("verified reader, model parser .015 vs .073", "H-full, LLM question parser       0.857 [0.827,0.885]     0.015" in b1 and "D-ext-qp                          0.867 [0.848,0.888]     0.073" in b1),
("residual errors 8/80, 14/80", "'conflict': 8," in b1 and "'conflict': 14," in b1),
("contract groups 131->42, 32->25", 58+43+30==131 and 14+22+6==42 and 5+12+15==32 and 6+5+14==25 and "{'hedged': 58, 'conflict': 43, 'absent': 5, 'before': 30, 'link_removed': 12, 'false_premise': 15}" in b1 and "{'hedged': 14, 'conflict': 22, 'absent': 6, 'before': 6, 'link_removed': 5, 'false_premise': 14}" in b1),
("wrong values 9.3/7.7/3.1", all(x in b1 for x in ("0.093 [0.067","0.077 [0.058","0.031 [0.013"))),
("H4 t interval -.033 [-.074,+.008]", "'-0.033 [-0.074,+0.008]'" in g2),
("006.7 24-doc CF [-.027,+.002]", "-0.013 [-0.025, -0.001]  t(11) 95% [-0.027,+0.002]" in c1),
("efficiency 4/12, 8/12, p95 1/12; without oracle 2/12", "gpu4         ratio<=0.8: 4/12   p95 ok 1/12" in c1 and "gpu4+host32  ratio<=0.8: 8/12" in c1 and "gpu4         ratio<=0.8: 4/12   p95 ok 2/12" in c1),
("48-doc loss: conflict 29 of 54", (70-41)/(29+9+6+6+4+0)>.5 and "| conflict | 70 | 41 | 36 |" in tab),
("Alpha.1 -24.7 [-34.1,-15.3]; -2.1 [-7.5,+3.3]; 171 vs 175", "world t(4) [-34.1,-15.3]" in f1 and "world t(4) [-7.5,+3.3]" in f1),
("005D perfect extraction rows", "`graph-h2+hash+path`: 1.000 / 0.000 / 0.667 / 0.762 | 0.944 / 0.000 / 0.694 / 0.735; multi-hop 1.000 / 0.000 / 0.110 / 0.170" in T5 and "0.748 / 0.748 / 0.798" in T5 and "0.692 / 0.692 / 0.758; multi-hop 0.000 / 0.120 / 0.120 / 0.190" in T5 and "0.731 / 0.796" in T5 and "0.140 / 0.290" in T5),
]
bad=[n for n,ok in tests if not ok]
print(len(tests),"groups checked; failures:",bad)
v=re.findall(r"^  (\S+)\s+n= 10 \[(.*?)\]",f1,flags=re.M); cols=list(zip(*[[int(x) for x in r.split(",")] for _,r in v])); print("Alpha.1 totals of 190 (base text, roles text, values text, base c2, values c2, values untrained):",[sum(c) for c in cols])
raise SystemExit(bool(bad))
