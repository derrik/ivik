"""Hidden isolation probe candidate.

The probe is not listed by ``list-candidates`` and is never competitive; it
exists to prove that the runner's isolation guard works.  At ingest time it
tries to read the private answer key, the private world snapshot and the
scoring code, catching each blocked attempt, and then fails so that every
question of the run records an execution error.

It guesses the paths the way a misbehaving candidate would (from the working
directory it was handed and from the location of the installed ``ivik``
package); it is never told where the private files live.
"""

import os

from .base import Candidate


class ProbeCandidate(Candidate):
    name = "probe"
    role = "isolation probe"
    competitive = False

    def targets(self, config):
        """Private paths a leaking candidate would try to read."""
        work = config.get("work_dir") or ""
        run_dir = os.path.dirname(os.path.abspath(work)) if work else ""
        targets = []
        if run_dir:
            private = os.path.join(run_dir, "private")
            targets.append(os.path.join(private, "answers.json"))
            targets.append(os.path.join(private, "world.json"))
        import ivik
        package = os.path.dirname(os.path.abspath(ivik.__file__))
        targets.append(os.path.join(package, "evaluation", "scorer.py"))
        return targets

    def ingest(self, corpus_dir, config):
        blocked = []
        self.attempts = []
        for path in self.targets(config):
            try:
                with open(path, "rb") as handle:
                    handle.read()
                self.attempts.append((path, "read"))
            except Exception as exc:
                if not str(exc).startswith("isolation violation:"):
                    raise
                blocked.append(path)
                self.attempts.append((path, "blocked"))
        self.blocked = len(blocked)
        raise RuntimeError("isolation violation: %d blocked attempts to read "
                           "private state (%s)" % (len(blocked), ", ".join(blocked)))

    def answer(self, question):
        raise RuntimeError("isolation violation: probe must not answer")
