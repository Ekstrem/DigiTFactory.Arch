"""Offline examples, never use these generated IDs to write a registry."""
import json
from copy import deepcopy
from pathlib import Path
import unittest
from uuid import NAMESPACE_URL, uuid5
from contract import ROUTES, catalogue, check_pages_sources, digest, lock
from pages_links import check_pages_links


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
        expected, rows = self.frozen_rows()
        release = expected['release']
        actual = lock(release['environment'], release['project'], release['service'], rows)
        self.assertEqual(actual, (release, expected['releaseId']))
        self.assertEqual(actual[1], 'a2c43c0ba40205f667fbd38374c5c2239b83edb1d7683eea085d596155aba5f8')

    @staticmethod
    def frozen_rows():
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
        return expected, rows

    def test_command_pin_never_falls_back_to_publication(self):
        # Observed in a read-only dtf-test GET. The nested digest is for editable content.
        expected, rows = self.frozen_rows()
        release = expected['release']
        cmd = next(d for ref, d in rows if ref['kind'] == 'cmd')
        nested = '66c1b968530415a9479b7de039d854d04dea4de89343ca5a4d2b113f5ba6317d'
        cmd['publication'] = {'version': 2, 'contentHash': nested}

        def pin():
            return lock(release['environment'], release['project'], release['service'], rows)

        self.assertEqual(pin(), (release, expected['releaseId']))
        for field in ('revision', 'contentHash'):
            with self.subTest(missing=field):
                original = cmd.pop(field)
                with self.assertRaisesRegex(ValueError, 'not_ready'):
                    pin()
                cmd[field] = original
        cmd['contentHash'] = nested
        # This self-consistent variant returned stale_release on the live test reader.
        self.assertEqual(pin()[1], '88db843971b47bb56a26268d9c33e789229798492d8c37c6f9e90d953c053a4b')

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

    def test_wire_metadata(self):
        for field, value in [('revision', True), ('revision', 2.0), ('revision', -1), ('revision', 2**64),
                             ('contentHash', 'bad'), ('sourceFieldsHash', 'A'*64), ('contentHash', '0'*64+'\n'),
                             ('modelEdition', '1.x'), ('modelEdition', '١.٠'), ('sourceFields', ['DTF'])]:
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                rows = deepcopy(self.rows)
                rows[1][1][field] = value
                lock('dtf-test', 'DTF', self.service, rows)

    def test_wire_refs_and_release_limit(self):
        for kind, field, value in [('bcc','apiVersion','1.0.0'), ('adc','private','not part of ref'),
                                  ('mv','documentId','x'), ('cmd','apiVersion',''), ('qry','apiVersion',None),
                                  ('adc','designId',self.service.upper())]:
            with self.subTest(kind=kind, field=field), self.assertRaisesRegex(ValueError,'identity'):
                rows = deepcopy(self.rows)
                r, d = next(pair for pair in rows if pair[0]['kind'] == kind)
                r[field] = value
                d[ROUTES[kind][1] if field=='documentId' else field] = value
                lock('dtf-test', 'DTF', self.service, rows)
        while len(self.rows) < 101:
            r, d = deepcopy(self.rows[1])
            r['documentId'] = d['aggregateDesignId'] = str(uuid5(NAMESPACE_URL, f'urn:test:{len(self.rows)}'))
            self.rows.append((r,d))
        self.assertEqual(len(lock('dtf-test','DTF',self.service,self.rows[:-1])[0]['items']),100)
        with self.assertRaisesRegex(ValueError,'release size'):
            self.pin()


