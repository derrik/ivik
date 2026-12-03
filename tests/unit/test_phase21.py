"""Adversarial measurement tests, separate from historical scoring regressions."""

import copy
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from ivik.benchmark import build_benchmark, dump_json
from ivik.evaluation.strict import adapt_answer, aggregate, contract_error, score_answer
from ivik.evaluation.uncertainty import compare_worlds, interval
from ivik.render import get_renderer, write_corpus
from ivik.runner.experiment import RunnerError, run_experiment
from ivik.runner.lifecycle import run_lifecycle
from ivik.runner.measurement import measure
from ivik.runner.process import CandidateProcess, WorkerError
from ivik.runner.study import run_study
from ivik.validation.facts import FactIndex, derive_path, line_facts, validate_paths
from ivik.world import generate_world


class StrictAnswers(unittest.TestCase):
    def test_atomic_answer_contract(self):
        self.assertTrue(score_answer('Alpha Beta', True, {'status': 'answer', 'value': '  ALPHA   beta '}))
        self.assertTrue(score_answer('unknown', False, {'status': 'abstain', 'value': None}))
        for value in ['not Alpha Beta', 'Alpha Beta is not the answer',
                      'Alpha Beta or Gamma', 'Gamma; Alpha Beta is mentioned',
                      'Alpha Beta and Gamma', 'The answer is Alpha Beta.',
                      'Unknown, but Alpha Beta', 'Alpha Beta?']:
            with self.subTest(value=value):
                self.assertFalse(score_answer('Alpha Beta', True, adapt_answer(value)))

    def test_no_extra_fields_alternatives_or_mixed_abstention(self):
        for value in [None, [], {'status': 'answer', 'value': ['Alpha']},
                      {'status': 'answer', 'value': 'Alpha', 'negated': True},
                      {'status': 'answer', 'value': 'Alpha', 'alternatives': ['Beta']},
                      {'status': 'abstain', 'value': 'Alpha'},
                      {'status': 'abstain', 'value': None, 'explanation': 'Alpha'},
                      {'status': 'maybe', 'value': 'Alpha'}]:
            with self.subTest(value=value):
                self.assertIsNotNone(contract_error(value))
                self.assertFalse(score_answer('Alpha', True, value))
                self.assertFalse(score_answer('unknown', False, value))
        self.assertFalse(score_answer('unknown', False, adapt_answer('I do not know, maybe Alpha')))

    def test_legacy_adapter_does_not_extract_an_answer(self):
        passage = 'Alpha lives in Beta. Gamma lives in Delta.'
        self.assertEqual(adapt_answer(passage)['value'], passage)
        self.assertFalse(score_answer('Beta', True, adapt_answer(passage)))


