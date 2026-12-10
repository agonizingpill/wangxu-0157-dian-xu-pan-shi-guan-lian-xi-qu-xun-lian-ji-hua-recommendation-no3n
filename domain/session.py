"""练习轮换计划."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM sessions WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 练习轮换计划", 404, code="not_found")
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
        rows = conn.execute('SELECT * FROM sessions WHERE "member_id"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM sessions WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        "SELECT revision,snapshot,recorded_at FROM sessions_revisions "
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
    day = body.get('day')
    if type(day) is not int or not 1 <= day <= 40000:
        raise BusinessError("day must be an integer in 1–40000", 400, code="input")
    limit_count = body.get('limit_count')
    if type(limit_count) is not int or not 1 <= limit_count <= 8:
        raise BusinessError("limit_count must be an integer in 1–8", 400, code="input")
    rotation = body.get('rotation')
    if rotation not in ('varied', 'preferred'):
        raise BusinessError("rotation is outside its supported vocabulary", 400, code="input")
    values = dict(member_id=member_id, day=day, limit_count=limit_count, rotation=rotation)
    previous = conn.execute("SELECT * FROM sessions WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO sessions ("record_id", "member_id", "day", "limit_count", "rotation") VALUES (?, ?, ?, ?, ?)',
        (record_id, member_id, day, limit_count, rotation),
    )
    return get(conn, record_id)


from collections import Counter
from domain import members,routes,practice

def validate(conn,value):
    members.get(conn,value['member_id'])
    if conn.execute('SELECT 1 FROM sessions WHERE member_id=? AND day=?',(value['member_id'],value['day'])).fetchone():
        raise BusinessError('A plan already exists for this day',code='day_plan')

def recommend(conn,body,role):
    plan=get(conn,body.get('record_id'))
    member=members.get(conn,plan['member_id'])
    history=practice.recent(conn,{'member_id':member['record_id'],'day':plan['day']},role)['completed']
    previous={row['route_id'] for row in history}
    repetition=Counter(row['move'] for row in history)
    remaining=[row for row in routes.active(conn,{},role)['routes'] if member['min_grade']<=row['grade']<=member['max_grade']]
    selected=[]
    while remaining and len(selected)<plan['limit_count']:
        def priority(row):
            preferred=int(row['move']!=member['preferred'])
            variety=repetition[row['move']]
            return ((variety,preferred) if plan['rotation']=='varied' else (preferred,variety),row['record_id'] in previous,row['grade'],row['record_id'])
        best=min(remaining,key=priority)
        remaining.remove(best); repetition[best['move']]+=1
        selected.append({'route':best['record_id'],'move':best['move'],'grade':best['grade'],'zone_revision':best['zone_revision']})
    return {'member_revision':member['revision'],'candidates':selected,'unfilled':plan['limit_count']-len(selected)}
