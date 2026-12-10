from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class ZonesTests(ServiceCase):
    def test_source_record_saved(self):
        result = invoke('open-zone', {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        contains(self, result, {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'})

    def test_source_replay_is_idempotent(self):
        result = invoke('open-zone', {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('open-zone', {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        contains(self, result, {'revision': 1})

    def test_invalid_source_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-zone', {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 0, 'status': 'open'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_write_requires_editor(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-zone', {'record_id': 'z3-denied', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_closed_zone_withdrawn(self):
        result = invoke('set-zone-status', {'record_id': 'z1', 'expected': 1, 'status': 'closed'}, 'admin', self.database)
        contains(self, result, {'status': 'closed', 'revision': 2})
        result = invoke('active-zones', {}, 'viewer', self.database)
        contains(self, result, {'zones': [{'record_id': 'z2'}]})

    def test_duplicate_zone_name(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-zone', {'record_id': 'dup', 'name': '弧墙', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'zone_name')

    def test_history_requires_write_role(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-zones', {'record_id': 'z3'}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 403)
        self.assertEqual(rejected.exception.code, 'forbidden')

    def test_new_record_has_history(self):
        result = invoke('open-zone', {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        contains(self, result, {'record_id': 'z3', 'revision': 1})
        result = invoke('history-zones', {'record_id': 'z3'}, 'operator', self.database)
        contains(self, result, {'revision': 1, 'next_revision': None, 'history': [{'revision': 1, 'snapshot': {'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}}]})
        result = invoke('history-zones', {'record_id': 'z3', 'after_revision': 1}, 'operator', self.database)
        contains(self, result, {'history': []})

    def test_partition_filter_rejects_non_value(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-zones', {'name': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        result = invoke('list-zones', {'name': '平衡台', 'after': 'zzzz'}, 'viewer', self.database)
        contains(self, result, {'items': [], 'next': None})

    def test_query_cursor_rejects_boolean(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-zones', {'limit': True}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')
        with self.assertRaises(BusinessError) as rejected:
            invoke('list-zones', {'after': []}, 'viewer', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_read_missing_record_denied(self):
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-zones', {'record_id': 'unregistered-id'}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 404)
        self.assertEqual(rejected.exception.code, 'not_found')

    def test_history_page_boundary(self):
        result = invoke('open-zone', {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        result = invoke('history-zones', {'record_id': 'z3', 'limit': 1}, 'operator', self.database)
        contains(self, result, {'next_revision': None})
        with self.assertRaises(BusinessError) as rejected:
            invoke('history-zones', {'record_id': 'z3', 'after_revision': 2}, 'operator', self.database)
        self.assertEqual(rejected.exception.status, 400)
        self.assertEqual(rejected.exception.code, 'input')

    def test_source_id_cannot_be_reassigned(self):
        result = invoke('open-zone', {'record_id': 'z3', 'name': '平衡台', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        contains(self, result, {'revision': 1})
        with self.assertRaises(BusinessError) as rejected:
            invoke('open-zone', {'record_id': 'z3', 'name': '平衡台x', 'area': 'slab', 'capacity': 8, 'status': 'open'}, 'admin', self.database)
        self.assertEqual(rejected.exception.status, 409)
        self.assertEqual(rejected.exception.code, 'duplicate')

