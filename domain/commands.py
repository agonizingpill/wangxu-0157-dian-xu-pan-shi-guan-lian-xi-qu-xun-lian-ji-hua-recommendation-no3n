"""Operations exposed to the HTTP and local CLI dispatchers."""
from domain import zones, routes, members, practice, session, seating

OPERATIONS = {
    'active-zones': (zones.available, ("admin", "operator", "viewer")),
    'arrange-shift': (seating.arrange, ("admin", "operator")),
    'check-in': (seating.check_in, ("admin", "operator")),
    'current-routes': (routes.active, ("admin", "operator", "viewer")),
    'enroll': (members.create, ("admin", "operator")),
    'history-members': (members.history, ("admin", "operator")),
    'history-practice': (practice.history, ("admin", "operator")),
    'history-routes': (routes.history, ("admin", "operator")),
    'history-seats': (seating.history, ("admin", "operator")),
    'history-session': (session.history, ("admin", "operator")),
    'history-zones': (zones.history, ("admin", "operator")),
    'list-members': (members.list_records, ("admin", "operator", "viewer")),
    'list-practice': (practice.list_records, ("admin", "operator", "viewer")),
    'list-routes': (routes.list_records, ("admin", "operator", "viewer")),
    'list-seats': (seating.list_seats, ("admin", "operator", "viewer")),
    'list-session': (session.list_records, ("admin", "operator", "viewer")),
    'list-shifts': (seating.list_shifts, ("admin", "operator", "viewer")),
    'list-zones': (zones.list_records, ("admin", "operator", "viewer")),
    'log-practice': (practice.create, ("admin", "operator")),
    'matches-goals': (members.check, ("admin", "operator", "viewer")),
    'open-shift': (seating.open_shift, ("admin", "operator")),
    'open-zone': (zones.create, ("admin",)),
    'recent-completed': (practice.recent, ("admin", "operator", "viewer")),
    'recommend-practice': (session.recommend, ("admin", "operator", "viewer")),
    'remove-route': (routes.remove, ("admin", "operator")),
    'request-plan': (session.create, ("admin", "operator")),
    'revise-goals': (members.revise, ("admin", "operator")),
    'seat-result': (seating.seat_result, ("admin", "operator", "viewer")),
    'set-route': (routes.create, ("admin", "operator")),
    'set-shift-status': (seating.change_shift, ("admin", "operator")),
    'set-zone-status': (zones.change, ("admin",)),
}

NO_REPLAY = ('active-zones', 'current-routes', 'history-members', 'history-practice', 'history-routes', 'history-session', 'history-zones', 'list-members', 'list-practice', 'list-routes', 'list-seats', 'list-session', 'list-shifts', 'list-zones', 'matches-goals', 'recent-completed', 'recommend-practice', 'seat-result')
