"""Resolve every manuscript link in Git and compare the decimals in the PDF with the Markdown (read-only)."""
from audit_paths import ROOT, OUT, WORK
import re,subprocess,collections
D=str(ROOT)+"/docs/research/"; files=["REPORT.md","EXECUTIVE-SUMMARY.md","V0-RECOMMENDATION.md"]
defs=collections.Counter(); bad=[]; specs=[]; used_undefined=[]; 
for f in files:
    t=open(D+f,encoding="utf-8").read()
    d=dict(re.findall(r"^\[([^\]]+)\]:\s*(\S+)",t,flags=re.M)); body=re.sub(r"^\[[^\]]+\]:.*$","",t,flags=re.M)
    use=set(re.findall(r"\]\[([^\]]+)\]",body)); used_undefined+= [(f,u) for u in use if u not in d]; unused=[k for k in d if k not in use and f"[{k}]" not in body]
    print(f, "defined",len(d),"used",len(use),"undefined",len(use-set(d)),"unused",len(unused))
    for k,u in d.items():
        m=re.match(r"https://github\.com/[^/]+/[^/]+/(blob|tree|commit)/([0-9a-f]{40})/?(.*)$",u)
        if not m: bad.append((f,k,u)); continue
        kind,sha,path=m.groups(); defs[kind]+=1; specs.append((f,k,sha+(":"+path.split("#")[0] if kind!="commit" else "^{commit}"),kind))
out=subprocess.run(["git","-C",str(ROOT),"cat-file","--batch-check"],input="\n".join(s[2] for s in specs)+"\n",capture_output=True,text=True).stdout.strip().split("\n")
miss=[(s,o) for s,o in zip(specs,out) if "missing" in o or "ambiguous" in o]
wrong=[(s,o) for s,o in zip(specs,out) if (s[3]=="blob" and " blob " not in o) or (s[3]=="tree" and " tree " not in o)]
print("links",sum(defs.values()),dict(defs),"non-matching",len(bad),"missing",len(miss),"wrong type",len(wrong)); print(miss[:3],bad[:3])
subprocess.run(["pdftotext","-layout",D+"IVIK-Research.pdf",str(WORK)+"/print.txt"],check=True)
norm=lambda s:s.replace("−","-").replace("–","-").replace("\u00a0"," ")
md=norm(" ".join(re.sub(r"^\[[^\]]+\]:.*$","",open(D+f,encoding="utf-8").read(),flags=re.M) for f in files)); pdf=norm(open(str(WORK)+"/print.txt",encoding="utf-8").read())
num=lambda s:set(re.findall(r"(?<![\w.])[+-]?\d[\d,]*\.?\d*%?",s))
a,b=num(md),num(pdf); dec=lambda S:sorted(x for x in S if "." in x.strip(".") )
print("decimals only in MD:",dec(a-b)[:25]); print("decimals only in PDF:",dec(b-a)[:25])
