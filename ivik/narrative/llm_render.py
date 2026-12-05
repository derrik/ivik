"""Optional LLM rendering of source claims, with fidelity checks and replay.

The fidelity check is lexical. It rejects what it can detect; passing it is not
proof that a document expresses its claims faithfully (see ``audit.md``).
"""

import hashlib
import json
import os
import re

from ivik.render.base import corpus_hash

PROVIDERS = ("mock", "anthropic-messages", "openai-chat")
MAX_OUTPUT_TOKENS = 1024
TIMEOUT_SECONDS = 120

SYSTEM_PROMPT = "You write short in-world documents that state given facts exactly."

HEDGES = re.compile(
    r"\b(not|never|may|might|perhaps|reportedly|allegedly|rumoured)\b", re.I)
_YEAR = re.compile(r"\byear\s+(\d+)", re.I)
_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")


class LLMRenderError(ValueError):
    """User-facing rendering, archive or replay failure."""


# -- input ------------------------------------------------------------------

def _text(value):
    return isinstance(value, str) and bool(value.strip())


def load_claims(path):
    """Read and validate a claims FILE."""
    try:
        with open(path, "rb") as handle:
            data = json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise LLMRenderError("cannot read claims: %s" % exc)

    def need(condition, what):
        if not condition:
            raise LLMRenderError("invalid claims file: %s" % what)

    need(isinstance(data, dict), "not an object")
    known = data.get("known_entities")
    need(isinstance(known, list) and all(map(_text, known)), "known_entities")
    documents = data.get("documents")
    need(isinstance(documents, list) and documents, "documents")
    seen = set()
    for document in documents:
        need(isinstance(document, dict), "document")
        name = document.get("id")
        need(isinstance(name, str) and _ID.match(name), "document id")
        need(name not in seen, "duplicate document id")
        seen.add(name)
        need(_text(document.get("genre")), "genre")
        need(type(document.get("year")) is int, "year")
        claims = document.get("claims")
        need(isinstance(claims, list) and claims, "claims")
        for claim in claims:
            need(isinstance(claim, dict), "claim")
            need(all(_text(claim.get(k))
                     for k in ("id", "subject", "predicate", "object")), "claim fields")
            need(claim.get("year") is None or type(claim["year"]) is int, "claim year")
    return data


def load_mock_script(path):
    try:
        with open(path, "rb") as handle:
            script = json.loads(handle.read().decode("utf-8"))
    except (OSError, ValueError) as exc:
        raise LLMRenderError("cannot read mock script: %s" % exc)
    if not isinstance(script, list) or not all(isinstance(s, str) for s in script):
        raise LLMRenderError("mock script must be a JSON list of strings")
    return script


# -- fidelity ---------------------------------------------------------------

def _mark_names(text, names):
    """Replace each name mention by a ``\\x00<index>\\x00`` marker.

    Matching is longest-first on whole words, so a name inside a longer name is
    not a mention, and punctuation inside a name does not end a sentence.
    """
    order = sorted(range(len(names)), key=lambda i: (-len(names[i]), names[i]))
    if not order:
        return text
    pattern = "|".join(
        r"(?P<n%d>(?<!\w)%s(?!\w))"
        % (i, r"\s+".join(map(re.escape, names[i].split()))) for i in order)
    return re.sub(pattern, lambda m: "\x00%s\x00" % m.lastgroup[1:], text)


def check(response, claims, known_entities):
    """The first applicable rejection reason, or None when admissible."""
    names = []
    for name in [c[k] for c in claims for k in ("subject", "object")] + known_entities:
        name = " ".join(name.split())
        if name not in names:
            names.append(name)
    marked = _mark_names(response.replace("\x00", " "), names)
    sentences = [(s, {int(i) for i in re.findall("\x00(\\d+)\x00", s)})
                 for s in re.split(r"[.!?]+", marked)]
    claim_sentences = []
    for claim in claims:
        pair = {names.index(" ".join(claim[k].split())) for k in ("subject", "object")}
        found = [s for s, mentioned in sentences if pair <= mentioned]
        if not found:
            return "omitted_claim"
        claim_sentences.extend(found)
    years = {c["year"] for c in claims if c.get("year") is not None}
    if {int(y) for y in _YEAR.findall(response)} != years:
        return "wrong_date"
    allowed = {" ".join(c[k].split()) for c in claims for k in ("subject", "object")}
    if any(names[i] not in allowed for _, mentioned in sentences for i in mentioned):
        return "added_entity"
    # Names are masked, so a character called "May" is not read as a hedge.
    if any(HEDGES.search(re.sub("\x00\\d+\x00", " ", s)) for s in claim_sentences):
        return "ambiguous"
    return None


