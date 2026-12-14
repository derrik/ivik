"""``ivik-alpha demo``: a guided run on an isolated, fictional memory.

Starts a separate instance (its own store under
``~/.local/share/ivik-alpha/demo``, wiped first; port 8098; telemetry
instance ``demo``), walks through the query modes and epistemic outcomes
with real CPU inference, demonstrates forgetting, and stops the
instance. The user's real store is never touched.
"""

import json
import os
import shutil
import subprocess
import sys
import textwrap
import time

from ivik_alpha import config

LIMITS = """\
What this demo is and is not:
  * Fictional memories only, in a throwaway store. Real inference: the
    Qwen3-4B reader on CPU; neural delivery uses the Experiment 006.7 C2
    compiler.
  * Epistemic status comes from a deterministic contract over the
    structure the caller supplied (subject, attribute, value, modality,
    dates). It is not the model's judgement and not its confidence.
  * The reader's answers are shown as given; verification reports
    problems but never rewrites an answer.
  * Neural delivery is faster to the first token but, on the probes run
    so far, less accurate than text. One example proves nothing either
    way.
"""

MEMORIES = [
    dict(text="Marlo Venn's favourite tea is smoked lapsang.",
         kind="preference", subject="Marlo Venn", attribute="favourite tea",
         value="smoked lapsang", observed_at="2026-03-01",
         source={"system": "demo", "ref": "chat-12/msg-4"}),
    dict(text="Marlo Venn lived in Quessel.", subject="Marlo Venn",
         attribute="home", value="Quessel", valid_from="2019-05-01",
         observed_at="2026-01-10", source={"system": "demo", "ref": "c2"}),
    dict(text="Marlo Venn moved to Harrowby in June 2026.",
         subject="Marlo Venn", attribute="home", value="Harrowby",
         valid_from="2026-06-01", observed_at="2026-06-15",
         source={"system": "demo", "ref": "c3"}),
    dict(text="Perhaps Ilsa Venn works as a lighthouse keeper.",
         subject="Ilsa Venn", attribute="job", value="lighthouse keeper",
         modality="hedged", observed_at="2026-02-01",
         source={"system": "demo", "ref": "c4"}),
    dict(text="Ilsa Venn's boat is called the Gannet.", subject="Ilsa Venn",
         attribute="boat", value="Gannet", observed_at="2026-02-01",
         source={"system": "demo", "ref": "c5"}),
    dict(text="Ilsa Venn's boat is called the Tern.", subject="Ilsa Venn",
         attribute="boat", value="Tern", observed_at="2026-02-01",
         source={"system": "demo", "ref": "c6"}),
    dict(text="Marlo Venn's sister is Ilsa Venn.", subject="Marlo Venn",
         attribute="sister", value="Ilsa Venn", observed_at="2026-01-01",
         source={"system": "demo", "ref": "c7"}),
    dict(text="In March 2026 Marlo Venn decided to stop drinking coffee.",
         kind="decision", subject="Marlo Venn", attribute="coffee",
         value="stopped", valid_from="2026-03-01", observed_at="2026-03-02",
         source={"system": "demo", "ref": "c8"}),
]


