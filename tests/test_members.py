from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class MembersTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('enroll', {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        contains(self, result, {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'})
        result = invoke('matches-goals', {'record_id': 'm2', 'grade': 2}, 'viewer', self.database)
        contains(self, result, {'matches': True})

    def test_source_replay_is_idempotent(self):
        result = invoke('enroll', {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('enroll', {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('enroll', {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 4, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 422)
        self.assertEqual(rejected.exception.code, 'grade_window')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('enroll', {'record_id': 'm2-denied', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_goals_revised(self):
        result = invoke('revise-goals', {'record_id': 'm1', 'expected': 1, 'min_grade': 3, 'max_grade': 4}, 'operator', self.database)
        contains(self, result, {'revision': 2})
        result = invoke('matches-goals', {'record_id': 'm1', 'grade': 2}, 'viewer', self.database)
        contains(self, result, {'matches': False})

    def test_wide_window_rejected(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('revise-goals', {'record_id': 'm1', 'expected': 1, 'min_grade': 1, 'max_grade': 7}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 422)
        self.assertEqual(rejected.exception.code, 'grade_window')

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-members', {'record_id': 'm2'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('enroll', {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        contains(self, result, {'record_id': 'm2', 'revision': 1})
        result = invoke('history-members', {'record_id': 'm2'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}}]})
        result = invoke('history-members', {'record_id': 'm2', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-members', {'nickname': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-members', {'nickname': '南芒', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-members', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-members', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-members', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('enroll', {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-members', {'record_id': 'm2', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-members', {'record_id': 'm2', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('enroll', {'record_id': 'm2', 'nickname': '南芒', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('enroll', {'record_id': 'm2', 'nickname': '南芒x', 'min_grade': 1, 'max_grade': 3, 'preferred': 'balance'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