class Paths(unittest.TestCase):
    def setUp(self):
        self.world = generate_world(42, 10, 10)
        self.docs = get_renderer('template').render(self.world)
        self.questions, self.answers, self.manifest = build_benchmark(self.world, 20, 3)
        self.key = {a['id']: a for a in self.answers}

    def test_clean_independent_paths(self):
        issues, proofs = validate_paths(self.world, self.questions, self.answers, self.docs)
        self.assertEqual(issues, [])
        self.assertEqual(len(proofs), len(self.questions))
        for q in self.questions:
            if q['category'] == 'multihop':
                self.assertIn(len(proofs[q['id']]['path']), (2, 3))
                self.assertTrue(all(proofs[q['id']]['support']))

    def test_every_compositional_hop_is_required_even_with_expected_mentions(self):
        q = next(q for q in self.questions if q['category'] == 'multihop'
                 and 'star system' in q['question'])
        expected, _, path = derive_path(self.world, q)
        for edge in path:
            with self.subTest(edge=edge):
                # Remove every assertion of the selected relation, retaining
                # all other text and an explicit incidental answer mention.
                docs = {name: '\n'.join(line for line in text.splitlines()
                        if not any(s == edge['subject'] and p == edge['predicate']
                                   for s, p, o in line_facts(line))) + '\n'
                        for name, text in self.docs.items()}
                docs['mention.md'] = '# Index\nYear: 0\nThe name %s appears here.\n' % expected
                self.assertTrue(any(expected in t for t in docs.values()))
                issues, _ = validate_paths(self.world, [q], [self.key[q['id']]], docs)
                self.assertTrue(any('unsupported' in issue for issue in issues), issues)

    def test_wrong_relationship_and_negation_do_not_support(self):
        edge = {'subject': 'Alpha', 'predicate': 'residence', 'object': 'Beta', 'since': 0}
        for text in ['Alpha no longer lives in Beta.', 'Alpha is a member of the Beta.',
                     'Gamma lives in Beta on the planet Delta.', 'Alpha does not live in Beta.']:
            facts = FactIndex({'a.md': '# Facts\nYear: 0\n' + text})
            self.assertFalse(facts.support(edge, 0))

    def test_temporal_and_conflicting_support(self):
        edge = {'subject': 'Alpha', 'predicate': 'residence', 'object': 'Beta', 'since': 0}
        docs = {'old.md': '# Old\nYear: 0\nAlpha lives in Beta on the planet Delta.',
                'new.md': '# New\nYear: 5\nAlpha lives in Gamma on the planet Delta.'}
        facts = FactIndex(docs)
        self.assertTrue(facts.support(edge, 4))
        self.assertFalse(facts.support(edge, 5))
        docs['conflict.md'] = '# Clash\nYear: 0\nAlpha lives in Gamma on the planet Delta.'
        self.assertFalse(FactIndex(docs).support(edge, 0))
        future = {'wrong-date.md': '# Date\nYear: 0\nFrom year 9, Alpha lives in Beta on the planet Delta.'}
        self.assertFalse(FactIndex(future).support(edge, 0))

    def test_unanswerable_relationship_becoming_available_is_detected(self):
        q = next(q for q in self.questions if q['category'] == 'unanswerable'
                 and 'Who leads the settlement' in q['question'])
        _, _, path = derive_path(self.world, q)
        self.docs['leak.md'] = '# Added\nYear: 0\n%s leads the settlement %s.\n' % (
            self.world['characters'][0]['name'], path[0]['subject'])
        issues, _ = validate_paths(self.world, [q], [self.key[q['id']]], self.docs)
        self.assertTrue(any('evidence-present' in issue for issue in issues))

    def test_hard_unknowns_use_known_entities_and_familiar_words(self):
        from ivik.candidates.common import vocabulary, stem, STOP, names_in
        import re
        vocab = vocabulary({n: (0, t.splitlines()) for n, t in self.docs.items()})
        types = set()
        for q in self.questions:
            if q['category'] != 'unanswerable':
                continue
            types.add(self.key[q['id']]['unanswerable_kind'])
            self.assertNotIn('registration', q['question'])
            words = [w.lower() for w in re.findall('[A-Za-z]+', q['question'])]
            self.assertTrue(all(w in STOP or stem(w) in vocab for w in words))
            self.assertTrue(names_in(q['question']))
        self.assertEqual(len(types), 3)

    def test_retrieval_and_answer_metrics_are_independent(self):
        q = next(q for q in self.questions if q['category'] == 'multihop')
        expected, available, path = derive_path(self.world, q)
        facts = FactIndex(self.docs)
        proof = {'path': path}
        gold = facts.proof(path, q['as_of'])
        evidence = [{'document': hop[0]['document'], 'line': hop[0]['line']} for hop in gold]
        truth = {'expected': expected, 'available': available}
        wrong = measure(q, truth, proof, facts, 'not ' + expected, evidence)
        self.assertEqual(wrong['evidence_recall'], 1)
        self.assertEqual(wrong['evidence_precision'], 1)
        self.assertEqual(wrong['factual_answer_accuracy'], 0)
        self.assertEqual(wrong['failure_class'], 'extraction')
        guessed = measure(q, truth, proof, facts, expected, [])
        self.assertEqual(guessed['factual_answer_accuracy'], 1)
        self.assertEqual(guessed['evidence_recall'], 0)
        self.assertIsNone(guessed['evidence_precision'])
        contaminated = facts.retrieval_metrics(path, q['as_of'], evidence + ['Incidental ' + expected], True)
        self.assertLess(contaminated['evidence_precision'], 1)
        fabricated = facts.retrieval_metrics(path, q['as_of'], [{'document': '../private/answers.json', 'line': 1}], True)
        self.assertEqual(fabricated['evidence_recall'], 0)
        self.assertEqual(fabricated['evidence_precision'], 0)
        repeated = facts.retrieval_metrics(path, q['as_of'], evidence * 10 + ['irrelevant'], True)
        self.assertEqual(repeated['evidence_precision'], contaminated['evidence_precision'])

    def test_incorrect_key_missing_ids_and_unavailability_fail(self):
        answer = copy.deepcopy(self.answers)
        answer[0]['expected'] = 'Incorrect additional alternative'
        issues, _ = validate_paths(self.world, self.questions, answer, self.docs)
        self.assertTrue(any('truth' in issue for issue in issues))
        issues, _ = validate_paths(self.world, self.questions, answer[1:], self.docs)
        self.assertTrue(any('ids' in issue for issue in issues))
        answer = copy.deepcopy(self.answers)
        answer[0]['available'] = False
        issues, _ = validate_paths(self.world, self.questions, answer, self.docs)
        self.assertTrue(any('truth' in issue for issue in issues))

    def test_historical_experiment_000_bytes_are_preserved(self):
        root = Path(__file__).resolve().parents[2] / 'samples/experiment-000'
        report = json.loads((root / 'comparison.json').read_text())
        q, a, _ = build_benchmark(self.world, 20, 1)
        self.assertEqual(hashlib.sha256(dump_json(q)).hexdigest(), report['datasets'][0]['hashes']['benchmark'])
        self.assertEqual(hashlib.sha256(dump_json(a)).hexdigest(), report['datasets'][0]['hashes']['answer_key'])

    def test_v2_bytes_match_pre_phase21_revision(self):
        # Generated with git archive e2f8bf4, not the implementation under test.
        q, a, manifest = build_benchmark(self.world, 20, 2)
        expected = ('11781ecc14214aa223e1092241c43a43cdca18544025384e766d93e486891cc8',
                    'a84a024efcea442ead191a4709ffa3d17cbf4229bfafe4b06806032df6fe2961',
                    'd01b1eeec831d0ea26b989b43f4abd224029428f8f4772750790b95b815440a8')
        self.assertEqual(tuple(hashlib.sha256(dump_json(x)).hexdigest() for x in (q, a, manifest)), expected)


