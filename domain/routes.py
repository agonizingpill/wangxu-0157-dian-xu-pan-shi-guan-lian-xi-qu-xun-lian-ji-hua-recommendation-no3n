"""动作练习路线."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM routes WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 动作练习路线", 404, code="not_found")
    return dict(row)


def list_records(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get('zone_id')
    if 'zone_id' in body:
        if type(criterion) is not str:
            raise BusinessError("zone_id has an invalid value for its filter", 400, code="input")
        rows = conn.execute('SELECT * FROM routes WHERE "zone_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM routes WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        "SELECT revision,snapshot,recorded_at FROM routes_revisions "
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
    zone_id = body.get('zone_id')
    if type(zone_id) is not str or not conn.execute(
        "SELECT 1 FROM zones WHERE record_id=?", (zone_id,),
    ).fetchone():
        raise BusinessError("Unknown zone_id", 422, code="reference")
    move = body.get('move')
    if move not in ('balance', 'reach', 'footwork', 'traverse'):
        raise BusinessError("move is outside its supported vocabulary", 400, code="input")
    grade = body.get('grade')
    if type(grade) is not int or not 1 <= grade <= 8:
        raise BusinessError("grade must be an integer in 1–8", 400, code="input")
    color = body.get('color')
    if color not in ('blue', 'green', 'orange', 'white'):
        raise BusinessError("color is outside its supported vocabulary", 400, code="input")
    status = body.get('status')
    if status not in ('ready', 'removed'):
        raise BusinessError("status is outside its supported vocabulary", 400, code="input")
    values = dict(zone_id=zone_id, move=move, grade=grade, color=color, status=status)
    previous = conn.execute("SELECT * FROM routes WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO routes ("record_id", "zone_id", "move", "grade", "color", "status") VALUES (?, ?, ?, ?, ?, ?)',
        (record_id, zone_id, move, grade, color, status),
    )
    return get(conn, record_id)


from domain import zones

def validate(conn,value):
    parent=zones.get(conn,value['zone_id'])
    if parent['status']!='open' or value['status']!='ready':
        raise BusinessError('Route requires open zone',422,code='zone_state')
    if conn.execute('SELECT 1 FROM routes WHERE zone_id=? AND color=? AND status=?',(value['zone_id'],value['color'],'ready')).fetchone():
        raise BusinessError('Color already identifies active route in zone',code='color')

def active(conn,body,role):
    rows=conn.execute("SELECT r.*,z.revision AS zone_revision,z.area FROM routes r JOIN zones z ON z.record_id=r.zone_id WHERE r.status='ready' AND z.status='open' ORDER BY r.record_id")
    return {'routes':[dict(row) for row in rows]}

def remove(conn,body,role):
    row=get(conn,body.get('record_id'))
    if row['revision']!=body.get('expected'):
        raise BusinessError('Route changed',code='stale')
    if row['status']=='ready':
        conn.execute("UPDATE routes SET status='removed',revision=revision+1 WHERE record_id=?",(row['record_id'],))
    return get(conn,row['record_id'])
