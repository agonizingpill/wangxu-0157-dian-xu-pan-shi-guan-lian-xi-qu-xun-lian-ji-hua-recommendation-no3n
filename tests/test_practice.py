from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class PracticeTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}, 'operator', self.database)
        contains(self, result, {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'})
        result = invoke('recent-completed', {'member_id': 'm1', 'day': 9}, 'viewer', self.database)
        contains(self, result, {'completed': [{'day': 9}, {'day': 8}]})

    def test_source_replay_is_idempotent(self):
        result = invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}, 'operator', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 0, 'outcome': 'completed'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('log-practice', {'record_id': 'p2-denied', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_double_count_same_day(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('log-practice', {'record_id': 'dup', 'member_id': 'm1', 'route_id': 'r1', 'day': 8, 'outcome': 'completed'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'day_duplicate')

    def test_future_practice_excluded(self):
        result = invoke('recent-completed', {'member_id': 'm1', 'day': 7}, 'viewer', self.database)
        contains(self, result, {'completed': []})

    def test_past_week_expired(self):
        result = invoke('recent-completed', {'member_id': 'm1', 'day': 16}, 'viewer', self.database)
        contains(self, result, {'completed': []})

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-practice', {'record_id': 'p2'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}, 'operator', self.database)
        contains(self, result, {'record_id': 'p2', 'revision': 1})
        result = invoke('history-practice', {'record_id': 'p2'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}}]})
        result = invoke('history-practice', {'record_id': 'p2', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-practice', {'member_id': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-practice', {'member_id': 'm1', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-practice', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-practice', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-practice', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-practice', {'record_id': 'p2', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-practice', {'record_id': 'p2', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 9, 'outcome': 'completed'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('log-practice', {'record_id': 'p2', 'member_id': 'm1', 'route_id': 'r1', 'day': 10, 'outcome': 'completed'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

