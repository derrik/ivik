IVIK — Experiment 006.4: Neural Knowledge Compilation

Investigate whether knowledge can be compiled into reusable neural representations that participate directly in a frozen language model’s inference, providing advantages over conventional text-based knowledge delivery.

Review Experiments 006 through 006.3 and the relevant KBLaM and KV-cache reuse research. Move beyond associative storage and output-logit injection toward intermediate-layer attention or continuous knowledge representations.

Implement a bounded, genuine neural-interface proof of concept on Weaver. Compare it against text prompting, conventional prefix/KV caching, and appropriate symbolic controls using identical acquired knowledge and the same frozen model.

Use the existing application workloads where useful, but strengthen them to test genuine generalization: varying rules, unseen inputs, independent knowledge packs, revisions and conflicting information. Avoid invariant rules and repeated identical questions.

Investigate accuracy, composition, generalization, compilation cost, inference latency, memory consumption, interference and knowledge invalidation.

Keep conventional storage authoritative during this experiment. Treat neural representations as disposable, reproducible compiled artifacts rather than a second source of truth.

Preserve our scientific methodology, historical results and architectural neutrality. Execute real model inference on Weaver outside the implementation sandbox if necessary, without weakening isolation. Mock results are infrastructure tests only.

Keep the investigation bounded. The objective is to determine whether neural knowledge compilation offers a measurable capability or efficiency advantage.
