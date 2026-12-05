"""005D audit 6a: are control (V3) and A/C (natural) questions equivalent?

Usage: python3 paraphrase.py OUT_JSON STUDY_DIR [...]
Own regexes for both wordings (the natural forms were transcribed from
ivik/narrative/paired.py; nothing is imported from ivik). Each question is
reduced to (relation chain, entity name, year or None); pairs (via
private/mapping.json) must agree. Also checks that B/C/B-delayed/C-delayed
questions are byte-identical to control/A, and that public question files
carry the same ids, as_of and category across the pair.
"""
import collections, json, os, re, sys

N = r"(?P<x>.+?)"
V3 = [
    (r"In which settlement does the leader of the %s system live\?" % N, "system.leader.residence"),
    (r"In which settlement does %s live\?" % N, "residence"),
    (r"Where does %s currently reside\?" % N, "residence"),
    (r"In which star system is the settlement where %s lives\?" % N, "residence.planet.system"),
    (r"Which faction controls the settlement where %s lives\?" % N, "residence.control"),
    (r"Which faction controls the %s system\?" % N, "system.control"),
    (r"Which faction (?:controls|holds control of) %s\?" % N, "control"),
    (r"Who leads the settlement %s\?" % N, "settlement.leader"),
    (r"(?:Who leads|Which person is the leader of) the %s\?" % N, "leader"),
    (r"What (?:is the occupation of|does) %s(?: do for a living)?\?" % N, "occupation"),
    (r"(?:What is the climate of|Which climate does the planet) %s(?: have)?\?" % N, "climate"),
    (r"(?:What type of star does the|Which kind of star is at the centre of the) %s system(?: orbit)?\?" % N, "star"),
    (r"Which settlement is located on the planet %s\?" % N, "reverse:located_on"),
    (r"Which star system contains the planet %s\?" % N, "system_of_planet"),
]
NAT = [
    (r"who was at the head of the %s\?" % N, "leader"),
    (r"who was in charge of the settlement %s\?" % N, "settlement.leader"),
    (r"who was in charge of the %s\?" % N, "leader"),
    (r"whom did the %s follow as its leader\?" % N, "leader"),
    (r"where was %s making a home\?" % N, "residence"),
    (r"which settlement did %s call home\?" % N, "residence"),
    (r"where could %s be found living\?" % N, "residence"),
    (r"which faction held sway over the %s system\?" % N, "system.control"),
    (r"under whose control was the %s system\?" % N, "system.control"),
    (r"which faction held sway over %s\?" % N, "control"),
    (r"under whose control was %s\?" % N, "control"),
    (r"which faction was running %s\?" % N, "control"),
    (r"%s had a home settlement; which star system was it in\?" % N, "residence.planet.system"),
    (r"which star system was home to the settlement %s lived in\?" % N, "residence.planet.system"),
    (r"%s had a home settlement; which faction controlled it\?" % N, "residence.control"),
    (r"who had control of the settlement %s called home\?" % N, "residence.control"),
    (r"who headed the settlement of %s\?" % N, "settlement.leader"),
    (r"where did whoever led the %s system make a home\?" % N, "system.leader.residence"),
    (r"the %s system had a leader; which settlement was that person's home\?" % N, "system.leader.residence"),
    (r"what registration code did %s carry\?" % N, "registration_code"),
    (r"under which registration code was %s listed\?" % N, "registration_code"),
    (r"what sort of star lights the %s system\?" % N, "star"),
    (r"around what kind of star does the %s system turn\?" % N, "star"),
    (r"tell me the star type found in the %s system\." % N, "star"),
    (r"what is the weather like on %s\?" % N, "climate"),
    (r"how would you describe conditions on the planet %s\?" % N, "climate"),
    (r"what sort of climate would a visitor meet on %s\?" % N, "climate"),
    (r"what line of work is %s in\?" % N, "occupation"),
    (r"how does %s earn a living\?" % N, "occupation"),
    (r"what is %s's trade\?" % N, "occupation"),
    (r"which star system is the planet %s part of\?" % N, "system_of_planet"),
    (r"where, among the star systems, does %s belong\?" % N, "system_of_planet"),
    (r"what settlement would you find on %s\?" % N, "reverse:located_on"),
    (r"the planet %s hosts which settlement\?" % N, "reverse:located_on"),
]
DATED = re.compile(r"^(?:In year|Looking at year|As things stood in year) (\d+), (.*)$")


def parse(text, forms, dated):
    year = None
    m = dated.match(text)
    if m:
        year, text = int(m.group(1)), m.group(2)
    for pat, rel in forms:
        f = re.fullmatch(pat, text, re.I)
        if f:
            return rel, f.group("x"), year
    return None


def main(out, studies):
    c = collections.Counter(); bad = []; forms = collections.Counter(); unparsed = []
    v3dated = re.compile(r"^As of year (\d+): (.*)$")
    for st in studies:
        pub = os.path.join(st, "public")
        q = {cnd: {x["id"]: x for x in json.load(open(os.path.join(pub, cnd, "questions.json")))}
             for cnd in ("control", "A", "B", "C", "B-delayed", "C-delayed")}
        for a, b in (("control", "B"), ("control", "B-delayed"), ("A", "C"), ("A", "C-delayed")):
            if json.dumps(q[a], sort_keys=True) != json.dumps(q[b], sort_keys=True):
                bad.append((st, "questions_differ", a, b))
        for pair in json.load(open(os.path.join(st, "private", "mapping.json"))):
            qc, qa = q["control"][pair["control"]], q["A"][pair["A"]]
            c["pairs"] += 1
            pc = parse(qc["question"], V3, v3dated)
            pa = parse(qa["question"], NAT, DATED)
            if pc is None or pa is None:
                unparsed.append((st, qc["question"], qa["question"])); continue
            forms[(pc[0], re.sub(r"%s" % re.escape(pa[1]), "X", qa["question"].split(", ", 1)[-1]))] += 1
            yc = pc[2]; ya = pa[2]
            problems = []
            if pc[0] != pa[0]: problems.append("relation")
            if pc[1] != pa[1]: problems.append("entity")
            if yc != ya: problems.append("year_text")
            if (ya is not None and ya != qa["as_of"]) or (yc is not None and yc != qc["as_of"]): problems.append("year_vs_as_of")
            if qc["as_of"] != qa["as_of"]: problems.append("as_of")
            if qc.get("category") != qa.get("category"): problems.append("category")
            if problems:
                bad.append((st, problems, qc["question"], qa["question"]))
            else:
                c["equivalent"] += 1
            if yc is None: c["undated_pairs"] += 1
    res = {"counts": dict(c), "unparsed": unparsed, "non_equivalent": bad,
           "relation_x_natural_form": {"%s | %s" % k: v for k, v in sorted(forms.items())}}
    json.dump(res, open(out, "w"), indent=1)
    print(json.dumps(res["counts"]), "unparsed", len(unparsed), "bad", len(bad))
    for x in (unparsed + bad)[:10]: print(x)

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:])
