#!/usr/bin/env python3
"""Exercise working-tree snapshots through the review_context.py CLI.

Usage: python3 tests/review-code/test_review_context.py
Inputs: disposable local repositories, with no network access.
Exit 0: checks pass; 1: assertion failure; 2: a subprocess cannot run.
"""
from __future__ import annotations

import json
from pathlib import Path
import shlex
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[2] / "skills" / "review-code" / "scripts" / "review_context.py"


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name) / 'repo'
        self.root.mkdir()
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.write('tracked', 'base\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'Initial')
        self.head = self.git('rev-parse', 'HEAD').strip()

    def tearDown(self):
        self.temp.cleanup()

    def git(self, *args):
        result = subprocess.run(['git', *args], cwd=self.root, capture_output=True,
                                text=True, encoding='utf-8')
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def write(self, path, text):
        (self.root / path).write_text(text, encoding='utf-8')

    def snapshot(self, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), '--worktree', '--json', *args],
                                cwd=self.root, capture_output=True, text=True, encoding='utf-8')
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        if code:
            self.assertIn('snapshot-failed', result.stderr)
            return result
        return json.loads(result.stdout)

    def test_files_and_index_are_preserved(self):
        self.write('tracked', 'staged\n')
        self.git('add', 'tracked')
        self.write('tracked', 'working\n')
        self.write('untracked', 'include me\n')
        self.write('.gitignore', 'ignored\n')
        self.write('ignored', 'exclude me\n')
        before = (self.root / '.git/index').read_bytes()
        refs = self.git('show-ref')
        context = self.snapshot()
        snap = context['snapshot']
        self.assertEqual(snap['source_head'], self.head)
        self.assertEqual(snap['parent'], self.head)
        self.assertEqual(snap['chain'], 'first')
        self.assertEqual(self.git('rev-parse', snap['head'] + '^').strip(), self.head)
        self.assertEqual(self.git('show', snap['head'] + ':tracked'), 'working\n')
        self.assertEqual(self.git('show', snap['head'] + ':untracked'), 'include me\n')
        self.assertNotIn('ignored', self.git('ls-tree', '--name-only', snap['head']).splitlines())
        self.assertEqual(before, (self.root / '.git/index').read_bytes())
        self.assertEqual(refs, self.git('show-ref'))
        self.assertEqual((self.root / 'tracked').read_text(encoding='utf-8'), 'working\n')
        self.assertEqual(self.git('show', '-s', '--format=%B', snap['head']).strip(),
                         f'review-code snapshot source={self.head}')
        # Staged deletion with the working file retained must restore that file.
        self.git('rm', '--cached', '-f', 'tracked')
        next_snap = self.snapshot()['snapshot']
        self.assertEqual(self.git('show', next_snap['head'] + ':tracked'), 'working\n')
        self.assertEqual(next_snap['tree'], snap['tree'])

    def test_base_bootstrap_and_ref_resolution(self):
        self.git('remote', 'add', 'origin', 'https://github.com/acme/demo.git')
        self.git('branch', '-M', 'main')
        self.git('checkout', '-qb', 'feature')
        self.write('tracked', 'feature change\n')
        self.git('add', 'tracked')
        self.git('commit', '-qm', 'Add feature behavior')
        feat_head = self.git('rev-parse', 'HEAD').strip()
        store = Path(self.temp.name) / 'bootstrap.json'
        result = subprocess.run(
            [sys.executable, str(SCRIPT), '--base', 'main', '--head', 'feature', '--store', str(store)],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn('## identity\n', result.stdout)
        self.assertIn('## commits\n', result.stdout)
        self.assertIn('Add feature behavior', result.stdout)
        self.assertLess(result.stdout.index('## commits\n'), result.stdout.index('## diff\n'))
        saved = json.loads(store.read_text(encoding='utf-8'))['context']
        self.assertEqual(saved['head'], feat_head)
        self.assertEqual(saved['base_ref'], 'main')
        self.assertEqual(saved['base_sha'], self.head)
        self.assertEqual(saved['merge_base'], self.head)
        self.assertEqual(saved['target'], 'main...feature')
        self.assertEqual(saved['repository'], 'acme/demo')
        self.assertIn('Add feature behavior', saved['commit_messages'])
        # Symbolic refs also resolve to full 40-hex SHAs with --merge-base/--head.
        sym = subprocess.run(
            [sys.executable, str(SCRIPT), '--merge-base', 'main', '--head', 'HEAD', '--json'],
            cwd=self.root, capture_output=True, text=True, encoding='utf-8',
        )
        self.assertEqual(sym.returncode, 0, sym.stdout + sym.stderr)
        parsed = json.loads(sym.stdout)
        self.assertEqual(parsed['merge_base'], self.head)
        self.assertEqual(parsed['head'], feat_head)

    def test_store_and_unborn_head(self):
        self.write('tracked', 'dirty\n')
        store = Path(self.temp.name) / 'context.json'
        output = self.snapshot('--store', str(store))
        saved = json.loads(store.read_text(encoding='utf-8'))['context']
        self.assertEqual(output['snapshot'], saved['snapshot'])
        self.assertEqual(saved['head'], saved['snapshot']['head'])
        self.assertEqual(saved['manifest'][0]['path'], 'tracked')
        self.git('checkout', '--orphan', 'unborn')
        self.snapshot(code=2)

    def test_session_ref_protects_snapshot_until_exit(self):
        self.write('tracked', 'reviewed\n')
        snap = self.snapshot()['snapshot']
        ref = 'refs/review-code/session/test-session/1'
        self.git('update-ref', ref, snap['head'])
        self.git('gc', '--prune=now')
        self.assertEqual(self.git('rev-parse', ref).strip(), snap['head'])
        self.git('cat-file', '-e', snap['head'])
        self.git('update-ref', '-d', ref)
        self.assertEqual(self.git('for-each-ref', '--format=%(refname)',
                                  'refs/review-code/session/'), '')

    def test_submodule_gitlink_and_dirty_content(self):
        child = Path(self.temp.name) / 'child'
        child.mkdir()
        parent = self.root
        self.root = child
        self.git('init', '-q')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.invalid')
        self.write('file', 'one\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'Child')
        child_head = self.git('rev-parse', 'HEAD').strip()
        self.root = parent
        self.git('-c', 'protocol.file.allow=always', 'submodule', 'add', '-q', str(child), 'module')
        self.write('module/file', 'dirty\n')
        snap = self.snapshot()['snapshot']
        self.assertEqual(self.git('ls-tree', snap['head'], 'module').split('\t')[0],
                         f'160000 commit {child_head}')
        self.assertEqual(snap['dirty_submodules'], ['module'])

    def test_untracked_clean_filter(self):
        self.git('config', 'filter.upper.clean', "tr 'a-z' 'A-Z'")
        self.write('.gitattributes', 'new filter=upper\n')
        self.write('new', 'lowercase\n')
        snap = self.snapshot()['snapshot']
        self.assertEqual(self.git('show', snap['head'] + ':new'), 'LOWERCASE\n')
        self.assertEqual((self.root / 'new').read_text(encoding='utf-8'), 'lowercase\n')

    def read_store(self, store, *args, code=0):
        result = subprocess.run([sys.executable, str(SCRIPT), '--from', str(store), *args],
                                cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, code, result.stderr)
        return result

    def test_invalid_store_never_advances_delivery(self):
        store = Path(self.temp.name) / 'batch.json'
        self.write('file', 'changed\n')
        self.snapshot('--store', str(store), '--chunk-bytes', '1024')
        good = store.read_bytes()
        for name, mutate in (
            ('chunk_bytes', lambda s: s.update(chunk_bytes=True)),
            ('chunks', lambda s: s.update(chunks=[])),
            ('metadata', lambda s: s['chunks'][0].update(consumed='false')),
            ('manifest', lambda s: s['context']['manifest'][0].update(path=None)),
            ('notes', lambda s: s['context'].update(notes=[None])),
            ('ranges', lambda s: s['context']['ranges'][0].update(start=True)),
            ('history', lambda s: s['context']['history'][0].update(commits='invalid')),
            ('snapshot', lambda s: s['context']['snapshot'].update(dirty_submodules=[{}])),
        ):
            with self.subTest(name):
                data = json.loads(good)
                mutate(data)
                store.write_text(json.dumps(data), encoding='utf-8')
                before = store.read_bytes()
                result = self.read_store(store, '--next', code=2)
                self.assertIn(name.encode(), result.stderr)
                self.assertNotIn(b'Traceback', result.stderr)
                self.assertEqual(result.stdout, b'')
                self.assertEqual(store.read_bytes(), before)

    def test_next_batches_reconstruct_both_sections_without_repeating_chunks(self):
        store = Path(self.temp.name) / "reviewer's batch.json"
        bound = 8192
        for n in range(12):
            self.write(f'part {n}.txt', 'quoted "π"\t\n' * 12)
        self.write('large.txt', ''.join(f'line {n}: café\n' for n in range(3500)))
        self.git('add', '.')
        self.git('commit', '-qm', 'Add files')
        result = subprocess.run([sys.executable, str(SCRIPT), '--merge-base', self.head, '--head', 'HEAD',
                                 '--prior-head', self.head, '--base-ref', self.head, '--store', str(store),
                                 '--chunk-bytes', str(bound)], cwd=self.root, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn(f"--from {shlex.quote(str(store))} --section delta-diff --next".encode(), result.stdout)
        saved = json.loads(store.read_bytes())
        self.assertFalse(any(c['consumed'] for c in saved['chunks']))
        for section in ('diff', 'delta-diff'):
            chunks = [c for c in saved['chunks'] if c['section'] == section]
            expected = [(c['path'], c['index']) for c in chunks]
            results = {}
            single = self.read_store(store, '--section', section, '--path', 'large.txt', '--chunk', '2', '--json')
            results['large.txt', 2] = json.loads(single.stdout)[section]['text']
            calls = 0
            while len(results) < len(expected):
                data = self.read_store(store, '--section', section, '--next', '--json').stdout
                self.assertLessEqual(len(data), bound)
                batch = json.loads(data)
                self.assertTrue(batch['chunks'])
                for c in batch['chunks']:
                    key = c['path'], c['index']
                    self.assertNotIn(key, results)
                    results[key] = c['text']
                self.assertEqual(batch['remaining'], len(expected) - len(results))
                calls += 1
            self.assertLess(calls, len(expected) - 1)
            text = ''.join(results[key] for key in expected)
            self.assertEqual(text, (saved['context'] if section == 'diff' else saved['context']['delta'])['diff'])
            before = store.read_bytes()
            self.assertIn(b'0 remaining', self.read_store(store, '--next', '--section', section).stdout)
            self.assertEqual(store.read_bytes(), before)
        self.assertTrue(all(c['consumed'] for c in json.loads(store.read_bytes())['chunks']))

    def test_next_markdown_and_oversized_line(self):
        store = Path(self.temp.name) / 'batch.json'
        self.write('a', 'one\n')
        self.write('b', 'two\n')
        self.write('c', 'x' * 2500 + '\n')
        self.snapshot('--store', str(store), '--chunk-bytes', '2048')
        self.read_store(store, '--next', '--path', 'b', code=2)
        batch = self.read_store(store, '--next').stdout
        self.assertLessEqual(len(batch), 2048)
        self.assertIn(b'+one\n', batch)
        self.assertIn(b'+two\n', batch)
        before = store.read_bytes()
        blocked = self.read_store(store, '--next', code=2)
        self.assertIn(b'--path=c --chunk', blocked.stderr)
        self.assertEqual(store.read_bytes(), before)
        missing = [c for c in json.loads(before)['chunks'] if not c['consumed']]
        self.assertEqual(len(missing), 1)
        self.assertTrue(missing[0]['oversized'])
        self.read_store(store, '--path', 'c', '--chunk', str(missing[0]['index']))
        self.assertIn(b'0 remaining', self.read_store(store, '--next').stdout)


if __name__ == '__main__':
    unittest.main()
