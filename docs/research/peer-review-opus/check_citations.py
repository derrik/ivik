"""Check every quoted passage and cited line in the review against its source file (read-only)."""
from audit_paths import ROOT, OUT, WORK
import re,os,sys
R=str(ROOT)+"/"; D=R+"docs/research/"
P={"REPORT":D+"REPORT.md","EXEC":D+"EXECUTIVE-SUMMARY.md","V0":D+"V0-RECOMMENDATION.md",
"s7":R+"samples/experiment-007/runs/heldout/summary.txt","r7":R+"samples/experiment-007/RESULTS.md","p7":R+"samples/experiment-007/PREREGISTRATION.md","pl7":R+"samples/experiment-007/PLAN.md","m7":R+"samples/experiment-007/mechanisms.py","prompt":R+"ivik/llm/prompt.py",
"d8":R+"samples/experiment-008/DESIGN.md","dev8":R+"samples/experiment-008/DEV-FINDINGS.md","ext":R+"samples/experiment-008/r8/external.py","r67":R+"samples/experiment-006.7/RESULTS.md","r5l":R+"samples/experiment-005/005g/llm/RESULTS-LLM.md","r5d":R+"samples/experiment-005/005d/RESULTS.md","t5d":R+"samples/experiment-005/005d/evaluation/analysis/tables-T256.md","r5a":R+"samples/experiment-005/005a/REPORT.md","r4b":R+"samples/experiment-004/004b/REPORT.md","ra1":R+"ivik_alpha/research/probes-alpha1/RESULTS.md","lab":R+"ivik_alpha/research/probes-heldout/LABELS.md"}
T={k:open(v,encoding="utf-8").read().split("\n") for k,v in P.items()}
norm=lambda s:re.sub(r"\s+"," ",re.sub(r"\]\[[^\]]+\]|\[|\]|\*\*|`","",s.replace("’","'").replace("‘","'").replace("“",'"').replace("”",'"').replace("−","-").replace("–","-"))).strip().lower()
C=[ # file, first, last, text that must appear
("p7",78,80,"H-full against L1 and D-ext"),("p7",75,76,"construct check"),("p7",84,85,"V0 minimum set"),("p7",87,91,"H2-H4 verdicts"),("p7",71,71,"raises unsupported answers or lowers decision accuracy"),("V0",17,17,"Individual ingredients have unequal evidence"),("prompt",7,18,"as of the stated year"),
("prompt",7,18,"If you cannot establish the answer, abstain"),("REPORT",220,220,"the whole store"),("REPORT",212,212,"answer-agreement threshold"),("V0",63,63,"failed efficiency"),("V0",63,63,"transfer gap"),("V0",19,19,"Check all relevant versions and rivals"),("s7",29,29,"D-ext     0.731"),("s7",44,44,"D-ext     0.921"),("s7",45,45,"D-ext-qp  0.882"),("s7",50,50,"0.61"),("s7",28,28,"H-full    0.709"),("m7",46,46,"FORMS, NOUN, PREMISE"),
("pl7",84,90,"inside H-full"),("s7",135,139,"0.009 [-0.002, 0.023]"),("s7",150,154,"0.009 [0.004, 0.015]"),("s7",131,134,"0.167 [0.167, 0.167]"),("s7",78,83,"-0.147 [-0.176, -0.115]"),("r4b",58,58,"93.8%"),("r4b",73,73,"24/25"),("r5a",140,146,".923"),("r67",81,81,"| conflict | 70 | 41 | 36 |"),("ra1",120,120,"0/10, base 6/10"),("r7",123,123,"0.04-0.07"),("r7",134,134,"composition 0.93"),("r7",154,156,"0.050"),("r5d",119,121,"-0.694"),("r5d",139,141,"-0.048"),("REPORT",424,424,"entered Git together for each suite"),("REPORT",95,95,"6/25"),("REPORT",342,342,"55.2 GPU-hours"),("REPORT",269,269,"The caller supplied the keys"),("REPORT",275,275,"counts restatements"),("REPORT",381,381,"did not exercise extraction truth"),
("REPORT",15,15,"presenting a hit in its exchange improves access to annotated messages"),("REPORT",15,15,"an important cost in missed answers"),("REPORT",371,371,"The result most directly transferable to conversation retrieval"),
("REPORT",371,371,"complementary failure modes"),("REPORT",34,34,"retained negative and inconclusive results"),("REPORT",128,128,"diagnoses a dependence on headings"),("REPORT",128,128,"remain a separate question"),
("REPORT",208,208,"detectable"),("REPORT",235,235,"Against baseline it improved decisions by +0.139 [+0.116, +0.161] and cut unsupported answers by -0.200"),("REPORT",237,237,"The recommendation under the prespecified decision rule for answering was a reader with deterministic verification"),
("REPORT",243,243,"All five met that rule"),("REPORT",253,253,"cannot independently establish that these rules suit every domain"),("REPORT",257,257,"0.081"),("REPORT",259,259,"0.591"),("REPORT",293,293,"no independent human reference"),("REPORT",303,303,"no test questions, gold messages or per-question results informed development"),("REPORT",311,311,"All passed"),
("REPORT",152,152,"+0.114"),("REPORT",154,154,"unresolved"),("REPORT",154,154,"+0.073"),("REPORT",144,144,"0.933"),("REPORT",144,144,"0.911"),
("EXEC",15,15,"7.9%"),("EXEC",15,15,"30.6%"),("V0",9,9,"source evidence plus a bounded assessment"),("V0",28,28,"mark the assessment as unavailable"),("V0",32,32,"The following rules each earned inclusion by ablation on the tested contract"),
("V0",50,50,"time"),("V0",50,50,"cited support"),("V0",52,52,"opt-in"),("V0",54,54,"unmeasured"),("V0",56,56,"when relations and identities are dependable"),("V0",73,73,"strongest evidence"),("V0",73,73,"production-ready"),
("dev8",121,122,"Most of that gain is available without IVIK"),("dev8",73,73,"IVIK, from 007's H6"),("d8",54,56,"adds 15-30"),("d8",54,56,"points on the coding-agent sets"),("d8",156,159,"IVIK 007's H6 lesson"),
("r7",196,197,"has nearly the same safety"),("r5l",199,199,"Stores lose on corrections, even the gold store"),("r5l",199,204,"a packaging or selection weakness, not an extraction one"),("r5d",257,259,"Repairing extraction would not restore the Pathfinder's lead at T256"),("r5d",324,324,"not over lexical retrieval"),
("m7",466,466,"as_of"),("m7",379,380,"that show why it is not established"),("lab",19,19,"The user spot-checks a random sample"),("m7",57,58,"96"),("m7",57,58,"600")]
bad=0
for f,a,b,t in C:
    ok=norm(t) in norm(" ".join(T[f][a-1:b]))
    if not ok:
        bad+=1; where=[i+1 for i in range(len(T[f])) if norm(t) in norm(" ".join(T[f][i:i+3]))]
        print("MISMATCH",f,a,b,repr(t),"-> found near lines",where[:4])
print(len(C),"citations checked,",bad,"mismatches")
rv=open(D+"PEER-REVIEW-OPUS.md",encoding="utf-8").read(); body=re.sub(r"^\[[^\]]+\]:.*$","",rv,flags=re.M)
refs=dict(re.findall(r"^\[([^\]]+)\]:\s*(\S+)",rv,flags=re.M)); used=set(re.findall(r"\]\[([^\]]+)\]",body)); print("refs undefined",used-set(refs),"unused",set(refs)-used)
for k,u in list(refs.items())+[("inline",u) for u in re.findall(r"\]\((?!http)([^)#]+)\)",body)]:
    if not os.path.exists(os.path.normpath(os.path.join(D,u))): print("BROKEN LINK",k,u)
print("words",len(re.findall(r"\w+",body)))
sys.exit(bool(bad))
