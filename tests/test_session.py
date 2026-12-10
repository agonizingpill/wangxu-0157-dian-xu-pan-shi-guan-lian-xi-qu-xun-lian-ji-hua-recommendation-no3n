from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class SessionTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        contains(self, result, {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'})
        result = invoke('recommend-practice', {'record_id': 's2'}, 'viewer', self.database)
        contains(self, result, {'candidates': [{'route': 'r2'}, {'route': 'r3'}, {'route': 'r1'}]})

    def test_source_replay_is_idempotent(self):
        result = invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 0, 'rotation': 'varied'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('request-plan', {'record_id': 's2-denied', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_same_day_plan_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('request-plan', {'record_id': 'dup', 'member_id': 'm1', 'day': 9, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'day_plan')

    def test_zone_closure_changes_plan(self):
        result = invoke('set-zone-status', {'record_id': 'z1', 'expected': 1, 'status': 'closed'}, 'admin', self.database)
        contains(self, result, {'status': 'closed'})
        result = invoke('recommend-practice', {'record_id': 's1'}, 'viewer', self.database)
        contains(self, result, {'candidates': [{'route': 'r3'}], 'unfilled': 2})

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-session', {'record_id': 's2'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        contains(self, result, {'record_id': 's2', 'revision': 1})
        result = invoke('history-session', {'record_id': 's2'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}}]})
        result = invoke('history-session', {'record_id': 's2', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-session', {'member_id': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-session', {'member_id': 'm1', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-session', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-session', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-session', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-session', {'record_id': 's2', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-session', {'record_id': 's2', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 10, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('request-plan', {'record_id': 's2', 'member_id': 'm1', 'day': 11, 'limit_count': 3, 'rotation': 'varied'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

