"""Load the example source records and replay the ordinary operator workflow."""
from hashlib import sha256
import json
from pathlib import Path

from domain.commands import OPERATIONS
from runtime.errors import BusinessError

SOURCE = Path(__file__).resolve().parents[1] / "fixtures" / "source-records.json"


def seed(conn):
    raw = SOURCE.read_bytes()
    checksum = sha256(raw).hexdigest()
    previous = conn.execute(
        "SELECT imported_rows FROM sample_imports WHERE fingerprint=?", (checksum,),
    ).fetchone()
    if previous:
        return {"imported_rows": previous[0], "fingerprint": checksum}
    source = json.loads(raw)
    for route, body in source:
        OPERATIONS[route][0](conn, body, "admin")
    conn.execute("INSERT INTO sample_imports(fingerprint,imported_rows) VALUES(?,?)", (checksum, len(source)))
    return {"imported_rows": len(source), "fingerprint": checksum}


def demo(conn):
    results = []
    for route, role, body in [('recommend-practice', 'viewer', {'record_id': 's1'}), ('set-zone-status', 'admin', {'record_id': 'z1', 'expected': 1, 'status': 'closed'}), ('recommend-practice', 'viewer', {'record_id': 's1'})]:
        try:
            result = OPERATIONS[route][0](conn, body, role)
        except BusinessError as error:
            result = {"status": error.status, **error.payload()}
        results.append({"operation": route, "result": result})
    return {"trace": results}
