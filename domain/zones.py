"""练习区开放登记."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM zones WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 练习区开放登记", 404, code="not_found")
    return dict(row)


def list_records(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get('name')
    if 'name' in body:
        if type(criterion) is not str:
            raise BusinessError("name has an invalid value for its filter", 400, code="input")
        rows = conn.execute('SELECT * FROM zones WHERE "name"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM zones WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        "SELECT revision,snapshot,recorded_at FROM zones_revisions "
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
    if type(body.get('name')) is not str:
        raise BusinessError("name must be text", 400, code="input")
    name = body['name'].strip()
    if not 2 <= len(name) <= 40:
        raise BusinessError("name length outside 2–40", 400, code="input")
    area = body.get('area')
    if area not in ('slab', 'vertical', 'overhang'):
        raise BusinessError("area is outside its supported vocabulary", 400, code="input")
    capacity = body.get('capacity')
    if type(capacity) is not int or not 1 <= capacity <= 30:
        raise BusinessError("capacity must be an integer in 1–30", 400, code="input")
    status = body.get('status')
    if status not in ('open', 'closed'):
        raise BusinessError("status is outside its supported vocabulary", 400, code="input")
    values = dict(name=name, area=area, capacity=capacity, status=status)
    previous = conn.execute("SELECT * FROM zones WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO zones ("record_id", "name", "area", "capacity", "status") VALUES (?, ?, ?, ?, ?)',
        (record_id, name, area, capacity, status),
    )
    return get(conn, record_id)


def validate(conn,value):
    if value['status']!='open':
        raise BusinessError('New zone must be open',422,code='zone_state')
    if conn.execute('SELECT 1 FROM zones WHERE name=?',(value['name'],)).fetchone():
        raise BusinessError('Zone name already present',code='zone_name')

def change(conn,body,role):
    row=get(conn,body.get('record_id'))
    if row['revision']!=body.get('expected'):
        raise BusinessError('Zone changed',code='stale')
    state=body.get('status')
    if state not in ('open','closed'):
        raise BusinessError('Unknown status',400,code='input')
    if row['status']!=state:
        conn.execute('UPDATE zones SET status=?,revision=revision+1 WHERE record_id=?',(state,row['record_id']))
    return get(conn,row['record_id'])

def available(conn,body,role):
    rows=conn.execute("SELECT record_id,area,capacity,revision FROM zones WHERE status='open' ORDER BY record_id")
    return {'zones':[dict(row) for row in rows]}
