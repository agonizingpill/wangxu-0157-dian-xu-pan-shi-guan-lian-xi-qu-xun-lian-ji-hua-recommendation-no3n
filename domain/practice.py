"""练习完成回执."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM practice WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 练习完成回执", 404, code="not_found")
    return dict(row)


def list_records(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get('member_id')
    if 'member_id' in body:
        if type(criterion) is not str:
            raise BusinessError("member_id has an invalid value for its filter", 400, code="input")
        rows = conn.execute('SELECT * FROM practice WHERE "member_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM practice WHERE record_id>? ORDER BY record_id LIMIT ?",
            (after, limit + 1),
        ).fetchall()
    return {"items": [dict(row) for row in rows[:limit]],
            "next": rows[limit - 1]["record_id"] if len(rows) > limit else None}


def history(conn, body, role):
    current = get(conn, body.get("record_id"))
    since, limit = body.get("after_revision", 0), body.get("limit", 25)
    if type(since) is not int or not 0 <= since <= current["revision"]:
        raise BusinessError("Revision cursor is out of range", 400, code="input")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("History limit must be in 1–100", 400, code="input")
    rows = conn.execute(
        "SELECT revision,snapshot,recorded_at FROM practice_revisions "
        "WHERE record_id=? AND revision>? ORDER BY revision LIMIT ?",
        (current["record_id"], since, limit + 1),
    ).fetchall()
    return {
        "record_id": current["record_id"], "revision": current["revision"],
        "history": [{"revision": row["revision"], "recorded_at": row["recorded_at"],
                      "snapshot": json.loads(row["snapshot"])} for row in rows[:limit]],
        "next_revision": rows[limit - 1]["revision"] if len(rows) > limit else None,
    }


def create(conn, body, role):
    record_id = body.get("record_id")
    if type(record_id) is not str or not 1 <= len(record_id.strip()) <= 64:
        raise BusinessError("record_id must identify the source record", 400, code="input")
    record_id = record_id.strip()
    member_id = body.get('member_id')
    if type(member_id) is not str or not conn.execute(
        "SELECT 1 FROM members WHERE record_id=?", (member_id,),
    ).fetchone():
        raise BusinessError("Unknown member_id", 422, code="reference")
    route_id = body.get('route_id')
    if type(route_id) is not str or not conn.execute(
        "SELECT 1 FROM routes WHERE record_id=?", (route_id,),
    ).fetchone():
        raise BusinessError("Unknown route_id", 422, code="reference")
    day = body.get('day')
    if type(day) is not int or not 1 <= day <= 40000:
        raise BusinessError("day must be an integer in 1–40000", 400, code="input")
    outcome = body.get('outcome')
    if outcome not in ('attempted', 'completed'):
        raise BusinessError("outcome is outside its supported vocabulary", 400, code="input")
    values = dict(member_id=member_id, route_id=route_id, day=day, outcome=outcome)
    previous = conn.execute("SELECT * FROM practice WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO practice ("record_id", "member_id", "route_id", "day", "outcome") VALUES (?, ?, ?, ?, ?)',
        (record_id, member_id, route_id, day, outcome),
    )
    return get(conn, record_id)


from domain import members,routes,zones

def validate(conn,value):
    member=members.get(conn,value['member_id']); route=routes.get(conn,value['route_id'])
    if route['status']!='ready' or zones.get(conn,route['zone_id'])['status']!='open':
        raise BusinessError('Inactive route cannot log a current session',422,code='inactive')
    if not member['min_grade']<=route['grade']<=member['max_grade']:
        raise BusinessError('Practice outside enrolled goal window',422,code='grade')
    if conn.execute('SELECT 1 FROM practice WHERE member_id=? AND route_id=? AND day=?',(value['member_id'],value['route_id'],value['day'])).fetchone():
        raise BusinessError('One result per route and member per day',code='day_duplicate')

def recent(conn,body,role):
    member=members.get(conn,body.get('member_id'))
    day=body.get('day')
    if type(day) is not int or day<1:
        raise BusinessError('Invalid day',400,code='input')
    rows=conn.execute("SELECT p.route_id,r.move,p.day FROM practice p JOIN routes r ON r.record_id=p.route_id WHERE p.member_id=? AND p.outcome='completed' AND p.day BETWEEN ? AND ? ORDER BY p.day DESC,p.route_id",(member['record_id'],max(1,day-7),day))
    return {'completed':[dict(row) for row in rows]}
