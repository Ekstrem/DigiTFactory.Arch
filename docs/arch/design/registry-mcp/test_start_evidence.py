"""Offline examples for reconciling one new BCC. No access to MCP, logs or credentials."""
from copy import deepcopy
import re
import unittest
from uuid import NAMESPACE_URL, uuid5

from contract import digest, sha, uuid


def reconcile(expected, accepted, read, counts):
    """Compare operator-confirmed metadata and a separate GET, not a new wire DTO.

    accepted is an extract, not the raw HTTP receipt. counts are independent
    observations of POSTs and durable Starts for the same operation. The caller
    must establish provenance and separately compare the document's business fields.
    """
    if not isinstance(accepted, dict):
        return 'check_journal'
    ref = accepted.get('ref')
    if (not isinstance(ref, dict) or set(ref) != {'kind', 'designId', 'documentId'} or ref['kind'] != 'bcc'
            or ref['designId'] != expected['designId']
            or not isinstance(ref['documentId'], str)
            or not re.fullmatch(uuid['pattern'], ref['documentId'])
            or any(accepted.get(key) != expected[key] for key in
                   ('environment', 'project', 'correlationToken', 'sourceFieldsHash'))
            or accepted.get('tool') != 'dtf_start' or accepted.get('status') != 'Draft'
            or type(accepted.get('revision')) is not int or accepted['revision'] != 1
            or accepted.get('modelEdition') != '1.0'):
        return 'check_journal'
    if not isinstance(read, dict) or not read or 'code' in read:
        return 'exact_get_only'
    doc = read.get('document')
    if (not isinstance(doc, dict) or read.get('ref') != ref or doc.get('id') != ref['documentId']
            or doc.get('boundedContextId', doc.get('id')) != ref['documentId']
            or doc.get('designId') != ref['designId']
            or type(doc.get('revision')) is not int
            or any(doc.get(key) != accepted[key] for key in
                   ('status', 'modelEdition', 'revision', 'sourceFieldsHash'))
            or ('project' in doc and doc['project'] != accepted['project'])
            or doc.get('sourceFields') != {'project': expected['project']}
            or digest(doc['sourceFields']) != doc['sourceFieldsHash']
            or not isinstance(doc.get('contentHash'), str)
            or not re.fullmatch(sha['pattern'], doc['contentHash'])
            or any(doc.get(key) != expected[key] for key in ('name', 'subdomain', 'contentHash'))):
        return 'drift'
    if counts != (1, 1) or any(type(n) is not int for n in counts):
        return 'check_journal'
    return 'metadata_match'


class FirstDraft(unittest.TestCase):
    def setUp(self):
        def id_for(name):
            return str(uuid5(NAMESPACE_URL, 'urn:synthetic:' + name))

        source = {'project': 'DTF'}
        self.expected = dict(environment='dtf-test', project='DTF', designId=id_for('design'),
                             name='Example', subdomain='Example area', correlationToken=id_for('op'),
                             contentHash=digest('synthetic'), sourceFieldsHash=digest(source))
        ref = dict(kind='bcc', designId=id_for('design'), documentId=id_for('receipt'))
        self.accepted = dict(tool='dtf_start', environment='dtf-test', project='DTF', ref=ref,
                             correlationToken=id_for('op'), status='Draft', revision=1,
                             modelEdition='1.0', sourceFieldsHash=digest(source))
        doc = dict(id=id_for('receipt'), designId=id_for('design'), status='Draft',
                   name='Example', subdomain='Example area', revision=1, modelEdition='1.0',
                   contentHash=digest('synthetic'), sourceFieldsHash=digest(source),
                   project='DTF', sourceFields=source)
        self.read = dict(ref=ref.copy(), document=doc)

    def test_receipt_not_design_id_selects_exact_document(self):
        self.assertEqual(reconcile(self.expected, self.accepted, self.read, (1, 1)), 'metadata_match')
        self.read['ref']['documentId'] = self.expected['designId']
        self.assertEqual(reconcile(self.expected, self.accepted, self.read, (1, 1)), 'drift')

    def test_unknown_post_is_not_projection_delay(self):
        self.assertEqual(reconcile(self.expected, None, self.read, (1, 1)), 'check_journal')
        for code in ('unauthenticated', 'permission_denied', 'projection_pending'):
            with self.subTest(code=code):
                error = dict(code=code, retryable=(code == 'projection_pending'))
                self.assertEqual(reconcile(self.expected, self.accepted, error, None), 'exact_get_only')

    def test_receipt_must_be_for_this_intent(self):
        for key, wrong in [('environment', 'another'), ('project', 'Other'), ('tool', 'dtf_save'),
                           ('correlationToken', 'different'), ('revision', True), ('revision', 2),
                           ('sourceFieldsHash', None), ('ref', {}), ('ref', None), ('status', 'Published')]:
            with self.subTest(field=key):
                other = {**self.accepted, key: wrong}
                self.assertEqual(reconcile(self.expected, other, self.read, (1, 1)), 'check_journal')

    def test_hashes_alone_do_not_prove_exact_read(self):
        no_detail = dict(self.read, document=None)
        self.assertEqual(reconcile(self.expected, self.accepted, no_detail, (1, 1)), 'drift')
        for key, wrong in [('subdomain', 'Other'), ('designId', 'different'), ('revision', True),
                           ('boundedContextId', None), ('modelEdition', '2.0'), ('project', 'Other'),
                           ('sourceFields', {}), ('contentHash', digest('other')), ('status', 'Published')]:
            with self.subTest(field=key):
                read = deepcopy(self.read)
                read['document'][key] = wrong
                self.assertEqual(reconcile(self.expected, self.accepted, read, (1, 1)), 'drift')

    def test_nested_project_is_required_even_without_redundant_top_level_project(self):
        doc = self.read['document']
        del doc['project']
        self.assertEqual(reconcile(self.expected, self.accepted, self.read, (1, 1)), 'metadata_match')
        doc['project'] = None
        self.assertEqual(reconcile(self.expected, self.accepted, self.read, (1, 1)), 'drift')
        del doc['project'], doc['sourceFields']['project']
        self.assertEqual(reconcile(self.expected, self.accepted, self.read, (1, 1)), 'drift')

    def test_http_counter_is_not_the_durable_event_counter(self):
        for counts in (None, (1, None), (1, 0), (1, 2), (2, 1), (1, True)):
            with self.subTest(counts=counts):
                self.assertEqual(reconcile(self.expected, self.accepted, self.read, counts), 'check_journal')


if __name__ == '__main__':
    unittest.main()