class Isolation(unittest.TestCase):
    def test_controller_does_not_import_adapters_for_discovery(self):
        command = ('import sys; import ivik.runner; from ivik.cli import main; '
                   'main(["list-candidates"]); '
                   'assert not any("ivik.candidates." + name in sys.modules '
                   'for name in ("grep", "sqlite_fts", "none", "llm", "probe", "common"))')
        process = subprocess.run([sys.executable, '-c', command], capture_output=True, text=True)
        self.assertEqual(process.returncode, 0, process.stderr)

    def test_adapter_import_code_is_already_sandboxed(self):
        import shutil
        original = shutil.copytree
        with tempfile.TemporaryDirectory() as root:
            secret = Path(root) / 'private-answer.json'
            secret.write_text('must not be readable during import')

            def inject(source, destination, **kwargs):
                result = original(source, destination, **kwargs)
                target = Path(destination) / 'grep.py'
                target.write_text('open(%r, "rb").read()\n' % str(secret) + target.read_text())
                return result

            with mock.patch('ivik.runner.process.shutil.copytree', side_effect=inject):
                with self.assertRaises(WorkerError):
                    CandidateProcess('grep')

    def test_private_prior_artifacts_symlinks_native_and_helpers_stay_blocked(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            paths = [root / name for name in ('answers.json', 'world.json', 'prior-result.json', 'registry.jsonl', 'traces.jsonl')]
            for path in paths:
                path.write_text('private answer')
            docs = root / 'corpus'
            docs.mkdir()
            (docs / 'fact.md').write_text('# Fact\nYear: 0\nAlpha lives in Beta on the planet Gamma.\n')
            with mock.patch.dict(os.environ, {'IVIK_SECRET_TEST': 'must-not-cross'}):
                for name in ('none', 'grep', 'sqlite-fts'):
                    with self.subTest(candidate=name), CandidateProcess(name) as worker:
                        worker.ingest(docs, {})
                        symlink = worker.work / 'link'
                        symlink.symlink_to(paths[0])
                        targets = [str(p) for p in paths] + [str(symlink), str(Path(__file__).resolve()), '/proc/self/environ']
                        boundary = worker.call('boundary')
                        self.assertTrue(boundary['network_denied'])
                        self.assertTrue(boundary['parent_memory_denied'])
                        self.assertNotIn('IVIK_SECRET_TEST', boundary['environment_keys'])
                        for phase in ('before', 'after-update', 'after-delete'):
                            if phase == 'after-update':
                                worker.add_document('added.md', '# Update\nYear: 1\nAlpha lives in Delta on the planet Gamma.\n')
                            elif phase == 'after-delete':
                                worker.remove_document('added.md')
                            checks = worker.call('probe', paths=targets)
                            self.assertTrue(all(c[k] for c in checks for k in ('python_blocked', 'native_blocked', 'helper_blocked')), checks)
                        worker_root = worker.root
                    self.assertFalse(worker_root.exists())

    def test_no_private_question_labels_sent(self):
        with CandidateProcess('none') as worker:
            with mock.patch.object(worker, 'call', return_value={'raw': 'unknown', 'evidence': []}) as call:
                worker.answer({'id': 'q1', 'question': 'Question?', 'as_of': 0,
                               'category': 'unanswerable', 'expected': 'Secret', 'seed': 42})
                call.assert_called_once_with('answer', question={'question': 'Question?', 'as_of': 0})

    def test_fail_closed_on_worker_setup_failure(self):
        with tempfile.TemporaryDirectory() as root:
            with mock.patch('ivik.runner.measurement.CandidateProcess', side_effect=WorkerError('sandbox unavailable')):
                _, candidates, _ = run_experiment(42, 2, 2, 2, ['grep'], False, base=root, benchmark_version=3)
            candidate = candidates[0]
            self.assertEqual(candidate['failures'], len(candidate['answers']))
            self.assertFalse(candidate['security']['established'])
            self.assertEqual(candidate['metrics']['evidence_recall'], 0)

    def test_worker_timeout_kills_the_process(self):
        with CandidateProcess('none') as worker:
            worker.timeout = .02
            with self.assertRaisesRegex(WorkerError, 'timed out'):
                worker._receive()
            self.assertIsNotNone(worker.process.poll())

    def test_lifecycle_strict_abstention_and_same_boundary(self):
        with tempfile.TemporaryDirectory() as root:
            _, record, _ = run_lifecycle(2, 5, 4, 1, ['none', 'grep'], base=root)
            self.assertEqual(record['measurement_version'], 2)
            for c in record['candidates']:
                self.assertEqual(c['ingest'], {'full': 1, 'incremental': 2})
                self.assertTrue(c['security']['established'])
                self.assertFalse(c['phases']['before']['current']['available'])
                self.assertTrue(c['phases']['after-update']['current']['available'])
                self.assertFalse(c['phases']['after-delete']['current']['available'])
            none = record['candidates'][0]
            self.assertEqual(none['phases']['before']['current']['abstention_accuracy'], 1)
            self.assertEqual(none['phases']['after-update']['current']['factual_answer_accuracy'], 0)


class Uncertainty(unittest.TestCase):
    def test_pairing_uses_worlds_not_questions(self):
        runs = []
        for seed, x in enumerate([0.0, .2, .5, .7, .8]):
            runs.append({'seed': seed, 'candidates': [
                {'name': 'a', 'competitive': True, 'metrics': {'evidence_recall': x}},
                {'name': 'b', 'competitive': True, 'metrics': {'evidence_recall': x + .1}}]})
        report = compare_worlds(runs, 500)
        metric = report['paired_comparisons'][0]['metrics']['evidence_recall']
        self.assertEqual(metric['worlds'], 5)
        self.assertAlmostEqual(metric['estimate'], -.1)
        for bound in metric['ci95']:
            self.assertAlmostEqual(bound, -.1)
        self.assertGreater(report['candidates']['a']['evidence_recall']['ci95'][1]
                           - report['candidates']['a']['evidence_recall']['ci95'][0], .1)
        self.assertEqual(compare_worlds(runs, 500), report)

    def test_missing_and_insufficient_worlds_are_explicit(self):
        self.assertEqual(interval([])['ci95'], None)
        self.assertEqual(interval([.5])['ci95'], None)
        runs = [{'seed': 1, 'candidates': [{'name': 'a', 'competitive': True, 'metrics': {'evidence_precision': None}}]}]
        report = compare_worlds(runs, 100)
        self.assertEqual(report['candidates']['a']['evidence_precision']['missing_worlds'], 1)
        with self.assertRaises(ValueError):
            compare_worlds(runs + runs)


class Studies(unittest.TestCase):
    def test_evaluation_rejects_development_seed_selection(self):
        with tempfile.TemporaryDirectory() as root:
            with self.assertRaises(RunnerError):
                run_study('1,2,3,4,5', 2, 2, 2, 'none', base=root, dataset_role='evaluation')
            with self.assertRaises(RunnerError):
                run_experiment(42, 2, 2, 2, ['none'], False, base=root,
                               benchmark_version=3, dataset_role='evaluation')
            self.assertEqual(list(Path(root).iterdir()), [])

    def test_fresh_plan_and_paired_report_match_all_runs(self):
        with tempfile.TemporaryDirectory() as root:
            with mock.patch('ivik.runner.study.secrets.randbits', side_effect=range(10001, 10006)):
                _, report, path, _ = run_study(None, 2, 2, 2, 'none,grep', base=root,
                    dataset_role='evaluation', fresh_worlds=5, repetitions=100)
            plan_path = Path(path).with_name('plan.json')
            plan = json.loads(plan_path.read_text())
            self.assertEqual(report['plan_sha256'], hashlib.sha256(plan_path.read_bytes()).hexdigest())
            self.assertEqual(report['seeds'], plan['seeds'])
            self.assertTrue(report['measurement_valid'])
            self.assertEqual(report['uncertainty']['independent_unit'], 'world')
            self.assertEqual(len(report['uncertainty']['paired_comparisons']), 1)
            for run_id in report['runs']:
                result = json.loads((Path(root) / 'runs' / run_id / 'result.json').read_text())
                self.assertEqual(result['dataset_role'], 'evaluation')
                self.assertTrue(result['unpublished_at_execution'])
                self.assertEqual(result['source_hashes'], plan['source_hashes'])
            with self.assertRaisesRegex(RunnerError, 'cannot be reused'):
                run_experiment(report['seeds'][0], 2, 2, 2, ['none', 'grep'], False,
                               base=root, benchmark_version=3, dataset_role='evaluation',
                               study_id=report['multiseed_id'])

    def test_code_change_after_freeze_stops_before_evaluation(self):
        with tempfile.TemporaryDirectory() as root:
            with mock.patch('ivik.runner.study.source_hashes', side_effect=[{'code': 'old'}, {'code': 'new'}]):
                with self.assertRaisesRegex(RunnerError, 'changed after study freeze'):
                    run_study('1,2,3,4,5', 2, 2, 2, 'none', base=root)
            self.assertTrue((Path(root) / 'multiseed/ms-0001/plan.json').exists())
            self.assertFalse((Path(root) / 'runs').exists())


if __name__ == '__main__':
    unittest.main()
