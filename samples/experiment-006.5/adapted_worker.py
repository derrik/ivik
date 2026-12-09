#!/usr/bin/env python3
"""006.5 worker: the 006.4 worker with a trained knowledge adapter.

It serves the same ``ivik.neural-worker/v2`` protocol, so the frozen 006.4
CLI protocol runs unchanged. The only difference is the ``neural`` method:
its per-document states pass through the adapter (see ``adapter.py``), and
each injected layer gets the adapter's knowledge logit bias. The none, text
and prefix-cache methods are the 006.4 code, unchanged. The identity adds
the adapter's SHA-256, file digest and parameter count, plus this file's
digest.

Usage: adapted_worker.py --model-dir DIR --adapter ADAPTER.pt [--port N]
"""

import argparse
import sys
from http.server import ThreadingHTTPServer

import adapter as ad
import weaver_worker as ww


class AdaptedWorker(ww.Worker):
    def __init__(self, engine, adapter, adapter_path):
        super().__init__(engine)
        self.adapter = adapter
        self.adapter_path = adapter_path

    def identity(self):
        identity = super().identity()
        identity.update({
            "adapter_sha256": self.adapter.sha256(),
            "adapter_file_sha256": ww._sha_file(self.adapter_path),
            "adapter_parameters": self.adapter.parameter_count(),
            "adapter_layers": self.adapter.layers,
            "adapted_worker_sha256": ww._sha_file(
                ad.os.path.abspath(__file__)),
            "adapter_module_sha256": ww._sha_file(
                ad.os.path.join(ad.HERE, "adapter.py"))})
        return identity

    def knowledge(self, method, names, layers=None):
        if method != "neural":
            return super().knowledge(method, names, layers)
        if layers is not None and layers != self.adapter.layers:
            raise ValueError("the adapter is trained for its own layers")
        artifacts = [self.artifacts[name] for name in names]
        knowledge, bias, total = ad.assemble(
            self.engine, self.adapter, [a.layers for a in artifacts],
            self.adapter.layers)
        ad.BIAS.clear()
        ad.BIAS.update({i: b.detach() for i, b in bias.items()})
        return ({i: (k.detach(), v.detach())
                 for i, (k, v) in knowledge.items()}, total)

    def generate(self, *args, **kwargs):
        try:
            return super().generate(*args, **kwargs)
        finally:
            ad.BIAS.clear()


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--model-dir", required=True)
    parser.add_argument("--adapter", required=True)
    parser.add_argument("--threads", type=int, default=8)
    args = parser.parse_args()
    adapter = ad.Adapter.load(args.adapter)
    spec = "%d-%d" % (adapter.layers[0], adapter.layers[-1])
    if adapter.layers != list(range(adapter.layers[0],
                                    adapter.layers[-1] + 1)):
        raise SystemExit("adapter layers must be contiguous")
    engine = ww.Engine(args.model_dir, spec, args.threads)
    ad.install(engine)
    worker = AdaptedWorker(engine, adapter, args.adapter)
    server = ThreadingHTTPServer(("127.0.0.1", args.port), ww.Handler)
    server.daemon_threads = True
    server.worker = worker
    server.identity = worker.identity()
    host, port = server.server_address[:2]
    print("WORKER http://%s:%d" % (host, port), flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
