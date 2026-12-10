from runtime.dispatch import invoke
from runtime.errors import BusinessError
from tests.support import ServiceCase, contains


class WorkflowTests(ServiceCase):
    def test_revised_goal_filters_remaining_open_route(self):
        result = invoke('revise-goals', {'record_id': 'm1', 'expected': 1, 'min_grade': 2, 'max_grade': 2}, 'operator', self.database)
        contains(self, result, {'revision': 2})
        result = invoke('recommend-practice', {'record_id': 's1'}, 'viewer', self.database)
        contains(self, result, {'member_revision': 2, 'candidates': [{'route': 'r1'}], 'unfilled': 2})