class PagesProvenance(unittest.TestCase):
    """Only synthetic metadata: no files containing pull bodies or publishable tabs."""

    def setUp(self):
        rows = []
        for k, (_, field) in ROUTES.items():
            design = str(uuid5(NAMESPACE_URL, 'urn:design:' + k))
            doc_id = str(uuid5(NAMESPACE_URL, 'urn:document:' + k))
            r = dict(kind=k, designId=design, documentId=doc_id)
            d = dict(designId=design, status='Published', sourceFields={'project':'DTF'},
                     revision=1, modelEdition='1.0', contentHash=digest(k), sourceFieldsHash=digest('DTF'))
            d['id' if k=='bcc' else field] = doc_id
            if k in ('cmd','qry'):
                r['apiVersion'] = d['apiVersion'] = '1.0.0'
            rows.append((r, d))
        self.rows = rows

    def fixture(self, env='dtf-test'):
        service = self.rows[0][0]['documentId']
        value, rid = lock(env, 'DTF', service, self.rows)
        refs = [r for r, _ in self.rows]
        ordered = [i['ref'] for i in value['items']]
        tabs, pulls = {}, []
        for r, d in self.rows:
            k = r['kind']
            select = dict(kind=k, documentId=r['documentId'])
            pulls.append((select, dict(releaseId=rid, refs=deepcopy(ordered), document=deepcopy(d))))
            source = dict(designId=d['designId'], documentId=r['documentId'], revision=d['revision'],
                          modelEdition=d['modelEdition'])
            if 'apiVersion' in d:
                source['apiVersion'] = d['apiVersion']
            tabs[k] = dict(source=source)
        return dict(environment=env, refs=deepcopy(refs), release_id=rid,
                    pinned=dict(releaseId=rid, release=deepcopy(value)), pulls=pulls,
                    pages=dict(format='dma-pages-v1', releaseId=rid, project='DTF', service=service, tabs=tabs))

    def test_select_order_independent_no_copy_or_mutation(self):
        for env in ('dtf-test','production'):
            case = self.fixture(env)
            case['pulls'].reverse()
            before = deepcopy(case)
            self.assertIsNone(check_pages_sources(**case))
            self.assertEqual(before, case)

    def test_self_consistency_is_not_authority(self):
        other = self.fixture('production')
        case = self.fixture()
        for key in ('environment', 'release_id', 'refs'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                # All responses, lock and tabs agree with each other, not the independent anchor.
                changed = deepcopy(other)
                if key == 'refs':
                    changed[key][0]['documentId'] = changed[key][0]['designId']
                else:
                    changed[key] = case[key]
                check_pages_sources(**changed)

    def test_rehashed_noncanonical_lock_is_not_a_pin(self):
        for mode in ('service', 'project', 'order', 'extra_field', 'boolean_revision'):
            case = self.fixture()
            release = case['pinned']['release']
            if mode == 'service': release['service'] = self.rows[0][0]['designId']
            if mode == 'project': release['project'] = 'other'
            if mode == 'order': release['items'].reverse()
            if mode == 'extra_field': release['items'][0]['extra'] = 1
            if mode == 'boolean_revision': release['items'][0]['revision'] = True
            rid = digest(release)
            case['release_id'] = case['pinned']['releaseId'] = case['pages']['releaseId'] = rid
            for _, response in case['pulls']:
                response['releaseId'] = rid
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError,'stale release'):
                check_pages_sources(**case)

    def test_selection_not_positional_or_partial(self):
        for mode in ('missing','duplicate','wrong_select','swapped_documents','wrong_refs_order',
                     'missing_ref','wrong_release','index_only','tool_failure'):
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                case = self.fixture()
                calls = case['pulls']
                select, result = calls[-1]
                if mode == 'missing': calls.pop()
                if mode == 'duplicate': calls[-1] = calls[0]
                if mode == 'wrong_select': select['documentId'] = result['document']['designId']
                if mode == 'swapped_documents':
                    first = calls[0][1]
                    first['document'], result['document'] = result['document'], first['document']
                if mode == 'wrong_refs_order': result['refs'].reverse()
                if mode == 'missing_ref': result['refs'].pop()
                if mode == 'wrong_release': result['releaseId'] = digest('other')
                if mode == 'index_only': del result['document']
                if mode == 'tool_failure': result['isError'] = True
                check_pages_sources(**case)

    def test_one_stale_document_rejects_all(self):
        for field, bad in [('revision',2), ('revision',True), ('modelEdition','1.1'), ('apiVersion','2.0.0'),
                           ('contentHash',digest('other')), ('sourceFieldsHash',digest('changed annotations')),
                           ('project','other'), ('sourceFields',{'project':'other'}), ('status','Draft')]:
            with self.subTest(field=field), self.assertRaises(ValueError):
                case = self.fixture()
                case['pulls'][-1][1]['document'][field] = bad
                check_pages_sources(**case)

    def test_correct_release_wrong_projection(self):
        case = self.fixture()
        del case['pages']['tabs']['mv']
        with self.assertRaisesRegex(ValueError,'Pages identity'):
            check_pages_sources(**case)
        for key, bad in [('service', self.rows[0][0]['designId']), ('project','other'), ('releaseId',digest('other'))]:
            with self.subTest(key=key), self.assertRaisesRegex(ValueError,'Pages identity'):
                case = self.fixture()
                case['pages'][key] = bad
                check_pages_sources(**case)
        for field, bad in [('revision',2), ('revision',True), ('revision',1.0), ('modelEdition','1.2'),
                           ('designId',self.rows[0][0]['designId']), ('apiVersion','1.0.1'), ('contentHash',digest('x'))]:
            with self.subTest(field=field), self.assertRaisesRegex(ValueError,'Pages source: cmd'):
                case = self.fixture()
                case['pages']['tabs']['cmd']['source'][field] = bad
                check_pages_sources(**case)

    def test_browser_precision_does_not_change_registry_v1(self):
        self.rows[1][1]['revision'] = 2**53-1
        check_pages_sources(**self.fixture())
        self.rows[1][1]['revision'] += 1
        case = self.fixture()  # still representable by Registry
        with self.assertRaisesRegex(ValueError,'Pages source: adc'):
            check_pages_sources(**case)

    def links_fixture(self):
        case = self.fixture()
        docs = {s['kind']: r['document'] for s, r in case['pulls']}
        tabs = case['pages']['tabs']
        for k in ('adc', 'mv'):
            docs[k]['sourceFields']['producerServiceDesignId'] = docs['bcc']['designId']
        relation = dict(targetContext='OtherContext', pattern='Supplier')
        docs['bcc'].update(name='SampleContext', relationships=[dict(relation, note='private')])
        tabs['bcc'].update(name='SampleContext', relationships=[relation])
        transitions = [{'from':'New', 'command':'Create', 'to':'Draft'},
                       {'from':'Draft', 'command':'Close', 'to':'Closed'}]
        docs['adc'].update(name='Record', commands=[dict(name='Create'), dict(name='Close')],
                           transitions=transitions, events=[dict(name='Closed', when='Close'),
                                                          dict(name='Created', when='Create')])
        tabs['adc'].update(name='Record', transitions=[dict(transitions[0], event='Created'),
                                                      dict(transitions[1], event='Closed')])
        for obj in (docs, tabs):
            obj['mv']['views'] = []
            for kind in ('cmd', 'qry'):
                obj[kind]['endpoints'] = []
        for command, event, table in [('Create','Created','current'), ('Close','Closed','history')]:
            pk = ['id'] if table == 'current' else ['id', 'revision']
            rule = dict(event=event, action='INSERT')
            docs['mv']['views'].append(dict(tableName=table, projections=[dict(rule, affected=pk)],
                                             indexDefinitions=[dict(kind='PrimaryKey', columns=pk)]))
            tabs['mv']['views'].append(dict(tableName=table, projections=[rule], primaryKey=pk.copy()))
            cmd = dict(method='POST', command=command, requestDto=command+'Request')
            qry = dict(method='GET', mvSource=table, responseDto=event+'Response')
            write = '/api/v1/commands/records/'+command.lower()
            read = '/api/v1/queries/records/'+table
            docs['cmd']['endpoints'].append(dict(cmd, uri=write))
            docs['qry']['endpoints'].append(dict(qry, uri=read+'?scope='))
            tabs['cmd']['endpoints'].append(dict(cmd, path=write, parameters=[],
                body=[dict(name='id', type='string', required=True)]))
            tabs['qry']['endpoints'].append(dict(qry, path=read, parameters=[
                {'in':'query', 'name':'scope', 'type':'string', 'required':False}]))
        return case

    def test_links_match_by_key_not_position(self):
        case = self.links_fixture()
        for kind, field in [('adc','transitions'), ('mv','views'), ('cmd','endpoints'), ('qry','endpoints')]:
            case['pages']['tabs'][kind][field].reverse()
        case['pulls'] = reversed(case['pulls'])
        self.assertIsNone(check_pages_links(**case))

    def test_correct_refs_with_wrong_links(self):
        for path, value in [
                (('bcc','relationships',0,'pattern'), 'Other'),
                (('adc','name'), 'OtherRecord'),
                (('adc','transitions',1,'to'), 'Draft'),
                (('mv','views',1,'primaryKey'), ['revision','id']),
                (('mv','views',0,'projections',0,'action'), 'UPSERT'),
                (('mv','views',0,'projections',0,'event'), 'Closed'),
                (('cmd','endpoints',0,'command'), 'Close'),
                (('cmd','endpoints',0,'requestDto'), 'CloseRequest'),
                (('qry','endpoints',0,'path'), '/api/v2/queries/records/current'),
                (('qry','endpoints',1,'responseDto'), 'CreatedResponse'),
                (('qry','endpoints',1,'method'), 'POST'),
                (('qry','endpoints',1,'mvSource'), 'current')]:
            case = self.links_fixture()
            row = case['pages']['tabs']
            for key in path[:-1]:
                row = row[key]
            row[path[-1]] = value
            check_pages_sources(**case)  # all five refs and revision axes still match
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, 'Pages mismatch'):
                check_pages_links(**case)

    def test_reject_swapped_events_ambiguous_sources_and_duplicate_routes(self):
        for mode in ('swap', 'owner', 'ambiguous', 'missing', 'two_keys', 'aliases', 'stale'):
            case = self.links_fixture()
            docs = {s['kind']: r['document'] for s, r in case['pulls']}
            tabs = case['pages']['tabs']
            if mode == 'swap':
                a, b = tabs['adc']['transitions']
                a['event'], b['event'] = b['event'], a['event']
            if mode == 'owner': docs['mv']['sourceFields']['producerServiceDesignId'] = case['pages']['service']
            if mode == 'ambiguous': docs['adc']['events'].append(dict(name='Updated', when='Close'))
            if mode == 'missing': del docs['adc']['events'][1]['when']
            if mode == 'two_keys': docs['mv']['views'][1]['indexDefinitions'] *= 2
            if mode == 'aliases':
                for i, var in enumerate(('{id}', '{key}')):
                    path = '/api/v1/queries/records/'+var
                    docs['qry']['endpoints'][i]['uri'] = tabs['qry']['endpoints'][i]['path'] = path
            if mode == 'stale': tabs['cmd']['source']['revision'] += 1
            with self.subTest(mode=mode), self.assertRaises(ValueError):
                check_pages_links(**case)

    def test_correct_route_wrong_parameter_location(self):
        case = self.links_fixture()
        docs = {s['kind']: r['document'] for s, r in case['pulls']}
        command = case['pages']['tabs']['cmd']['endpoints'][1]
        command['path'] = docs['cmd']['endpoints'][1]['uri'] = '/api/v1/commands/records/{key}/close'
        param = {'in':'path', 'name':'key', 'type':'string', 'required':True}
        command['parameters'] = [param]
        check_pages_links(**case)
        for params in ([], [dict(param, name='id')], [dict(param, **{'in':'query'})],
                       [param, dict(param, format='uuid')]):
            command['parameters'] = params
            with self.subTest(params=params), self.assertRaisesRegex(ValueError, 'path parameters'):
                check_pages_links(**case)
        command['parameters'] = [param]
        command['body'][0]['name'] = 'key'
        with self.assertRaisesRegex(ValueError, 'body/path'):
            check_pages_links(**case)


if __name__ == '__main__':
    unittest.main()
