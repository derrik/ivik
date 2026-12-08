"""Standalone JSON-lines candidate worker. Never import evaluator modules."""

import contextlib
import importlib
import json
import os
import sys


class _MediatorBridge:
    """Reverse channel to the trusted parent for one local-model reply.

    Candidate workers keep no sockets: a model-backed arm writes the exact
    request to the parent's pipe and waits for the cached reply. The parent
    (``ivik.runner.neural_weaver.Mediator``) enforces loopback-only access,
    the 300 s request bound and the reply cache.
    """

    def __init__(self, stream):
        self._stream = stream

    def __call__(self, request):
        self._stream.write(json.dumps({'ok': True, 'llm_request': request}) + '\n')
        self._stream.flush()
        line = sys.stdin.readline()
        if not line:
            raise RuntimeError('mediator stream closed')
        message = json.loads(line)
        reply = message.get('llm_reply') if isinstance(message, dict) else None
        if not isinstance(reply, dict):
            return {'outcome': 'unavailable', 'text': None, 'cost_usd': 0.0}
        return reply


def _hit_entries(hits):
    """Worker hit tuples to the transported line records."""
    lines = []
    for hit in hits:
        entry = {'document': hit[1], 'line': hit[2],
                 'text': hit[3], 'year': hit[0]}
        if len(hit) > 4:
            entry['score'] = hit[4]
        lines.append(entry)
    return lines


