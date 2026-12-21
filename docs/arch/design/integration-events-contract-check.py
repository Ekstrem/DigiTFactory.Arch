"""Read-only conformance model for the two Integration Events examples.

Set no endpoints or credentials. Uses checked-in golden Chat data and an in-memory
Board/adaptor fixture. Not a service implementation, a network test or a Registry release.
"""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import uuid

CHAT_TYPE = 'chat.message-addressed.v1'
BOARD_TYPE = 'board.task-status-changed.v1'
BOARD_NAMESPACE = uuid.uuid5(uuid.NAMESPACE_URL, f'urn:dtf:fixtures:{BOARD_TYPE}')
STATUS_OPTIONS = {'ToDo': 'fixture-opt-todo', 'В работе': 'fixture-opt-progress', 'Закрыта': 'fixture-opt-done'}


def chat_model(*, method, result, root, recipients, event_version, message_id, token):
    if method != 'SendMessage' or result == 'Exception':
        return []
    assert result in {'Success', 'WithWarnings'} and type(event_version) is int
    message = str(uuid.UUID(message_id))
    outgoing = []
    for product, role in dict.fromkeys(recipients):
        # Mirror .NET Guid(byte[]) compatibility, not a security use of MD5.
        fields = [CHAT_TYPE, uuid.UUID(message).hex, product, role]
        event_id = str(uuid.UUID(bytes_le=hashlib.md5('|'.join(fields).encode(), usedforsecurity=False).digest()))
        outgoing.append({'eventId': event_id, 'eventType': CHAT_TYPE, 'occurredAt': event_version,
                         'version': event_version, 'product': root[0], 'messageId': message,
                         'from': root[1], 'to': f'{role}@{product}',
                         'correlationId': str(uuid.UUID(token))})
    return outgoing


def chat_golden(path):
    source = path.read_text(encoding='utf-8')
    payloads = []
    for name in ('FIRST', 'SECOND'):
        match = re.search(rf'const {name}: &str = concat!\((.*?)\n\s*\);', source, re.S)
        assert match is not None, f'missing Rust golden fixture {name}'
        payloads.append(json.loads(''.join(re.findall(r'r#"(.*?)"#', match.group(1), re.S))))
    return payloads


def sse_frame(payload, private_position):
    # Position is held by the journal; it is not the public resume cursor.
    assert private_position >= 1
    return f'id: {payload["eventId"]}\nevent: {payload["eventType"]}\ndata: {json.dumps(payload)}\n\n'


@dataclass(frozen=True)
class Snapshot:
    generation: int
    commit: str
    rules_epoch: int
    statuses: dict[str, str]


def board_transition(product, previous, current, *, descendant, rebuild=False):
    if (rebuild or previous is None or current.generation <= previous.generation
        or current.commit == previous.commit or not descendant or current.rules_epoch != previous.rules_epoch):
        return []
    result = []
    for card in sorted(previous.statuses.keys() & current.statuses.keys()):
        before, after = previous.statuses[card], current.statuses[card]
        if before == after:
            continue
        fields = [product, card, current.generation, current.commit, before, after]
        event_id = str(uuid.uuid5(BOARD_NAMESPACE, json.dumps(fields, ensure_ascii=False, separators=(',', ':'))))
        payload = dict(eventId=event_id, product=product, cardId=card, previousStatus=before,
                       status=after, sourceGeneration=current.generation, sourceCommit=current.commit)
        result.append(payload)
    return result


class FakeAdapter:
    """Separates internal mapping and external desired state; never performs I/O."""
    def __init__(self):
        self.key = ('board-test', 'TEST-101')
        self.field = ('fixture-project', 'fixture-item-101', 'fixture-field-status')
        self.status_fields = {self.field: STATUS_OPTIONS['ToDo']}
        self.writes = []
        self.position = {}
        self.confirmed_ids = set()

    def apply(self, payload, *, fault=None):
        key = (payload['product'], payload['cardId'])
        if key != self.key or payload['status'] not in STATUS_OPTIONS or payload['previousStatus'] not in STATUS_OPTIONS:
            return 'unmapped'
        if payload['previousStatus'] == payload['status']:
            return 'invalid_transition'
        generation, event = payload['sourceGeneration'], payload['eventId']
        if event in self.confirmed_ids:
            return 'duplicate'
        position = self.position.get(key, 0)
        if generation < position:
            return 'stale'
        if generation == position:
            return 'conflict'
        existing, desired = self.status_fields[self.field], STATUS_OPTIONS[payload['status']]
        if desired != existing:
            if existing != STATUS_OPTIONS[payload['previousStatus']]:
                return 'conflict'
            if fault == 'before_write':
                return 'retry'
            self.status_fields[self.field] = desired
            self.writes.append((*self.field, desired))
            if fault == 'lost_reply':
                return 'retry'
        self.position[key] = generation
        self.confirmed_ids.add(event)
        return 'already_desired' if desired == existing else 'applied'


