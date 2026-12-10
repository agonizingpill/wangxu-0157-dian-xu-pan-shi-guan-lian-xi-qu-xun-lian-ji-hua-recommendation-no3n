"""训练者难度目标."""
import json

from runtime.errors import BusinessError


def get(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing record ID", 400, code="input")
    row = conn.execute(
        "SELECT * FROM members WHERE record_id=?",
        (record_id,),
    ).fetchone()
    if row is None:
        raise BusinessError("Unknown 训练者难度目标", 404, code="not_found")
    return dict(row)


def list_records(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get('nickname')
    if 'nickname' in body:
        if type(criterion) is not str:
            raise BusinessError("nickname has an invalid value for its filter", 400, code="input")
        rows = conn.execute('SELECT * FROM members WHERE "nickname"=? AND record_id>? ORDER BY record_id LIMIT ?', (criterion, after, limit + 1)).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM members WHERE record_id>? ORDER BY record_id LIMIT ?",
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
        "SELECT revision,snapshot,recorded_at FROM members_revisions "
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
    if type(body.get('nickname')) is not str:
        raise BusinessError("nickname must be text", 400, code="input")
    nickname = body['nickname'].strip()
    if not 2 <= len(nickname) <= 40:
        raise BusinessError("nickname length outside 2–40", 400, code="input")
    min_grade = body.get('min_grade')
    if type(min_grade) is not int or not 1 <= min_grade <= 8:
        raise BusinessError("min_grade must be an integer in 1–8", 400, code="input")
    max_grade = body.get('max_grade')
    if type(max_grade) is not int or not 1 <= max_grade <= 8:
        raise BusinessError("max_grade must be an integer in 1–8", 400, code="input")
    preferred = body.get('preferred')
    if preferred not in ('balance', 'reach', 'footwork', 'traverse'):
        raise BusinessError("preferred is outside its supported vocabulary", 400, code="input")
    values = dict(nickname=nickname, min_grade=min_grade, max_grade=max_grade, preferred=preferred)
    previous = conn.execute("SELECT * FROM members WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if any(previous[key] != value for key, value in values.items()):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return dict(previous)
    validate(conn, values)
    conn.execute(
        'INSERT INTO members ("record_id", "nickname", "min_grade", "max_grade", "preferred") VALUES (?, ?, ?, ?, ?)',
        (record_id, nickname, min_grade, max_grade, preferred),
    )
    return get(conn, record_id)


def validate(conn,value):
    if value['min_grade']>value['max_grade'] or value['max_grade']-value['min_grade']>3:
        raise BusinessError('Use a grade interval of up to four grades',422,code='grade_window')

def revise(conn,body,role):
    row=get(conn,body.get('record_id'))
    if row['revision']!=body.get('expected'):
        raise BusinessError('Training goals changed',code='stale')
    low,high=body.get('min_grade'),body.get('max_grade')
    if type(low) is not int or type(high) is not int or not 1<=low<=high<=8:
        raise BusinessError('Grades must be ascending integers',400,code='input')
    validate(conn,{**row,'min_grade':low,'max_grade':high})
    conn.execute('UPDATE members SET min_grade=?,max_grade=?,revision=revision+1 WHERE record_id=?',(low,high,row['record_id']))
    return get(conn,row['record_id'])

def check(conn,body,role):
    row=get(conn,body.get('record_id'))
    grade=body.get('grade')
    if type(grade) is not int:
        raise BusinessError('Grade must be integer',400,code='input')
    return {'matches':row['min_grade']<=grade<=row['max_grade'],'revision':row['revision']}