def main():
    # -I ignores user PYTHONPATH/site configuration. Add only the disposable
    # package bundle, which contains candidate code, not worlds or evaluators.
    root = os.path.dirname(os.path.abspath(__file__))
    sys.path.insert(0, root)
    from os_sandbox import restrict
    setup = json.loads(sys.stdin.readline())
    try:
        security = restrict(setup['read_paths'], setup['write_paths'], setup['executables'],
                            address_space_mb=setup.get('address_space_mb'),
                            cpu_seconds=setup.get('cpu_seconds'))
    except (OSError, RuntimeError):
        print(json.dumps({'ok': False, 'isolation_unavailable': True}), flush=True)
        return
    if setup.get('model_dir'):
        # Model-backed retriever: the verified artifact directory and the
        # optional inference packages become visible inside this worker only.
        os.environ['IVIK_MODEL_DIR'] = setup['model_dir']
        os.environ['IVIK_EMBED_DEVICE'] = setup.get('embed_device') or 'auto'
        for path in setup.get('dep_paths') or []:
            if path not in sys.path:
                sys.path.append(path)
    settings = setup.get('neural_settings')
    if settings is None:
        module = importlib.import_module('ivik.candidates')
        candidate = module.CANDIDATES[setup['candidate']]()
    else:
        from ivik.candidates.neural_memory import MemoryCandidate
        import resource
        bridge = _MediatorBridge(sys.stdout) if setup.get('llm_mediator') else None
        candidate = MemoryCandidate(setup['candidate'], settings, llm=bridge)
    counters = {'initial_builds': 0, 'incremental_writes': 0,
                'incremental_deletes': 0, 'queries': 0}
    counted = {'ingest': 'initial_builds', 'add': 'incremental_writes',
               'remove': 'incremental_deletes', 'answer': 'queries'}
    print(json.dumps({'ok': True, 'security': security}), flush=True)
    for line in sys.stdin:
        message = json.loads(line)
        op = message['op']
        try:
            with contextlib.redirect_stdout(sys.stderr):
                if op == 'ingest':
                    conf = {'work_dir': message['work']}
                    conf.update(message.get('config') or {})
                    candidate.ingest(message['corpus'], conf)
                    value = None
                elif op == 'answer':
                    raw = candidate.answer(message['question'])
                    value = {'raw': raw, 'evidence': candidate.last_evidence()
                             if candidate.instrumented else None,
                             'evidence_refs': candidate.last_evidence_refs()}
                elif op == 'search':
                    # A raw query from the model, still filtered by as_of.
                    # Ranked candidates take a depth (top-K) and return a
                    # fifth tuple element, the score; unranked candidates
                    # are truncated to the depth in their natural order.
                    depth = message.get('depth')
                    if getattr(candidate, 'pathfinder', False):
                        hits = candidate.search(
                            message['term'], message['as_of'], depth=depth,
                            token_budget=message.get('token_budget'),
                            max_expansions=message.get('max_expansions'))
                    elif getattr(candidate, 'ranked', False):
                        hits = candidate.search(message['term'],
                                                message['as_of'], depth=depth)
                    elif depth is None:
                        hits = candidate.search(message['term'], message['as_of'])
                    else:
                        hits = candidate.search(message['term'],
                                                message['as_of'])[:depth]
                    value = {'lines': _hit_entries(hits)}
                    # Exploration retrievers report per-search measurements
                    # (hops, steps, entities, gate verdict) alongside hits.
                    get_trailer = getattr(candidate, 'last_trailer', None)
                    if get_trailer is not None:
                        value['trailer'] = get_trailer()
                    if message.get('trace'):
                        value['trace'] = candidate.last_trace()
                elif op == 'search_multi':
                    # One pathfinder exploration; one selection per line and
                    # token budget, plus pool refs, stop and latencies. Only
                    # public query text and budgets cross the boundary.
                    if not getattr(candidate, 'pathfinder', False):
                        raise ValueError('search_multi requires a pathfinder')
                    result = candidate.search_multi(
                        message['term'], message['as_of'],
                        line_budgets=message.get('line_budgets') or (),
                        token_budgets=message.get('token_budgets') or (),
                        max_expansions=message.get('max_expansions'))
                    value = {
                        'selections': {key: _hit_entries(hits)
                                       for key, hits
                                       in result['selections'].items()},
                        'pool': result['pool'],
                        'duplicates': result['duplicates'],
                        'future_dated': result.get('future_dated', 0),
                        'stop': result['stop'],
                        'stops': result.get('stops', {}),
                        'stopped_early': result.get('stopped_early', {}),
                        'paths': result.get('paths', 0),
                        'latency_ms': result['latency_ms']}
                elif op == 'add':
                    candidate.add_document(message['name'], message['text'])
                    value = None
                elif op == 'remove':
                    candidate.remove_document(message['name'])
                    value = None
                elif op == 'storage':
                    value = candidate.storage_bytes()
                elif op == 'neural_stats' and settings is not None:
                    usage = resource.getrusage(resource.RUSAGE_SELF)
                    value = {**counters, 'gradient_steps': 0,
                             'encoder_fingerprint': candidate.encoder_fingerprint(),
                             'worker_cpu_seconds': usage.ru_utime + usage.ru_stime,
                             'peak_worker_rss_bytes': usage.ru_maxrss * 1024}
                    weaver = getattr(candidate, 'weaver_stats', None)
                    if weaver is not None:
                        value['weaver'] = weaver()
                elif op == 'close':
                    candidate.close()
                    value = None
                elif op == 'probe':
                    # Test the actual kernel boundary via Python, libc and an
                    # exec'd helper, including after lifecycle updates.
                    import ctypes
                    import subprocess
                    outcomes = []
                    for path in message['paths']:
                        try:
                            with open(path, 'rb') as handle:
                                handle.read(1)
                            python_blocked = False
                        except PermissionError:
                            python_blocked = True
                        libc = ctypes.CDLL(None, use_errno=True)
                        fd = libc.open(path.encode(), 0)
                        native_blocked = fd == -1 and ctypes.get_errno() in (1, 13)
                        if fd >= 0:
                            os.close(fd)
                        helper = subprocess.run([sys.executable, '-I', '-c',
                            'import sys; open(sys.argv[1], "rb").read(1)', path],
                            capture_output=True)
                        outcomes.append({'path': path, 'python_blocked': python_blocked,
                                         'native_blocked': native_blocked,
                                         'helper_blocked': helper.returncode != 0})
                    value = outcomes
                elif op == 'boundary':
                    import ctypes
                    libc = ctypes.CDLL(None, use_errno=True)
                    fd = libc.socket(2, 1, 0)
                    network_denied = fd == -1 and ctypes.get_errno() == 1
                    if fd >= 0:
                        os.close(fd)
                    read = libc.syscall(310, os.getppid(), 0, 0, 0, 0, 0)
                    value = {'environment_keys': sorted(os.environ),
                             'network_denied': network_denied,
                             'parent_memory_denied': read == -1 and ctypes.get_errno() == 1}
                else:
                    raise ValueError('unknown worker operation')
            if op in counted:
                counters[counted[op]] += 1
            print(json.dumps({'ok': True, 'value': value}), flush=True)
            if op == 'close':
                break
        except Exception as exc:
            print(json.dumps({'ok': False, 'error': '%s: %s' % (type(exc).__name__, exc)}), flush=True)


if __name__ == '__main__':
    main()
