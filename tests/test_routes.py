from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class RoutesTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        contains(self, result, {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'})

    def test_source_replay_is_idempotent(self):
        result = invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 9, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('set-route', {'record_id': 'r4-denied', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_closed_zone_hides_route(self):
        result = invoke('set-zone-status', {'record_id': 'z1', 'expected': 1, 'status': 'closed'}, 'admin', self.database)
        contains(self, result, {'status': 'closed'})
        result = invoke('current-routes', {}, 'viewer', self.database)
        contains(self, result, {'routes': [{'record_id': 'r3'}]})

    def test_duplicate_color_rejected(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('set-route', {'record_id': 'dup', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'blue', 'status': 'ready'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'color')

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-routes', {'record_id': 'r4'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        contains(self, result, {'record_id': 'r4', 'revision': 1})
        result = invoke('history-routes', {'record_id': 'r4'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}}]})
        result = invoke('history-routes', {'record_id': 'r4', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-routes', {'zone_id': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-routes', {'zone_id': 'z1', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-routes', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-routes', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-routes', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-routes', {'record_id': 'r4', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-routes', {'record_id': 'r4', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'balance', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('set-route', {'record_id': 'r4', 'zone_id': 'z1', 'move': 'reach', 'grade': 2, 'color': 'white', 'status': 'ready'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

