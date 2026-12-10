"""练习区场次领位 tests: capacity, preference, receipts, queueing and replay."""
import threading
import time

from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


def _fixture(database, shared_preference="balance"):
    invoke('open-zone', {'record_id': 'east', 'name': '东区', 'area': 'vertical', 'capacity': 12, 'status': 'open'}, 'admin', database)
    invoke('open-zone', {'record_id': 'west', 'name': '西区', 'area': 'slab', 'capacity': 12, 'status': 'open'}, 'admin', database)
    invoke('set-route', {'record_id': 'east-line', 'zone_id': 'east', 'move': 'balance', 'grade': 2, 'color': 'green', 'status': 'ready'}, 'operator', database)
    invoke('set-route', {'record_id': 'west-line', 'zone_id': 'west', 'move': 'footwork', 'grade': 3, 'color': 'green', 'status': 'ready'}, 'operator', database)
    invoke('open-shift', {'record_id': 'shift', 'day': 20, 'zones': ['east', 'west']}, 'operator', database)
    ids = []
    for index in range(11):
        member = f'east-{index:02d}'
        ids.append(member)
        invoke('enroll', {'record_id': member, 'nickname': f'东{index:02d}', 'min_grade': 2, 'max_grade': 2, 'preferred': 'balance'}, 'operator', database)
    for index in range(11):
        member = f'west-{index:02d}'
        ids.append(member)
        invoke('enroll', {'record_id': member, 'nickname': f'西{index:02d}', 'min_grade': 3, 'max_grade': 3, 'preferred': 'footwork'}, 'operator', database)
    for member, nickname in (('aqing', '阿青'), ('ahe', '阿禾')):
        ids.append(member)
        invoke('enroll', {'record_id': member, 'nickname': nickname, 'min_grade': 2, 'max_grade': 3, 'preferred': shared_preference}, 'operator', database)
    invoke('log-practice', {'record_id': 'ahe-attempt', 'member_id': 'ahe', 'route_id': 'east-line', 'day': 19, 'outcome': 'attempted'}, 'operator', database)
    return ids