# -- rendering --------------------------------------------------------------

def build_prompt(document):
    lines = [
        SYSTEM_PROMPT, "",
        "Write a %s dated year %d that states every claim below."
        % (document["genre"], document["year"]),
        "Name the subject and object of each claim in the same sentence.",
        "Write each claim's year as 'year <n>' and mention no other year.",
        "Add no other facts or names. Do not hedge or negate.",
        "Reply with the body text only.", "", "Claims:"]
    lines.extend("- %s" % _claim_text(c) for c in document["claims"])
    return "\n".join(lines)


def _claim_text(claim):
    text = "%s %s %s" % (claim["subject"], claim["predicate"], claim["object"])
    if claim.get("year") is not None:
        text += " (year %d)" % claim["year"]
    return text


def mock_complete(script):
    """A completion function consuming one scripted response per call."""
    responses = iter(script)

    def complete(prompt):
        try:
            response = next(responses)
        except StopIteration:
            raise LLMRenderError("mock script exhausted")
        return response, len(prompt.split()), len(response.split()), "ok"
    return complete


def live_complete(broker, model):
    """A completion function calling a live provider through the broker."""
    def complete(prompt):
        user = prompt[len(SYSTEM_PROMPT):].lstrip("\n")
        reply = broker.call({"model": model, "system": SYSTEM_PROMPT,
                             "messages": [{"role": "user", "content": user}],
                             "max_output_tokens": MAX_OUTPUT_TOKENS,
                             "temperature": None}, TIMEOUT_SECONDS)
        response = reply.get("response")
        if not response:
            raise LLMRenderError("provider call failed: %s" % reply.get("error"))
        return (response.get("text") or "", response.get("input_tokens"),
                response.get("output_tokens"),
                "refusal" if response.get("refusal") else "ok")
    return complete


def _cost(input_tokens, output_tokens, prices):
    if None in prices or input_tokens is None or output_tokens is None:
        return None
    return (input_tokens * prices[0] + output_tokens * prices[1]) / 1e6


def _document_text(document, response):
    return "# %s %s\nYear: %d\n\n%s\n" % (
        " ".join(document["genre"].split()), document["id"], document["year"],
        response.strip())


def render(data, complete, provider, model, max_attempts, prices, attempts):
    """Render every document; append each attempt to ``attempts`` as it happens.

    Returns ``(admitted {file name: text}, [(document, attempts, reason)])``.
    """
    admitted, outcomes = {}, []
    settings = {"max_attempts": max_attempts, "max_output_tokens": MAX_OUTPUT_TOKENS,
                "temperature": None}
    for document in data["documents"]:
        prompt = build_prompt(document)
        for number in range(1, max_attempts + 1):
            response, tokens_in, tokens_out, status = complete(prompt)
            # A refusal is not a document; it states none of the claims.
            reason = ("omitted_claim" if status == "refusal" else
                      check(response, document["claims"], data["known_entities"]))
            attempts.append({
                "document": document["id"], "attempt": number, "provider": provider,
                "model": model, "settings": settings, "claims": document["claims"],
                "prompt": prompt, "response": response, "valid": reason is None,
                "reason": reason, "input_tokens": tokens_in,
                "output_tokens": tokens_out,
                "cost_usd": _cost(tokens_in, tokens_out, prices)})
            if reason is None:
                admitted[document["id"] + ".md"] = _document_text(document, response)
                break
        outcomes.append((document, number, reason))
    return admitted, outcomes


def totals(attempts, outcomes, prices):
    rejected = sum(1 for _, _, reason in outcomes if reason is not None)
    tokens_in = sum(a["input_tokens"] or 0 for a in attempts)
    tokens_out = sum(a["output_tokens"] or 0 for a in attempts)
    costs = [a["cost_usd"] for a in attempts]
    return {
        "admitted": len(outcomes) - rejected, "rejected": rejected,
        "attempts": len(attempts),
        "rejection_rate": (sum(not a["valid"] for a in attempts) / len(attempts)
                           if attempts else 0.0),
        "input_tokens": tokens_in, "output_tokens": tokens_out,
        "cost_usd": None if None in prices or None in costs else sum(costs)}


