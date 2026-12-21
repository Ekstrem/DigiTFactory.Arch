"""Synthetic fragments for the in-memory join. Not Registry documents."""
import unittest
from copy import deepcopy

from reaction_types import check_reaction_types


def field(name, ref, nullable=False):
    return dict(name=name, schemaRef=ref, required=True, nullable=nullable)


def obj(name, *fields):
    return dict(name=name, type='object', fields=list(fields))


class ReactionTypes(unittest.TestCase):
    def setUp(self):
        keys = ['sourceTrigger', 'selectionSpecification', 'integrationEventContract', 'deliveryPlan']
        root = dict(name='IntegrationReaction', isRoot=True, attributes=[
            dict(name=k, type=k, required=False, cardinality='0..1') for k in keys])
        self.aggregate = dict(valueObjects=[root] + [dict(name=k, attributes=[
            dict(name='example', type=t, required=True, cardinality='1..*' if k == 'deliveryPlan' else '1')
        ]) for k, t in zip(keys, ['string', 'Expression', 'ContractVersion', 'Binding'])])
        catalog = [dict(name='Text', type='string'), dict(name='Op', type='string', enum=['eq', 'ne']),
                   dict(name='CompareTag', type='string', enum=['compare']),
                   dict(name='PresentTag', type='string', enum=['present']),
                   obj('Compare', field('kind', 'CompareTag'), field('op', 'Op')),
                   obj('Present', field('kind', 'PresentTag')),
                   dict(name='Choice', type='oneOf', variants=['Compare', 'Present']),
                   dict(name='List', type='array', minItems=1, itemsRef='Choice')]
        catalog.extend(obj(k, field('example', t)) for k, t in zip(keys, ['Text', 'Choice', 'Text', 'List']))
        self.cmd = dict(routeProfile='versioned-split-v1', schemaCatalog=catalog + [
            obj('Draft', field('name', 'Text', True), *(field(k, k, True) for k in keys))],
            endpoints=[dict(operationId='SaveReactionDraft', requestDto='Write')],
            requestDtos=[dict(name='Write', fields=[dict(field('draft', 'Draft'), type='object', source='body')])])
        self.qry = dict(routeProfile='versioned-split-v1', schemaCatalog=deepcopy(catalog), endpoints=[], responseDtos=[])
        for op, label in [('GetReaction', 'Now'), ('GetPublishedReactionRevision', 'Then')]:
            self.qry['endpoints'].append(dict(operationId=op, responseDto=label))
            self.qry['responseDtos'].append(dict(name=label, fields=[
                dict(name=k, schemaRef=k, required=True,
                     type='object | null' if label == 'Now' or k == 'selectionSpecification' else 'object')
                for k in keys]))
        self.read = {n['name']: n for n in self.qry['schemaCatalog']}

    def check(self):
        check_reaction_types(self.aggregate, self.cmd, self.qry)

    def test_local_aliases_order_and_unrelated_types_do_not_change_shape(self):
        self.check()
        self.read['Op']['name'] = 'ReadOp'
        self.read['Op']['enum'].reverse()
        self.read['Compare']['fields'][1]['schemaRef'] = 'ReadOp'
        self.read['Compare']['fields'].reverse()
        self.read['Choice']['variants'].reverse()
        self.qry['schemaCatalog'].reverse()
        before = deepcopy(self.qry)
        self.check()
        self.assertEqual(self.qry, before)

    def test_loss_of_nested_operator_with_unchanged_root_name(self):
        self.read['Op']['enum'].remove('ne')
        with self.assertRaises(ValueError):
            self.check()

    def test_substitution_only_in_history(self):
        self.qry['responseDtos'][1]['fields'][1]['schemaRef'] = 'sourceTrigger'
        with self.assertRaisesRegex(ValueError, 'published.selectionSpecification'):
            self.check()

    def test_dangling_and_cyclic_array_items(self):
        for target in ['unknown', 'List', 'deliveryPlan']:
            self.read['List']['itemsRef'] = target
            with self.subTest(target=target), self.assertRaisesRegex(ValueError, 'missing or cyclic'):
                self.check()

    def test_identical_but_wrong_cardinality_in_both_documents(self):
        for doc in (self.cmd, self.qry):
            next(n for n in doc['schemaCatalog'] if n['name'] == 'List')['minItems'] = 0
        with self.assertRaisesRegex(ValueError, 'deliveryPlan.example'):
            self.check()

    def test_same_string_substitution_in_both_documents(self):
        for doc in (self.cmd, self.qry):
            next(n for n in doc['schemaCatalog'] if n['name'] == 'List')['itemsRef'] = 'Text'
        with self.assertRaisesRegex(ValueError, 'deliveryPlan.example'):
            self.check()

    def test_nested_required_and_nullable_are_independent(self):
        member = self.read['Compare']['fields'][1]
        for key in ('nullable', 'required'):
            member[key] = not member[key]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.check()
            member[key] = not member[key]

    def test_missing_operation_and_duplicate_node(self):
        self.qry['schemaCatalog'].append(self.read['Op'])
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.check()
        self.qry['schemaCatalog'].pop()
        self.cmd['endpoints'].clear()
        with self.assertRaisesRegex(ValueError, 'missing or malformed'):
            self.check()

    def test_draft_null_is_not_a_missing_key(self):
        self.cmd['schemaCatalog'][-1]['fields'][1]['required'] = False
        with self.assertRaisesRegex(ValueError, 'draft.sourceTrigger'):
            self.check()