class Demo:
    def __init__(self, port, as_json, neural):
        self.as_json = as_json
        self.neural = neural
        self.log = []
        self.dir = os.path.join(config.HOME, ".local", "share", "ivik-alpha",
                                "demo")
        self.env = dict(os.environ, IVIK_ALPHA_CONFIG=os.path.join(
            self.dir, "none.json"), IVIK_ALPHA_DATA_DIR=os.path.join(
            self.dir, "data"), IVIK_ALPHA_TOKEN_FILE=os.path.join(
            self.dir, "token"), IVIK_ALPHA_PORT=str(port),
            IVIK_ALPHA_OTEL_INSTANCE="demo",
            IVIK_ALPHA_LOAD_NEURAL="1" if neural else "0")

    # -- output -------------------------------------------------------------
    def say(self, text=""):
        if not self.as_json:
            print(textwrap.dedent(text))

    def step(self, title):
        self.say("\n" + "=" * 72 + "\n" + title + "\n" + "=" * 72)

    def cli(self, *args):
        cmd = [sys.executable, "-m", "ivik_alpha.cli", "--json", *args]
        r = subprocess.run(cmd, env=self.env, capture_output=True, text=True,
                           timeout=900)
        out = json.loads(r.stdout) if r.stdout.strip() else {
            "ok": False, "error": {"message": r.stderr[-300:]}}
        self.log.append({"command": list(args), "response": out})
        return out

    def show_query(self, label, *args):
        self.say("\n$ ivik-alpha query " + " ".join(
            "'%s'" % a if " " in a else a for a in args))
        out = self.cli("query", *args)
        if not out.get("ok"):
            self.say("  service failure: %s" % out["error"])
            return out
        r = out["result"]
        ev = r["evidence"]
        self.say("  status: %s" % r["status"])
        for a in ev["assessments"]:
            if not a["queried"] and r["status"] != "evidence":
                continue
            line = "  %s / %s -> %s" % (a["subject"], a["attribute"],
                                        a["status"])
            if a.get("value"):
                line += " = %s" % a["value"]
            if a.get("candidates"):
                line += " (candidates: %s)" % ", ".join(a["candidates"])
            if a.get("premise"):
                line += "; premise '%s' %s" % (a["premise"]["presumed"],
                                               a["premise"]["result"])
            self.say(line)
            for role, ids in a["roles"].items():
                for i in ids:
                    self.say("      %-14s %s" % (role,
                                                 ev["memories"][i]["text"]))
        pairs = []
        if "reader" in r:
            pairs = [(r["reader"], r["verification"])]
        elif "readers" in r:
            pairs = [(r["readers"][k], r["verifications"][k])
                     for k in ("text", "neural")]
        for rd, v in pairs:
            self.say("  %s reader (%.1f s, first token %.2f s): %s" % (
                rd["delivery"], rd["total_s"], rd["ttft_s"], rd["answer"]))
            fails = [c["check"] for c in v["checks"] if not c["ok"]]
            self.say("    verification: %s%s" % (
                v["outcome"], " (%s)" % ", ".join(fails) if fails else ""))
        return out

    # -- lifecycle ------------------------------------------------------------
    def start(self):
        if os.path.isdir(self.dir):
            subprocess.run([sys.executable, "-m", "ivik_alpha.cli", "stop"],
                           env=self.env, capture_output=True)
            shutil.rmtree(self.dir)
        os.makedirs(self.dir)
        self.say("Starting an isolated demo instance (loads the reader: "
                 "about 20 s)...")
        out = self.cli("start", "--wait-ready", "--timeout", "300")
        st = (out.get("result") or {}).get("status") or {}
        if not out.get("ok") or (st.get("reader") or {}).get("state") != \
                "ready":
            raise SystemExit("demo instance did not become ready: %s" % out)
        if self.neural and (st.get("neural") or {}).get("state") != "ready":
            self.say("(neural backend not ready: %s; continuing without it)"
                     % (st.get("neural") or {}).get("error"))
            self.neural = False

    def stop(self, keep):
        if keep:
            self.say("\nDemo instance left running on port %s (data in %s)."
                     % (self.env["IVIK_ALPHA_PORT"], self.dir))
            return
        self.cli("stop")
        shutil.rmtree(self.dir, ignore_errors=True)   # throwaway store

    # -- script ------------------------------------------------------------------
    def run(self):
        self.say(LIMITS)
        self.start()
        self.step("1. Acquire memories (the caller supplies them)")
        for m in MEMORIES:
            out = self._add(m)
            self.say("  %-9s %s" % (out["result"]["outcome"], m["text"]))
        self.say("  The two boat names were recorded at the same time from "
                 "different sources;\n  the job is hedged; the move to "
                 "Harrowby carries a date.")

        self.step("2. Evidence mode (the default for Lisa): no generation")
        self.say("Each subject/attribute is assessed. Competing and "
                 "superseded statements are\nalways returned, so the "
                 "caller sees what was set aside and why.")
        self.show_query("revision", "Where does Marlo Venn live?",
                        "--subject", "Marlo Venn", "--attribute", "home",
                        "--as-of", "2026-12-01")
        self.say("\nThe same question about 2024 (world time 'at', using "
                 "everything known today):")
        self.show_query("history", "Where did Marlo Venn live in 2024?",
                        "--subject", "Marlo Venn", "--attribute", "home",
                        "--as-of", "2026-12-01", "--at", "2024-01-01")
        self.say("\nAnd with knowledge as of May 2026, before the move was "
                 "mentioned (knowledge time 'as_of'):")
        self.show_query("as_of", "Where does Marlo Venn live?",
                        "--subject", "Marlo Venn", "--attribute", "home",
                        "--as-of", "2026-05-01")

        self.step("3. Conflict, hedge, false premise, missing knowledge")
        self.show_query("conflict", "What is Ilsa Venn's boat called?",
                        "--subject", "Ilsa Venn", "--attribute", "boat")
        self.show_query("hedge", "What is Ilsa Venn's job?",
                        "--subject", "Ilsa Venn", "--attribute", "job")
        self.show_query("premise", "Why did Marlo Venn move to Quessel "
                        "last year?", "--subject", "Marlo Venn",
                        "--attribute", "home", "--presumed", "Quessel",
                        "--as-of", "2026-12-01")
        self.show_query("missing", "What is Marlo Venn's favourite ice "
                        "cream?", "--subject", "Marlo Venn",
                        "--attribute", "favourite ice cream")

        self.step("4. A local reader answers, and is verified")
        self.say("Text mode: the selected memories go to the reader as "
                 "text. Verification checks\nthe answer against the "
                 "contract and reports; it never changes the answer.")
        self.show_query("text", "Where does Marlo Venn live?", "--mode",
                        "text", "--subject", "Marlo Venn", "--attribute",
                        "home", "--as-of", "2026-12-01")
        self.show_query("text2", "What does Marlo Venn's sister do for "
                        "work?", "--mode", "text")
        if self.neural:
            self.step("5. Compare: text vs compiled neural memory, matched")
            self.say("The same memories and question; neural delivery reads "
                     "KV compiled per memory\nby the 006.7 C2 compiler "
                     "instead of reading the text. A single pair is a\n"
                     "demonstration, not a measurement.")
            self.show_query("compare1", "What is Ilsa Venn's boat called?",
                            "--mode", "compare", "--subject", "Ilsa Venn",
                            "--attribute", "boat")
            self.show_query("compare2", "What is Marlo Venn's favourite "
                            "tea?", "--mode", "compare", "--subject",
                            "Marlo Venn", "--attribute", "favourite tea")

        self.step("6. Forgetting")
        lst = self.cli("list", "--subject", "Marlo Venn", "--attribute",
                       "favourite tea")
        tea = lst["result"]["memories"][0]["id"]
        out = self.cli("delete", tea)
        self.say("  forget the tea preference: %d memory deleted; only a "
                 "content-free tombstone remains" % len(
                     out["result"]["deleted"]))
        r = self._add(MEMORIES[0])["result"]
        self.say("  a dream pass re-extracts the same message: %s (%s)" % (
            r["outcome"], r.get("reason")))
        older = dict(MEMORIES[0], observed_at="2026-02-20",
                     source={"system": "demo", "ref": "chat-9/msg-1"})
        r = self._add(older)["result"]
        self.say("  an older conversation said the same: %s (%s)" % (
            r["outcome"], r.get("reason")))
        later = dict(MEMORIES[0], observed_at="2099-01-01",
                     source={"system": "demo", "ref": "chat-40/msg-2"})
        r = self._add(later)["result"]
        self.say("  the user says it again later: %s, a new memory that "
                 "restates one forgotten on %s" % (
                     r["outcome"], (r.get("restates_forgotten") or {}).get(
                         "deleted_at", "?")[:10]))
        out = self.cli("delete", "--subject", "Marlo Venn", "--attribute",
                       "favourite tea", "--block-future")
        r = self._add(dict(later, observed_at="2099-02-01", source={
            "system": "demo", "ref": "chat-41/msg-1"}, value="oolong",
            text="Marlo Venn's favourite tea is oolong."))["result"]
        self.say("  forgotten with block_future; a later automatic "
                 "statement: %s (%s)" % (r["outcome"], r.get("reason")))
        self.show_query("after", "What is Marlo Venn's favourite tea?",
                        "--subject", "Marlo Venn", "--attribute",
                        "favourite tea")

        self.step("7. Status")
        st = self.cli("status")["result"]
        self.say("  memories %d, tombstones %d, active blocks %d, compile "
                 "queue %s, rss %s MiB" % (
                     st["store"]["memories"], st["store"]["tombstones"],
                     st["store"]["active_blocks"],
                     st["store"]["compile_queue"], st["rss_mib"]))
        self.say("\n" + LIMITS)

    def _add(self, m):
        body = dict(m, origin="automatic")
        args = ["add", body["text"], "--origin", "automatic"]
        for k in ("kind", "subject", "attribute", "value", "modality",
                  "valid_from", "observed_at"):
            if body.get(k):
                args += ["--" + k.replace("_", "-"), body[k]]
        args += ["--source-system", body["source"]["system"],
                 "--source-ref", body["source"]["ref"]]
        return self.cli(*args)


def main(args):
    d = Demo(args.port, args.json, not args.skip_neural)
    try:
        d.run()
    finally:
        d.stop(args.keep)
    if args.json:
        print(json.dumps({"ok": True, "result": {"transcript": d.log}}))
    return 0
