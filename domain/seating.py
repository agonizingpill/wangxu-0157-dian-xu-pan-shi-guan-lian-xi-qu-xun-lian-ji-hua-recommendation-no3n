"""练习区场次领位.

前台在练习区开放登记里选定场次，用这场报到会员的训练目标、练习回执和馆里
当天开放的路线安排去向。同一场次只领取一次；满场后的报到进入排队，不挤掉
已领位的人。
"""
import json
from collections import Counter
from hashlib import sha256

from runtime.errors import BusinessError
from domain import members, practice, routes, zones


def _shift(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing shift ID", 400, code="input")
    row = conn.execute("SELECT * FROM shifts WHERE record_id=?", (record_id,)).fetchone()
    if row is None:
        raise BusinessError("Unknown 练习区场次", 404, code="not_found")
    return dict(row)


def _seat(conn, record_id):
    if type(record_id) is not str or not record_id:
        raise BusinessError("Missing seat ID", 400, code="input")
    row = conn.execute("SELECT * FROM seats WHERE record_id=?", (record_id,)).fetchone()
    if row is None:
        raise BusinessError("Unknown 领位记录", 404, code="not_found")
    return dict(row)


def _stable_seat_id(shift_id, member_id):
    return "seat-" + sha256(f"{shift_id}\n{member_id}".encode()).hexdigest()[:32]


def _shift_zones(conn, shift_id):
    return [row["zone_id"] for row in conn.execute(
        "SELECT zone_id FROM shift_zones WHERE shift_id=? ORDER BY position", (shift_id,),
    )]


def _shift_view(conn, row):
    row = dict(row)
    row["zones"] = _shift_zones(conn, row["record_id"])
    return row


def get(conn, record_id):
    return _shift_view(conn, _shift(conn, record_id))


def list_shifts(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    criterion = body.get("day")
    if "day" in body:
        if type(criterion) is not int:
            raise BusinessError("day has an invalid value for its filter", 400, code="input")
        rows = conn.execute(
            "SELECT * FROM shifts WHERE day=? AND record_id>? ORDER BY record_id LIMIT ?",
            (criterion, after, limit + 1),
        ).fetchall()
    else:
        rows = conn.execute(
            "SELECT * FROM shifts WHERE record_id>? ORDER BY record_id LIMIT ?",
            (after, limit + 1),
        ).fetchall()
    return {"items": [_shift_view(conn, row) for row in rows[:limit]],
            "next": rows[limit - 1]["record_id"] if len(rows) > limit else None}


def _same_shift(conn, row, day, rotation, status, zone_ids):
    return (row["day"] == day and row["rotation"] == rotation
            and row["status"] == status and _shift_zones(conn, row["record_id"]) == zone_ids)


def open_shift(conn, body, role):
    record_id = body.get("record_id")
    if type(record_id) is not str or not 1 <= len(record_id.strip()) <= 64:
        raise BusinessError("record_id must identify the source record", 400, code="input")
    record_id = record_id.strip()
    day = body.get("day")
    if type(day) is not int or not 1 <= day <= 40000:
        raise BusinessError("day must be an integer in 1–40000", 400, code="input")
    rotation = body.get("rotation", "varied")
    if rotation not in ("varied", "preferred"):
        raise BusinessError("rotation is outside its supported vocabulary", 400, code="input")
    status = body.get("status", "open")
    if status not in ("open", "closed"):
        raise BusinessError("status is outside its supported vocabulary", 400, code="input")
    zone_ids = body.get("zones")
    if not isinstance(zone_ids, list) or not zone_ids or len(zone_ids) > 8:
        raise BusinessError("zones must list the practice zones in order", 400, code="input")
    if any(type(item) is not str for item in zone_ids) or len(set(zone_ids)) != len(zone_ids):
        raise BusinessError("zones must be distinct zone IDs", 400, code="input")
    for zone_id in zone_ids:
        if zones.get(conn, zone_id)["status"] != "open":
            raise BusinessError("A shift may only include active zones", 422, code="zone_state")
    previous = conn.execute("SELECT * FROM shifts WHERE record_id=?", (record_id,)).fetchone()
    if previous:
        if not _same_shift(conn, dict(previous), day, rotation, status, zone_ids):
            raise BusinessError("Record ID already identifies different data", code="duplicate")
        return get(conn, record_id)
    conn.execute(
        "INSERT INTO shifts(record_id, day, rotation, status) VALUES(?,?,?,?)",
        (record_id, day, rotation, status),
    )
    for position, zone_id in enumerate(zone_ids, 1):
        conn.execute(
            "INSERT INTO shift_zones(shift_id, zone_id, position) VALUES(?,?,?)",
            (record_id, zone_id, position),
        )
    return get(conn, record_id)


def change_shift(conn, body, role):
    row = _shift(conn, body.get("record_id"))
    if row["revision"] != body.get("expected"):
        raise BusinessError("Shift changed", code="stale")
    state = body.get("status")
    if state not in ("open", "closed"):
        raise BusinessError("Unknown status", 400, code="input")
    if row["status"] != state:
        conn.execute(
            "UPDATE shifts SET status=?, revision=revision+1 WHERE record_id=?",
            (state, row["record_id"]),
        )
    return get(conn, row["record_id"])


def _receipts(conn, member_id, day):
    rows = conn.execute(
        "SELECT p.route_id, r.move, p.outcome FROM practice p "
        "JOIN routes r ON r.record_id=p.route_id "
        "WHERE p.member_id=? AND p.day BETWEEN ? AND ?",
        (member_id, max(1, day - 7), day),
    ).fetchall()
    completed = [dict(row) for row in rows if row["outcome"] == "completed"]
    attempted = {row["route_id"] for row in rows if row["outcome"] == "attempted"}
    return completed, attempted


def _last_receipt(conn, member_id, day):
    row = conn.execute(
        "SELECT COALESCE(MAX(day), 0) FROM practice WHERE member_id=? AND day<=?",
        (member_id, day),
    ).fetchone()
    return row[0]


def _priority(route, member, rotation, repetition, completed, attempted):
    """Rank a route for one member.

    Same preference/variety rotation as 推荐 practice plans, with the practice
    receipts applied first: a route the member recently tried but did not top is
    continued before anything else, and a route completed in the past seven days
    gives way to a fresh line.
    """
    continue_line = int(route["record_id"] not in attempted)
    preferred = int(route["move"] != member["preferred"])
    variety = repetition[route["move"]]
    head = (variety, preferred) if rotation == "varied" else (preferred, variety)
    return (continue_line, head, route["record_id"] in completed, route["grade"], route["record_id"])


def _active_routes(conn, shift_id):
    rows = conn.execute(
        "SELECT r.record_id, r.zone_id, r.move, r.grade, z.capacity, sz.position AS zone_position "
        "FROM routes r JOIN zones z ON z.record_id=r.zone_id "
        "JOIN shift_zones sz ON sz.zone_id=z.record_id "
        "WHERE sz.shift_id=? AND z.status='open' AND r.status='ready' "
        "ORDER BY sz.position, r.record_id",
        (shift_id,),
    ).fetchall()
    return [dict(row) for row in rows]


def _options(conn, shift, member, route_rows):
    completed, attempted = _receipts(conn, member["record_id"], shift["day"])
    completed_ids = {row["route_id"] for row in completed}
    repetition = Counter(row["move"] for row in completed)
    zones_best = {}
    for route in route_rows:
        if not member["min_grade"] <= route["grade"] <= member["max_grade"]:
            continue
        priority = _priority(route, member, shift["rotation"], repetition, completed_ids, attempted)
        current = zones_best.get(route["zone_id"])
        if current is None or (priority, route["zone_position"]) < (current[0], current[1]["zone_position"]):
            zones_best[route["zone_id"]] = (priority, route)
    ranked = sorted(zones_best.values(), key=lambda item: (item[0], item[1]["zone_position"]))
    return [(priority, route) for priority, route in ranked]


def _capacity(conn, shift_id):
    return {
        row["record_id"]: row["capacity"] for row in conn.execute(
            "SELECT z.record_id, z.capacity FROM zones z "
            "JOIN shift_zones sz ON sz.zone_id=z.record_id WHERE sz.shift_id=?",
            (shift_id,),
        )
    }


def _used(conn, shift_id):
    return Counter(row["zone_id"] for row in conn.execute(
        "SELECT zone_id FROM seats WHERE shift_id=? AND status='seated'", (shift_id,),
    ))


def _free_seat(conn, shift_id, zone_id, capacity):
    taken = {
        row["seat_no"] for row in conn.execute(
            "SELECT seat_no FROM seats WHERE shift_id=? AND zone_id=? AND status='seated'",
            (shift_id, zone_id),
        )
    }
    for number in range(1, capacity + 1):
        if number not in taken:
            return number
    raise BusinessError("Practice zone is full", code="zone_full")


def _max_assignment(conn, shift_id):
    """Seat as many checked-in members as possible without displacing an earlier arrival.

    Each member ranks the zones they can climb. Seats per zone are the zone
    capacity. Members are taken most-constrained first (fewest eligible zones),
    then by recent practice receipt, then by arrival; the two shared members can
    take their second choice so the single-zone members still get a place.
    """
    shift = _shift(conn, shift_id)
    waiting = [dict(row) for row in conn.execute(
        "SELECT * FROM seats WHERE shift_id=? AND status='waiting' ORDER BY arrival",
        (shift_id,),
    )]
    if not waiting:
        return
    route_rows = _active_routes(conn, shift_id)
    capacity = _capacity(conn, shift_id)
    used = _used(conn, shift_id)
    limit = {zone_id: capacity[zone_id] - used[zone_id] for zone_id in capacity}
    options = {}
    for seat in waiting:
        member = members.get(conn, seat["member_id"])
        options[seat["member_id"]] = _options(conn, shift, member, route_rows)
    order = sorted(
        waiting,
        key=lambda seat: (
            len(options[seat["member_id"]]),
            -_last_receipt(conn, seat["member_id"], shift["day"]),
            seat["arrival"],
        ),
    )
    assigned = {}
    for seat in order:
        member_id = seat["member_id"]
        for _, route in options[member_id]:
            if limit[route["zone_id"]] > 0:
                limit[route["zone_id"]] -= 1
                assigned[member_id] = route["zone_id"]
                break
    # Repair: a member left without a zone may still be placed by moving someone
    # who has an equivalent alternative, preserving every seated member.
    def reroute(member_id, visited):
        for _, route in options[member_id]:
            zone_id = route["zone_id"]
            if zone_id in visited:
                continue
            visited.add(zone_id)
            if limit[zone_id] > 0:
                limit[zone_id] -= 1
                assigned[member_id] = zone_id
                return True
            for other, occupied in list(assigned.items()):
                if occupied == zone_id and reroute(other, visited):
                    assigned[member_id] = zone_id
                    return True
        return False

    for seat in order:
        member_id = seat["member_id"]
        if member_id not in assigned:
            reroute(member_id, set())
    for seat in waiting:
        member_id = seat["member_id"]
        zone_id = assigned.get(member_id)
        if zone_id is None:
            continue
        route = next(route for _, route in options[member_id] if route["zone_id"] == zone_id)
        seat_no = _free_seat(conn, shift_id, zone_id, capacity[zone_id])
        conn.execute(
            "UPDATE seats SET zone_id=?, route_id=?, seat_no=?, status='seated', revision=revision+1 "
            "WHERE record_id=?",
            (zone_id, route["record_id"], seat_no, seat["record_id"]),
        )
    queued = sorted(
        (seat for seat in waiting if seat["member_id"] not in assigned),
        key=lambda seat: seat["arrival"],
    )
    for position, seat in enumerate(queued, 1):
        conn.execute(
            "UPDATE seats SET status='queued', position=?, revision=revision+1 WHERE record_id=?",
            (position, seat["record_id"]),
        )


def arrange(conn, body, role):
    shift = _shift(conn, body.get("record_id"))
    if shift["status"] != "open":
        raise BusinessError("Shift is closed to arrangement", 422, code="shift_state")
    if shift["arranged_at"] is None:
        _max_assignment(conn, shift["record_id"])
        conn.execute(
            "UPDATE shifts SET arranged_at=datetime('now'), revision=revision+1 WHERE record_id=?",
            (shift["record_id"],),
        )
        shift = _shift(conn, shift["record_id"])
    return _result(conn, shift)


def _result(conn, shift):
    rows = [dict(row) for row in conn.execute(
        "SELECT * FROM seats WHERE shift_id=? ORDER BY arrival", (shift["record_id"],),
    )]
    zone_ids = _shift_zones(conn, shift["record_id"])
    positions = {zone_id: index for index, zone_id in enumerate(zone_ids, 1)}
    capacity = _capacity(conn, shift["record_id"])
    seated = [row for row in rows if row["status"] == "seated"]
    seated.sort(key=lambda row: (positions.get(row["zone_id"], 99), row["seat_no"]))
    queued = sorted((row for row in rows if row["status"] == "queued"), key=lambda row: row["position"])
    counts = Counter(row["zone_id"] for row in seated)
    return {
        "shift_id": shift["record_id"],
        "revision": shift["revision"],
        "day": shift["day"],
        "rotation": shift["rotation"],
        "arranged_at": shift["arranged_at"],
        "zones": [
            {"zone_id": zone_id, "capacity": capacity[zone_id],
             "seated": counts[zone_id], "free": capacity[zone_id] - counts[zone_id]}
            for zone_id in zone_ids
        ],
        "seats": [
            {"record_id": row["record_id"], "revision": row["revision"],
             "member_id": row["member_id"], "zone_id": row["zone_id"],
             "route_id": row["route_id"], "seat_no": row["seat_no"],
             "status": row["status"], "arrival": row["arrival"]}
            for row in seated
        ],
        "queued": [
            {"record_id": row["record_id"], "revision": row["revision"],
             "member_id": row["member_id"], "position": row["position"],
             "status": row["status"], "arrival": row["arrival"]}
            for row in queued
        ],
        "counts": {"seated": len(seated), "queued": len(queued), "checked_in": len(rows)},
    }


def _next_arrival(conn, shift_id):
    return conn.execute(
        "SELECT COALESCE(MAX(arrival), 0) + 1 FROM seats WHERE shift_id=?", (shift_id,),
    ).fetchone()[0]


def _register(conn, shift, member, arrival, record_id):
    conn.execute(
        "INSERT INTO seats(record_id, shift_id, member_id, status, arrival) VALUES(?,?,?,'waiting',?)",
        (record_id or _stable_seat_id(shift["record_id"], member["record_id"]),
         shift["record_id"], member["record_id"], arrival),
    )
    return record_id or _stable_seat_id(shift["record_id"], member["record_id"])


def _place_late(conn, shift, member, seat_id):
    route_rows = _active_routes(conn, shift["record_id"])
    options = _options(conn, shift, member, route_rows)
    capacity = _capacity(conn, shift["record_id"])
    free = {zone_id: capacity[zone_id] - used for zone_id, used in _used(conn, shift["record_id"]).items()}
    for _, route in options:
        if free.get(route["zone_id"], 0) > 0:
            seat_no = _free_seat(conn, shift["record_id"], route["zone_id"], capacity[route["zone_id"]])
            conn.execute(
                "UPDATE seats SET zone_id=?, route_id=?, seat_no=?, status='seated', revision=revision+1 "
                "WHERE record_id=?",
                (route["zone_id"], route["record_id"], seat_no, seat_id),
            )
            return
    position = conn.execute(
        "SELECT COALESCE(MAX(position), 0) + 1 FROM seats WHERE shift_id=? AND status='queued'",
        (shift["record_id"],),
    ).fetchone()[0]
    conn.execute(
        "UPDATE seats SET status='queued', position=?, revision=revision+1 WHERE record_id=?",
        (position, seat_id),
    )


def check_in(conn, body, role):
    shift = _shift(conn, body.get("shift_id"))
    if shift["status"] != "open":
        raise BusinessError("Shift is closed to check-in", 422, code="shift_state")
    single = body.get("member_id")
    group = body.get("member_ids")
    if single is None and group is None:
        raise BusinessError("member_id or member_ids is required", 400, code="input")
    if single is not None and group is not None:
        raise BusinessError("Check in one member or a list, not both", 400, code="input")
    record_id = body.get("record_id")
    if record_id is not None and (type(record_id) is not str or not 1 <= len(record_id.strip()) <= 64):
        raise BusinessError("record_id must identify the source record", 400, code="input")
    arrival = body.get("arrival")
    if arrival is not None and (type(arrival) is not int or arrival < 1):
        raise BusinessError("arrival must be a positive integer", 400, code="input")
    if group is not None:
        if type(group) is not list or not group or len(group) > 100 or record_id is not None:
            raise BusinessError("member_ids must list 1–100 members", 400, code="input")
        if any(type(item) is not str for item in group):
            raise BusinessError("member_ids must be member IDs", 400, code="input")
        if len(set(group)) != len(group):
            raise BusinessError("member_ids must be distinct", 400, code="input")
        results, cursor = [], arrival
        for member_id in group:
            cursor = cursor if cursor is not None else _next_arrival(conn, shift["record_id"])
            seat = _check_one(conn, shift, member_id, cursor, None)
            results.append(seat)
            cursor = cursor + 1 if arrival is not None else None
        return {"shift_id": shift["record_id"], "checked_in": len(results), "seats": results}
    return _check_one(conn, shift, single, arrival, record_id)


def _check_one(conn, shift, member_id, arrival, record_id):
    member = members.get(conn, member_id)
    existing = conn.execute(
        "SELECT * FROM seats WHERE shift_id=? AND member_id=?",
        (shift["record_id"], member["record_id"]),
    ).fetchone()
    if existing:
        return dict(existing)
    if record_id is not None:
        if conn.execute("SELECT 1 FROM seats WHERE record_id=?", (record_id,)).fetchone():
            raise BusinessError("Record ID already identifies different data", code="duplicate")
    if arrival is None:
        arrival = _next_arrival(conn, shift["record_id"])
    elif conn.execute(
        "SELECT 1 FROM seats WHERE shift_id=? AND arrival=?",
        (shift["record_id"], arrival),
    ).fetchone():
        raise BusinessError("Arrival already recorded for this shift", code="arrival")
    seat_id = _register(conn, shift, member, arrival, record_id)
    if shift["arranged_at"] is not None:
        _place_late(conn, shift, member, seat_id)
    return _seat(conn, seat_id)


def list_seats(conn, body, role):
    limit = body.get("limit", 25)
    after = body.get("after", "")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("limit must be an integer between 1 and 100", 400, code="input")
    if type(after) is not str or len(after) > 64:
        raise BusinessError("after must be a record ID", 400, code="input")
    clauses, values = ["record_id>?"], [after]
    for name in ("shift_id", "member_id"):
        if name in body:
            if type(body[name]) is not str:
                raise BusinessError(f"{name} has an invalid value for its filter", 400, code="input")
            clauses.append(f'"{name}"=?')
            values.append(body[name])
    rows = conn.execute(
        f"SELECT * FROM seats WHERE {' AND '.join(clauses)} ORDER BY record_id LIMIT ?",
        (*values, limit + 1),
    ).fetchall()
    return {"items": [dict(row) for row in rows[:limit]],
            "next": rows[limit - 1]["record_id"] if len(rows) > limit else None}


def history(conn, body, role):
    current = _seat(conn, body.get("record_id"))
    since, limit = body.get("after_revision", 0), body.get("limit", 25)
    if type(since) is not int or not 0 <= since <= current["revision"]:
        raise BusinessError("Revision cursor is out of range", 400, code="input")
    if type(limit) is not int or not 1 <= limit <= 100:
        raise BusinessError("History limit must be in 1–100", 400, code="input")
    rows = conn.execute(
        "SELECT revision,snapshot,recorded_at FROM seats_revisions "
        "WHERE record_id=? AND revision>? ORDER BY revision LIMIT ?",
        (current["record_id"], since, limit + 1),
    ).fetchall()
    return {
        "record_id": current["record_id"], "revision": current["revision"],
        "history": [{"revision": row["revision"], "recorded_at": row["recorded_at"],
                      "snapshot": json.loads(row["snapshot"])} for row in rows[:limit]],
        "next_revision": rows[limit - 1]["revision"] if len(rows) > limit else None,
    }


def seat_result(conn, body, role):
    shift = _shift(conn, body.get("shift_id"))
    member = members.get(conn, body.get("member_id"))
    row = conn.execute(
        "SELECT * FROM seats WHERE shift_id=? AND member_id=?",
        (shift["record_id"], member["record_id"]),
    ).fetchone()
    if row is None:
        raise BusinessError("This member has not checked in to the shift", 404, code="not_found")
    first = conn.execute(
        "SELECT revision,snapshot,recorded_at FROM seats_revisions "
        "WHERE record_id=? AND json_extract(snapshot, '$.status')='seated' "
        "ORDER BY revision LIMIT 1",
        (row["record_id"],),
    ).fetchone()
    return {
        "shift_id": shift["record_id"],
        "member_id": member["record_id"],
        "seat": dict(row),
        "first_assignment": None if first is None else {
            "revision": first["revision"],
            "recorded_at": first["recorded_at"],
            "snapshot": json.loads(first["snapshot"]),
        },
    }
