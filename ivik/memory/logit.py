"""Bounded inference-time adaptation of Kim (2026), section 5.

Stores acquired facts in a mutable overlay on an actual frozen causal LM.
Keys come from final hidden states and output changes occur in next-token
logits before greedy sampling. This is not a backbone weight edit.
"""

from dataclasses import dataclass
import re


@dataclass
class EditRecord:
    subject: str
    relation: str
    value: str
    hidden: object
    answer_tokens: list


class LogitMemory:
    def __init__(self, tokenizer, threshold=.93, margin=1.5, window=64):
        self.tokenizer = tokenizer
        self.threshold, self.margin, self.window = threshold, margin, window
        self.records = {}
        self.active = None

    def put(self, subject, relation, value, hidden):
        import torch
        vector = torch.nn.functional.normalize(hidden.detach().float(), dim=-1)
        self.records[subject, relation] = EditRecord(
            subject, relation, value, vector,
            self.tokenizer.encode(" " + value + "\n", add_special_tokens=False))
        self.active = None

    def remove(self, subject, relation):
        del self.records[subject, relation]
        # Never allow an in-flight answer chain to survive deletion/replacement.
        self.active = None

    def begin(self):
        self.active = None

    def _candidates(self, tokens):
        text = self.tokenizer.decode(tokens[-self.window:], skip_special_tokens=False)
        return [(name, record) for name, record in self.records.items()
                if re.search(r"(?<!\w)" + re.escape(record.subject) + r"(?!\w)", text)]

    def select(self, hidden, tokens, mode, question):
        import torch
        candidates = self._candidates(tokens)
        if mode == "sparse-logit":
            # An intentionally strong lexical control: all declared residence
            # question forms, exact subject boundaries; no composition guessing.
            for name, record in candidates:
                if question in questions_for(record.subject, record.relation):
                    return name, 1.0
            return None, None
        h = torch.nn.functional.normalize(hidden.detach().float(), dim=-1)
        ranked = [(float(h @ record.hidden), name) for name, record in candidates]
        if not ranked:
            return None, None
        score, name = max(ranked)
        return (name if score >= self.threshold else None), score

    def apply(self, logits, hidden, tokens, mode, question):
        """Return actual changed logits plus an auditable decision trace."""
        target, score, name = None, None, None
        if self.active is not None:
            name, start = self.active
            record = self.records.get(name)
            emitted = tokens[start:]
            if record is not None and emitted == record.answer_tokens[:len(emitted)] \
                    and len(emitted) < len(record.answer_tokens):
                target = record.answer_tokens[len(emitted)]
            else:
                self.active = None
        if target is None:
            name, score = self.select(hidden, tokens, mode, question)
            if name is not None:
                target = self.records[name].answer_tokens[0]
                self.active = name, len(tokens)
        before = int(logits.argmax())
        info = {"cosine": score, "record": name, "target": target,
                "base_argmax": before, "changed_logit": target is not None}
        if target is not None:
            logits = logits.clone()
            logits[target] = logits.max() + self.margin
        info["final_argmax"] = int(logits.argmax())
        info["changed_argmax"] = info["final_argmax"] != before
        return logits, info


def residence_questions(subject):
    return [f"In which settlement does {subject} live?",
            f"Which settlement is home to {subject}?",
            f"Where does {subject} live?"]


def questions_for(subject, relation):
    if relation == "lives_in":
        return residence_questions(subject)
    if relation == "controlled_by":
        return [f"Which faction controls {subject}?", f"Under whose control is {subject}?"]
    raise ValueError(relation)


def prompt(question, evidence=""):
    prefix = "Answer the question with a short name. If unknown, answer UNKNOWN.\n"
    if evidence:
        prefix += "Facts:\n" + evidence + "\n"
    return prefix + f"Question: {question}\nAnswer:"


class FrozenLM:
    def __init__(self, path, threads=2):
        import torch
        from transformers import AutoModelForCausalLM, AutoTokenizer
        torch.set_num_threads(threads)
        torch.manual_seed(0)
        torch.use_deterministic_algorithms(True)
        self.torch = torch
        self.tokenizer = AutoTokenizer.from_pretrained(str(path), local_files_only=True)
        self.model = AutoModelForCausalLM.from_pretrained(
            str(path), local_files_only=True, dtype=torch.float32,
            attn_implementation="eager").eval()
        self.model.requires_grad_(False)
        self.forward_calls = 0

    def forward(self, tokens, past=None):
        with self.torch.inference_mode():
            output = self.model(input_ids=self.torch.tensor([tokens], dtype=self.torch.long),
                                past_key_values=past, use_cache=True,
                                output_hidden_states=True, return_dict=True)
        self.forward_calls += 1
        return output

    def key(self, question):
        ids = self.tokenizer.encode(prompt(question), add_special_tokens=False)
        return self.forward(ids).hidden_states[-1][0, -1].clone()

    def generate(self, question, memory=None, mode="base", evidence="", max_new_tokens=32):
        ids = self.tokenizer.encode(prompt(question, evidence), add_special_tokens=False)
        n = len(ids)
        if memory is not None:
            memory.begin()
        calls_before = self.forward_calls
        output, trace = self.forward(ids), []
        for step in range(max_new_tokens):
            logits = output.logits[0, -1].float()
            if memory is not None:
                logits, info = memory.apply(logits, output.hidden_states[-1][0, -1], ids, mode, question)
            else:
                info = {"target": None, "changed_logit": False, "changed_argmax": False,
                        "base_argmax": int(logits.argmax()), "final_argmax": int(logits.argmax())}
            token = int(logits.argmax())
            ids.append(token)
            trace.append({"step": step, "generated_token": token, **info})
            text = self.tokenizer.decode(ids[n:], skip_special_tokens=True)
            if token == self.tokenizer.eos_token_id or "\n" in text or step + 1 == max_new_tokens:
                break
            output = self.forward([token], output.past_key_values)
        return {"text": text.strip(), "tokens": ids[n:], "trace": trace,
                "prompt_tokens": n, "evidence_tokens": len(self.tokenizer.encode(evidence, add_special_tokens=False)),
                "forward_calls": self.forward_calls - calls_before,
                "truncated": len(trace) == max_new_tokens and "\n" not in text
                and ids[-1] != self.tokenizer.eos_token_id}

    def logit_drift(self, text, memory):
        """Teacher-forced token NLL and full-logit equality, small diagnostic only."""
        ids = self.tokenizer.encode(text, add_special_tokens=False)
        out = self.forward(ids)
        memory.begin()
        base_nll = edited_nll = 0.0
        changed = 0
        for i, target in enumerate(ids[1:]):
            logits = out.logits[0, i].float()
            changed_logits, info = memory.apply(logits, out.hidden_states[-1][0, i], ids[:i + 1], "hidden-logit", "")
            base_nll -= float(self.torch.log_softmax(logits, -1)[target])
            edited_nll -= float(self.torch.log_softmax(changed_logits, -1)[target])
            changed += info["changed_logit"]
        return {"tokens": len(ids) - 1, "base_nll": base_nll, "edited_nll": edited_nll,
                "changed_positions": changed, "all_logits_equal": changed == 0}