def check_chat():
    root = Path(__file__).resolve().parents[4]
    path = root / 'Chat.Rust/crates/chat-storage/src/integration_log.rs'
    golden = chat_golden(path)
    expected = golden[0]
    args = dict(method='SendMessage', result='Success', root=('Chat', '@BE'),
                recipients=[('Chat', '@DO'), ('XDiary', '@TE'), ('Chat', '@DO')],
                event_version=1_000, message_id=expected['messageId'], token=expected['correlationId'])
    modeled = chat_model(**args)
    assert modeled == golden and chat_model(**{**args, 'result': 'WithWarnings'}) == golden
    assert chat_model(**{**args, 'result': 'Exception'}) == []
    assert chat_model(**{**args, 'method': 'AddAttachment'}) == []
    sentinel = chat_model(**{**args, 'recipients': [('XDiary', 'ALL')]})
    assert len(sentinel) == 1 and sentinel[0]['to'] == 'ALL@XDiary'
    assert sentinel[0]['eventId'] == 'fb3b9e3f-895a-7ab0-e316-abdbe7b57338'
    frames = [sse_frame(payload, pos) for pos, payload in enumerate(modeled, 700)]
    for frame, payload in zip(frames, golden):
        identity, event_type, data = frame.splitlines()[:3]
        assert identity == 'id: ' + payload['eventId'] and event_type == 'event: ' + CHAT_TYPE
        assert json.loads(data[6:]) == payload and payload['product'] == 'Chat'
        assert 'sequence' not in payload and 'text' not in payload
    print('Chat SSE: 2 Rust golden payloads, recipient dedup, broadcast sentinel, selection and cursor separation PASS')


def check_board():
    key = 'board-test'
    old = Snapshot(7, 'a' * 40, 4, {'TEST-101': 'ToDo', 'REMOVED': 'ToDo', 'SAME': 'ToDo'})
    new = Snapshot(8, 'b' * 40, 4, {'TEST-101': 'В работе', 'NEW': 'В работе', 'SAME': 'ToDo'})
    latest = Snapshot(9, 'c' * 40, 4, {'TEST-101': 'Закрыта'})
    (event,) = board_transition(key, old, new, descendant=True)
    (next_event,) = board_transition(key, new, latest, descendant=True)
    assert event == board_transition(key, old, new, descendant=True)[0]
    assert set(event) == {'eventId', 'product', 'cardId', 'previousStatus', 'status', 'sourceGeneration', 'sourceCommit'}
    assert event['cardId'] == 'TEST-101' and event['sourceCommit'] == new.commit
    assert event['eventId'] != next_event['eventId']
    for previous, current, flags in (
        (None, new, {}), (new, new, {}), (new, old, {}), (old, new, {'rebuild': True}),
        (old, Snapshot(8, 'd' * 40, 5, new.statuses), {}), (old, new, {'descendant': False}),
        (old, Snapshot(8, new.commit, 4, old.statuses), {}),
    ):
        assert not board_transition(key, previous, current, **({'descendant': True} | flags))
    adapter = FakeAdapter()
    assert adapter.apply({**event, 'cardId': 'NO_BINDING'}) == 'unmapped'
    assert adapter.apply(next_event) == 'conflict' and adapter.writes == [] and not adapter.position
    assert adapter.apply(event, fault='before_write') == 'retry' and not adapter.position and adapter.writes == []
    assert adapter.apply(event, fault='lost_reply') == 'retry' and not adapter.position and len(adapter.writes) == 1
    assert adapter.apply(event) == 'already_desired' and len(adapter.writes) == 1
    assert adapter.apply(event) == 'duplicate'
    assert adapter.apply(next_event) == 'applied'
    assert adapter.apply({**event, 'eventId': str(uuid.uuid5(BOARD_NAMESPACE, 'stale-fixture'))}) == 'stale'
    assert adapter.writes == [(*adapter.field, STATUS_OPTIONS['В работе']),
                              (*adapter.field, STATUS_OPTIONS['Закрыта'])]
    print('Board REST: baseline/replay/rebuild/epoch/non-descendant no writes; mapping, retry, lost reply and stale PASS')


if __name__ == '__main__':
    check_chat()
    check_board()
    print('Read-only fixture: 0 network calls; 0 GitHub writes; no live Registry or SSE delivery claimed')
