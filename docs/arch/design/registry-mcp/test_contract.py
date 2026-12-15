"""Offline examples, never use these generated IDs to write a registry."""
import json
from pathlib import Path
import unittest
from uuid import NAMESPACE_URL, uuid5
from contract import ROUTES, catalogue, digest, lock


class Handoff(unittest.TestCase):
    def setUp(self):
        self.rows = []
        for k, (_, field) in ROUTES.items():
            id_ = str(uuid5(NAMESPACE_URL, 'urn:test:' + k))
            ref = dict(kind=k, designId=id_, documentId=id_)
            if k in ('cmd', 'qry'):
                ref['apiVersion'] = '1.0.0'
            doc = dict(designId=id_, status='Published', sourceFields={'project':'DTF'},
                       revision=2, modelEdition='1.1', contentHash=digest(k),
                       sourceFieldsHash=digest({'project':'DTF'}))
            doc[field] = id_
            if 'apiVersion' in ref:
                doc['apiVersion'] = ref['apiVersion']
            self.rows.append((ref,doc))
        self.service = self.rows[0][0]['documentId']

    def pin(self):
        return lock('test', 'DTF', self.service, self.rows)

    def test_real_dtf_snapshots_are_not_joinable_by_design_id(self):
        base = Path(__file__).resolve().parent.parent / 'migration' / 'snapshot'
        def select(file, key):
            entries = json.loads((base/file).read_text(encoding='utf-8-sig'))['items']
            ids = [e['designId'] for e in entries if e.get(key)=='QueryApiCanvas' and e.get('project')=='DTF']
            self.assertEqual(len(ids), 1)
            return ids[0]
        self.assertNotEqual(select('bcc-registry.snapshot.json','name'),
                            select('adc-aggregates.snapshot.json','contextName'))

    def test_exposure(self):
        tools = catalogue('reader')['tools']
        self.assertEqual({t['name'] for t in tools},{'dtf_get','dtf_list','dtf_pull','dtf_schema'})
        self.assertTrue(all(t['annotations']['readOnlyHint'] for t in tools))
        author = catalogue('author')['tools']
        self.assertEqual(len({t['name'] for t in author}), 10)
        for t in author:
            self.assertFalse(t['inputSchema']['additionalProperties'])
        with self.assertRaises(PermissionError):
            catalogue('unknown')

    def test_order_and_no_document_copy(self):
        value, expected = self.pin()
        self.rows.reverse()
        self.assertEqual(expected, self.pin()[1])
        self.assertNotIn('"sourceFields"', json.dumps(value))
        self.assertNotIn('"document"', json.dumps(value))

    def test_release_identity_includes_environment(self):
        trial, trial_id = lock('dtf-test', 'DTF', self.service, self.rows)
        work, work_id = lock('production', 'DTF', self.service, self.rows)
        self.assertEqual(trial['items'], work['items'])
        self.assertNotEqual(trial_id, work_id)
        self.assertNotEqual(digest({**trial, 'environment': work['environment']}), trial_id)

    def test_bcc_detail_alias_with_frozen_v1_vector(self):
        # Reconstruct only metadata, not domain content. This never calls an API.
        vector = Path(__file__).with_name('query-api-canvas.release-v1.json')
        expected = json.loads(vector.read_text(encoding='utf-8'))
        release = expected['release']
        rows = []
        for item in release['items']:
            ref = item['ref']
            doc = {k:v for k,v in item.items() if k != 'ref'}
            doc.update(status='Published', sourceFields={'project':release['project']},
                       designId=ref['designId'])
            if 'apiVersion' in ref:
                doc['apiVersion'] = ref['apiVersion']
            key = 'id' if ref['kind'] == 'bcc' else ROUTES[ref['kind']][1]
            doc[key] = ref['documentId']
            rows.append((ref,doc))
        actual = lock(release['environment'], release['project'], release['service'], rows)
        self.assertEqual(actual, (release, expected['releaseId']))
        self.assertEqual(actual[1], 'a2c43c0ba40205f667fbd38374c5c2239b83edb1d7683eea085d596155aba5f8')

    def test_no_guessing_document_id(self):
        ref, bcc = self.rows[0]
        bcc['designId'] = ref['designId'] = str(uuid5(NAMESPACE_URL, 'urn:test:design'))
        expected = self.pin()
        bcc['id'] = ref['documentId']
        self.assertEqual(self.pin(), expected)
        for key in ('id', 'boundedContextId'):
            original = bcc[key]
            for wrong in (ref['designId'], None):
                bcc[key] = wrong
                with self.assertRaisesRegex(ValueError, 'identity'):
                    self.pin()
            bcc[key] = original
        del bcc['id'], bcc['boundedContextId']
        with self.assertRaisesRegex(ValueError, 'identity'):
            self.pin()
        bcc['id'] = ref['documentId']
        aggregate = self.rows[1][1]
        aggregate['id'] = aggregate.pop('aggregateDesignId')
        with self.assertRaisesRegex(ValueError, 'identity'):
            self.pin()

    def test_drift(self):
        expected = self.pin()[1]
        doc = self.rows[-1][1]
        for field, new in [('sourceFieldsHash',digest('annotation')), ('contentHash',digest('change')),
                           ('revision',3), ('modelEdition','1.2')]:
            old = doc[field]
            doc[field] = new
            self.assertNotEqual(self.pin()[1], expected)
            doc[field] = old

    def test_bad_document(self):
        doc = self.rows[-1][1]
        for field, bad in [('apiVersion','0.0.1'), ('queryApiId','other'), ('status','Draft'),
                           ('status','Deprecated'), ('sourceFields',{}), ('project','Chat'), ('contentHash',None)]:
            old = doc.copy()
            doc[field] = bad
            with self.assertRaises(ValueError):
                self.pin()
            doc.clear()
            doc.update(old)

    def test_missing_and_duplicate(self):
        self.rows.append(self.rows[1])
        with self.assertRaisesRegex(ValueError,'ambiguous'):
            self.pin()
        self.rows = self.rows[:-2]
        with self.assertRaisesRegex(ValueError,'incomplete'):
            self.pin()


if __name__ == '__main__':
    unittest.main()