def summary_lines(outcomes, total):
    lines = []
    for document, number, reason in outcomes:
        if reason is None:
            lines.append("DOCUMENT %s admitted attempts=%d" % (document["id"], number))
        else:
            lines.append("DOCUMENT %s rejected attempts=%d reason=%s"
                         % (document["id"], number, reason))
    cost = "n/a" if total["cost_usd"] is None else "%.6f" % total["cost_usd"]
    lines.append(
        "RENDERED admitted=%d rejected=%d attempts=%d rejection_rate=%.3f "
        "input_tokens=%d output_tokens=%d cost_usd=%s"
        % (total["admitted"], total["rejected"], total["attempts"],
           total["rejection_rate"], total["input_tokens"], total["output_tokens"], cost))
    return lines


# -- archive ----------------------------------------------------------------

def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _write(path, data):
    with open(path, "wb") as handle:
        handle.write(data)


def _audit(outcomes, sample):
    lines = [
        "# Human audit", "",
        "The automated fidelity check is lexical and fallible; passing it is not "
        "proof of fidelity.", "",
        "For each sampled document, read corpus/<id>.md. Tick a claim only if the "
        "text states it with the right names, relationship and year. Note any "
        "added, ambiguous or incorrect statement."]
    chosen = [d for d, _, reason in outcomes if reason is None][:sample]
    for document in chosen:
        lines.extend(["", "## %s" % document["id"], ""])
        lines.extend("- [ ] %s: %s" % (c["id"], _claim_text(c))
                     for c in document["claims"])
        lines.append("- [ ] no other claim is added")
    return "\n".join(lines) + "\n"


def attempts_bytes(attempts):
    return "".join(json.dumps(a, sort_keys=True) + "\n" for a in attempts).encode("utf-8")


def write_archive(out_dir, admitted, outcomes, attempts, total, sample):
    corpus = os.path.join(out_dir, "corpus")
    os.makedirs(corpus, exist_ok=True)
    files = {}
    for name, text in sorted(admitted.items()):
        data = text.encode("utf-8")
        _write(os.path.join(corpus, name), data)
        files["corpus/" + name] = _sha(data)
    log = attempts_bytes(attempts)
    _write(os.path.join(out_dir, "attempts.jsonl"), log)
    # audit.md is not hashed: the human auditor ticks its boxes.
    _write(os.path.join(out_dir, "audit.md"), _audit(outcomes, sample).encode("utf-8"))
    manifest = {"files": files, "attempts_sha256": _sha(log), "totals": total,
                "corpus_sha256": corpus_hash(admitted)}
    _write(os.path.join(out_dir, "manifest.json"),
           (json.dumps(manifest, indent=2, sort_keys=True) + "\n").encode("utf-8"))


def replay(archive, out_dir):
    """Verify ``archive`` against its manifest and rewrite ``out_dir``/corpus."""
    def read(name):
        try:
            with open(os.path.join(archive, name), "rb") as handle:
                return handle.read()
        except OSError:
            raise LLMRenderError("archive does not match manifest: %s" % name)

    def mismatch(name):
        raise LLMRenderError("archive does not match manifest: %s" % name)

    if not os.path.isfile(os.path.join(archive, "manifest.json")):
        raise LLMRenderError("archive not found: %s" % archive)
    try:
        manifest = json.loads(read("manifest.json").decode("utf-8"))
        files = dict(manifest["files"])
        log_hash = manifest["attempts_sha256"]
        corpus_digest = manifest["corpus_sha256"]
    except (ValueError, KeyError, TypeError):
        mismatch("manifest.json")
    if _sha(read("attempts.jsonl")) != log_hash:
        mismatch("attempts.jsonl")
    documents = {}
    for name, digest in sorted(files.items()):
        base = name[len("corpus/"):]
        if not (name.startswith("corpus/") and base.endswith(".md") and _ID.match(base)):
            mismatch("manifest.json")
        data = read(name)
        if _sha(data) != digest:
            mismatch(name)
        documents[base] = data.decode("utf-8")
    corpus = os.path.join(archive, "corpus")
    for entry in sorted(os.listdir(corpus) if os.path.isdir(corpus) else []):
        if entry not in documents:
            mismatch("corpus/" + entry)
    if corpus_hash(documents) != corpus_digest:
        mismatch("manifest.json")
    target = os.path.join(out_dir, "corpus")
    os.makedirs(target, exist_ok=True)
    for name, text in documents.items():
        _write(os.path.join(target, name), text.encode("utf-8"))
    return ["REPLAY documents=%d corpus=%s" % (len(documents), corpus_digest)]