class SeatingTests(ServiceCase):
    def test_shift_opens_in_active_zones_only(self):
        invoke('open-zone', {'record_id': 'east', 'name': '东区', 'area': 'vertical', 'capacity': 12, 'status': 'open'}, 'admin', self.database)
        result = invoke('open-shift', {'record_id': 'shift', 'day': 20, 'zones': ['east']}, 'operator', self.database)
        contains(self, result, {'record_id': 'shift', 'day': 20, 'zones': ['east'], 'status': 'open', 'arranged_at': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-shift', {'record_id': 'bad', 'day': 20, 'zones': ['missing']}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)

    def test_shift_replay_is_idempotent(self):
        ids = _fixture(self.database)
        result = invoke('open-shift', {'record_id': 'shift', 'day': 20, 'zones': ['east', 'west']}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        self.assertEqual(len(ids), 24)

    def test_zone_capacity_fills_and_two_zone_members_balance(self):
        ids = _fixture(self.database)
        invoke('check-in', {'shift_id': 'shift', 'member_ids': ids}, 'operator', self.database)
        result = invoke('arrange-shift', {'record_id': 'shift'}, 'operator', self.database)
        self.assertEqual(len(result['seats']), 24)
        self.assertEqual(result['queued'], [])
        self.assertEqual({zone['zone_id']: zone['seated'] for zone in result['zones']}, {'east': 12, 'west': 12})
        placed = {seat['member_id']: seat['zone_id'] for seat in result['seats']}
        self.assertEqual(placed['ahe'], 'east')
        self.assertNotEqual(placed['aqing'], placed['ahe'])

    def test_last_east_seat_follows_recommendation(self):
        ids = _fixture(self.database)
        invoke('check-in', {'shift_id': 'shift', 'member_ids': ids}, 'operator', self.database)
        result = invoke('arrange-shift', {'record_id': 'shift'}, 'operator', self.database)
        placed = {seat['member_id']: seat for seat in result['seats']}
        self.assertEqual(placed['ahe']['zone_id'], 'east')
        self.assertEqual(placed['ahe']['route_id'], 'east-line')
        self.assertEqual(placed['aqing']['zone_id'], 'west')

    def test_full_shift_queues_next_arrival_without_displacing(self):
        ids = _fixture(self.database)
        invoke('check-in', {'shift_id': 'shift', 'member_ids': ids}, 'operator', self.database)
        first = invoke('arrange-shift', {'record_id': 'shift'}, 'operator', self.database)
        before = {seat['record_id']: (seat['zone_id'], seat['seat_no']) for seat in first['seats']}
        invoke('enroll', {'record_id': 'late', 'nickname': '迟到', 'min_grade': 2, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        late = invoke('check-in', {'shift_id': 'shift', 'member_id': 'late'}, 'operator', self.database)
        contains(self, late, {'member_id': 'late', 'status': 'queued', 'position': 1})
        result = invoke('arrange-shift', {'record_id': 'shift'}, 'operator', self.database)
        after = {seat['record_id']: (seat['zone_id'], seat['seat_no']) for seat in result['seats']}
        self.assertEqual(before, after)
        self.assertEqual([item['member_id'] for item in result['queued']], ['late'])
        self.assertEqual(result['counts'], {'seated': 24, 'queued': 1, 'checked_in': 25})

    def test_arrangement_is_stable_when_repeated(self):
        ids = _fixture(self.database)
        invoke('check-in', {'shift_id': 'shift', 'member_ids': ids}, 'operator', self.database)
        first = invoke('arrange-shift', {'record_id': 'shift'}, 'operator', self.database)
        second = invoke('arrange-shift', {'record_id': 'shift'}, 'operator', self.database)
        self.assertEqual(first, second)

    def test_seat_result_returns_first_assignment(self):
        ids = _fixture(self.database)
        invoke('check-in', {'shift_id': 'shift', 'member_ids': ids}, 'operator', self.database)
        invoke('arrange-shift', {'record_id': 'shift'}, 'operator', self.database)
        result = invoke('seat-result', {'shift_id': 'shift', 'member_id': 'ahe'}, 'viewer', self.database)
        contains(self, result, {
            'shift_id': 'shift',
            'member_id': 'ahe',
            'seat': {'zone_id': 'east', 'route_id': 'east-line', 'status': 'seated'},
            'first_assignment': {'revision': 2, 'snapshot': {'zone_id': 'east', 'status': 'seated'}},
        })
        with self.assertRaises(BusinessError) as rejected:
            invoke('seat-result', {'shift_id': 'shift', 'member_id': 'm1'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 404)

    def test_check_in_is_idempotent_per_member(self):
        _fixture(self.database)
        first = invoke('check-in', {'shift_id': 'shift', 'member_id': 'aqing'}, 'operator', self.database)
        second = invoke('check-in', {'shift_id': 'shift', 'member_id': 'aqing'}, 'operator', self.database)
        self.assertEqual(first['record_id'], second['record_id'])
        self.assertEqual(second['arrival'], first['arrival'])

    def test_retry_with_request_key_does_not_duplicate(self):
        _fixture(self.database)
        body = {'shift_id': 'shift', 'member_id': 'aqing'}
        first = invoke('check-in', body, 'operator', self.database, request_key='desk-1')
        second = invoke('check-in', body, 'operator', self.database, request_key='desk-1')
        self.assertEqual(first, second)
        result = invoke('list-seats', {'shift_id': 'shift'}, 'viewer', self.database)
        self.assertEqual(len(result['items']), 1)

    def test_concurrent_desks_do_not_double_seat(self):
        _fixture(self.database)
        body = {'shift_id': 'shift', 'member_id': 'aqing'}
        errors, outcomes = [], []

        def desk():
            try:
                outcomes.append(invoke('check-in', body, 'operator', self.database, request_key='same-desk'))
            except BusinessError as error:  # pragma: no cover - surfaced below
                errors.append(error)

        threads = [threading.Thread(target=desk) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(errors, [])
        self.assertEqual(outcomes[0], outcomes[1])
        result = invoke('list-seats', {'shift_id': 'shift'}, 'viewer', self.database)
        self.assertEqual(len(result['items']), 1)

    def test_arrangement_median_under_eighty_milliseconds(self):
        timings = []
        for index in range(5):
            database = self.database
            if index:
                database = self.database.with_name(f'case-{index}.sqlite3')
                from app import seed
                seed(database)
            ids = _fixture(database, shared_preference='balance')
            shift = 'shift' if index == 0 else 'shift'
            invoke('check-in', {'shift_id': shift, 'member_ids': ids}, 'operator', database)
            start = time.perf_counter()
            result = invoke('arrange-shift', {'record_id': shift}, 'operator', database)
            timings.append(time.perf_counter() - start)
            self.assertEqual(result['counts']['seated'], 24)
        timings.sort()
        self.assertLess(timings[len(timings) // 2], 0.080, timings)
