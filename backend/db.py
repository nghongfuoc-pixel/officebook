import json
import sqlite3
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
BASE_DIR = BACKEND_DIR.parent
DB_PATH = BASE_DIR / "office_booking.sqlite"
SCHEMA_PATH = BACKEND_DIR / "schema.sql"
DATA_DIR = BASE_DIR / "data"

STATUS_LABELS_ROOM = {"active": "Đang hoạt động", "maintenance": "Đang bảo trì"}
STATUS_LABELS_BOOKING = {"confirmed": "Đã xác nhận", "cancelled": "Đã hủy"}


def get_connection():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    conn = get_connection()
    try:
        with open(SCHEMA_PATH, "r", encoding="utf-8") as f:
            conn.executescript(f.read())
        conn.commit()
        _seed_if_empty(conn)
    finally:
        conn.close()


def _find_or_create_floor(conn, number):
    row = conn.execute("SELECT id FROM floor WHERE number = ?", (number,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute(
        "INSERT INTO floor (number, name) VALUES (?, ?)", (number, f"Tầng {number}")
    )
    return cur.lastrowid


def _find_or_create_equipment(conn, name):
    name = name.strip()
    row = conn.execute("SELECT id FROM equipment WHERE name = ?", (name,)).fetchone()
    if row:
        return row["id"]
    cur = conn.execute("INSERT INTO equipment (name) VALUES (?)", (name,))
    return cur.lastrowid


def _seed_if_empty(conn):
    existing = conn.execute("SELECT COUNT(*) AS c FROM room").fetchone()["c"]
    if existing > 0:
        return

    rooms_path = DATA_DIR / "rooms.json"
    bookings_path = DATA_DIR / "bookings.json"
    if not rooms_path.exists() or not bookings_path.exists():
        return

    with open(rooms_path, "r", encoding="utf-8") as f:
        rooms = json.load(f)
    with open(bookings_path, "r", encoding="utf-8") as f:
        bookings = json.load(f)

    room_code_to_id = {}
    for room in rooms:
        floor_id = _find_or_create_floor(conn, room["floor"])
        cur = conn.execute(
            """INSERT INTO room (code, floor_id, name, capacity, image, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (room["id"], floor_id, room["name"], room["capacity"], room.get("image"), room["status"]),
        )
        room_id = cur.lastrowid
        room_code_to_id[room["id"]] = room_id
        for eq_name in room.get("equipment", []):
            eq_id = _find_or_create_equipment(conn, eq_name)
            conn.execute(
                "INSERT OR IGNORE INTO room_equipment (room_id, equipment_id) VALUES (?, ?)",
                (room_id, eq_id),
            )

    for b in bookings:
        room_id = room_code_to_id.get(b["roomId"])
        if room_id is None:
            continue
        conn.execute(
            """INSERT INTO booking (code, room_id, date, start_time, end_time, booked_by, department, purpose, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'confirmed')""",
            (b["id"], room_id, b["date"], b["startTime"], b["endTime"], b["bookedBy"], b["department"], b["purpose"]),
        )

    conn.commit()


def _rooms_equipment_map(conn):
    rows = conn.execute(
        """SELECT re.room_id AS room_id, e.name AS name
           FROM room_equipment re JOIN equipment e ON e.id = re.equipment_id
           ORDER BY e.name"""
    ).fetchall()
    mapping = {}
    for row in rows:
        mapping.setdefault(row["room_id"], []).append(row["name"])
    return mapping


def get_rooms():
    conn_rooms = get_connection()
    try:
        rooms = conn_rooms.execute(
            """SELECT room.id, room.code, room.name, room.capacity, room.image, room.status,
                      floor.number AS floor_number, floor.name AS floor_name
               FROM room JOIN floor ON floor.id = room.floor_id
               ORDER BY floor.number, room.name"""
        ).fetchall()
        eq_map = _rooms_equipment_map(conn_rooms)
        result = []
        for r in rooms:
            d = dict(r)
            d["equipment"] = eq_map.get(r["id"], [])
            result.append(d)
        return result
    finally:
        conn_rooms.close()


def get_room(room_id):
    conn = get_connection()
    try:
        r = conn.execute(
            """SELECT room.id, room.code, room.name, room.capacity, room.image, room.status,
                      floor.number AS floor_number, floor.name AS floor_name
               FROM room JOIN floor ON floor.id = room.floor_id
               WHERE room.id = ?""",
            (room_id,),
        ).fetchone()
        if not r:
            return None
        d = dict(r)
        d["equipment"] = _rooms_equipment_map(conn).get(room_id, [])
        return d
    finally:
        conn.close()


def _next_room_code(conn, floor_number):
    row = conn.execute(
        "SELECT code FROM room WHERE code LIKE ? ORDER BY code DESC LIMIT 1", (f"R{floor_number}%",)
    ).fetchone()
    base = floor_number * 100
    if row and row["code"][1:].isdigit():
        try:
            n = int(row["code"][1:])
            return f"R{n + 1}"
        except ValueError:
            pass
    return f"R{base + 1}"


def create_room(name, floor_number, capacity, image, status, equipment_list):
    name = (name or "").strip()
    if not name:
        raise ValueError("Vui lòng nhập tên phòng.")
    if not floor_number or floor_number < 1:
        raise ValueError("Tầng không hợp lệ.")
    if not capacity or capacity < 1:
        raise ValueError("Sức chứa phải lớn hơn 0.")
    if status not in ("active", "maintenance"):
        raise ValueError("Trạng thái không hợp lệ.")

    conn = get_connection()
    try:
        floor_id = _find_or_create_floor(conn, floor_number)
        code = _next_room_code(conn, floor_number)
        cur = conn.execute(
            """INSERT INTO room (code, floor_id, name, capacity, image, status)
               VALUES (?, ?, ?, ?, ?, ?)""",
            (code, floor_id, name, capacity, image or None, status),
        )
        room_id = cur.lastrowid
        for eq_name in equipment_list:
            eq_id = _find_or_create_equipment(conn, eq_name)
            conn.execute(
                "INSERT OR IGNORE INTO room_equipment (room_id, equipment_id) VALUES (?, ?)",
                (room_id, eq_id),
            )
        conn.commit()
        return room_id
    finally:
        conn.close()


def update_room(room_id, name, floor_number, capacity, image, status, equipment_list):
    name = (name or "").strip()
    if not name:
        raise ValueError("Vui lòng nhập tên phòng.")
    if not floor_number or floor_number < 1:
        raise ValueError("Tầng không hợp lệ.")
    if not capacity or capacity < 1:
        raise ValueError("Sức chứa phải lớn hơn 0.")
    if status not in ("active", "maintenance"):
        raise ValueError("Trạng thái không hợp lệ.")

    conn = get_connection()
    try:
        existing = conn.execute("SELECT id FROM room WHERE id = ?", (room_id,)).fetchone()
        if not existing:
            raise ValueError("Không tìm thấy phòng.")
        floor_id = _find_or_create_floor(conn, floor_number)
        conn.execute(
            """UPDATE room SET name = ?, floor_id = ?, capacity = ?, image = ?, status = ?
               WHERE id = ?""",
            (name, floor_id, capacity, image or None, status, room_id),
        )
        conn.execute("DELETE FROM room_equipment WHERE room_id = ?", (room_id,))
        for eq_name in equipment_list:
            eq_id = _find_or_create_equipment(conn, eq_name)
            conn.execute(
                "INSERT OR IGNORE INTO room_equipment (room_id, equipment_id) VALUES (?, ?)",
                (room_id, eq_id),
            )
        conn.commit()
    finally:
        conn.close()


def set_room_status(room_id, status):
    if status not in ("active", "maintenance"):
        raise ValueError("Trạng thái không hợp lệ.")
    conn = get_connection()
    try:
        existing = conn.execute("SELECT id FROM room WHERE id = ?", (room_id,)).fetchone()
        if not existing:
            raise ValueError("Không tìm thấy phòng.")
        conn.execute("UPDATE room SET status = ? WHERE id = ?", (status, room_id))
        conn.commit()
    finally:
        conn.close()


def _overlap_clause():
    # existing.start_time < query_end AND query_start < existing.end_time
    return "start_time < ? AND ? < end_time"


def _overlap_params(start_time, end_time):
    # Matches the ? order in _overlap_clause(): (query_end, query_start)
    return (end_time, start_time)


def available_rooms(date, start_time, end_time):
    conn = get_connection()
    try:
        rooms = conn.execute(
            """SELECT room.id, room.code, room.name, room.capacity, room.image, room.status,
                      floor.number AS floor_number, floor.name AS floor_name
               FROM room JOIN floor ON floor.id = room.floor_id
               WHERE room.status = 'active'
               ORDER BY floor.number, room.name"""
        ).fetchall()
        eq_map = _rooms_equipment_map(conn)
        result = []
        for r in rooms:
            conflict = conn.execute(
                f"""SELECT 1 FROM booking
                    WHERE room_id = ? AND date = ? AND status = 'confirmed'
                    AND {_overlap_clause()} LIMIT 1""",
                (r["id"], date, *_overlap_params(start_time, end_time)),
            ).fetchone()
            if conflict:
                continue
            d = dict(r)
            d["equipment"] = eq_map.get(r["id"], [])
            result.append(d)
        return result
    finally:
        conn.close()


def _next_booking_code(conn):
    row = conn.execute(
        "SELECT code FROM booking WHERE code LIKE 'BK%' ORDER BY id DESC LIMIT 1"
    ).fetchone()
    if row and row["code"][2:].isdigit():
        n = int(row["code"][2:])
        return f"BK{n + 1:03d}"
    return "BK001"


def get_bookings(room_id=None, date=None, status=None):
    conn = get_connection()
    try:
        query = """SELECT booking.id, booking.code, booking.date, booking.start_time, booking.end_time,
                          booking.booked_by, booking.department, booking.purpose, booking.status,
                          room.id AS room_id, room.name AS room_name, room.code AS room_code
                   FROM booking JOIN room ON room.id = booking.room_id
                   WHERE 1 = 1"""
        params = []
        if room_id:
            query += " AND room.id = ?"
            params.append(room_id)
        if date:
            query += " AND booking.date = ?"
            params.append(date)
        if status:
            query += " AND booking.status = ?"
            params.append(status)
        query += " ORDER BY booking.date, booking.start_time"
        rows = conn.execute(query, params).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def get_booking(booking_id):
    conn = get_connection()
    try:
        row = conn.execute(
            """SELECT booking.id, booking.code, booking.date, booking.start_time, booking.end_time,
                      booking.booked_by, booking.department, booking.purpose, booking.status,
                      room.id AS room_id, room.name AS room_name, room.code AS room_code
               FROM booking JOIN room ON room.id = booking.room_id
               WHERE booking.id = ?""",
            (booking_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def _validate_booking_input(date, start_time, end_time, booked_by, department, purpose):
    if not date or not start_time or not end_time:
        raise ValueError("Vui lòng chọn đầy đủ ngày, giờ bắt đầu và giờ kết thúc.")
    if start_time >= end_time:
        raise ValueError("Giờ kết thúc phải sau giờ bắt đầu.")
    if not (booked_by or "").strip():
        raise ValueError("Vui lòng nhập tên người đặt.")
    if not (department or "").strip():
        raise ValueError("Vui lòng nhập phòng ban.")


def create_booking(room_id, date, start_time, end_time, booked_by, department, purpose):
    _validate_booking_input(date, start_time, end_time, booked_by, department, purpose)
    conn = get_connection()
    try:
        room = conn.execute("SELECT id, status FROM room WHERE id = ?", (room_id,)).fetchone()
        if not room:
            raise ValueError("Không tìm thấy phòng họp.")
        if room["status"] != "active":
            raise ValueError("Phòng này đang bảo trì, không thể đặt.")
        conflict = conn.execute(
            f"""SELECT 1 FROM booking
                WHERE room_id = ? AND date = ? AND status = 'confirmed'
                AND {_overlap_clause()} LIMIT 1""",
            (room_id, date, *_overlap_params(start_time, end_time)),
        ).fetchone()
        if conflict:
            raise ValueError("Phòng đã có lượt đặt trùng khung giờ này. Vui lòng chọn khung giờ khác.")
        code = _next_booking_code(conn)
        cur = conn.execute(
            """INSERT INTO booking (code, room_id, date, start_time, end_time, booked_by, department, purpose, status)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'confirmed')""",
            (code, room_id, date, start_time, end_time, booked_by.strip(), department.strip(), (purpose or "").strip()),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def update_booking(booking_id, date, start_time, end_time, booked_by, department, purpose):
    _validate_booking_input(date, start_time, end_time, booked_by, department, purpose)
    conn = get_connection()
    try:
        existing = conn.execute("SELECT id, room_id, status FROM booking WHERE id = ?", (booking_id,)).fetchone()
        if not existing:
            raise ValueError("Không tìm thấy lượt đặt phòng.")
        if existing["status"] != "confirmed":
            raise ValueError("Lượt đặt đã bị hủy, không thể chỉnh sửa.")
        conflict = conn.execute(
            f"""SELECT 1 FROM booking
                WHERE room_id = ? AND date = ? AND status = 'confirmed' AND id != ?
                AND {_overlap_clause()} LIMIT 1""",
            (existing["room_id"], date, booking_id, *_overlap_params(start_time, end_time)),
        ).fetchone()
        if conflict:
            raise ValueError("Khung giờ mới bị trùng với một lượt đặt khác của phòng này.")
        conn.execute(
            """UPDATE booking SET date = ?, start_time = ?, end_time = ?, booked_by = ?, department = ?, purpose = ?
               WHERE id = ?""",
            (date, start_time, end_time, booked_by.strip(), department.strip(), (purpose or "").strip(), booking_id),
        )
        conn.commit()
    finally:
        conn.close()


def cancel_booking(booking_id):
    conn = get_connection()
    try:
        existing = conn.execute("SELECT id, status FROM booking WHERE id = ?", (booking_id,)).fetchone()
        if not existing:
            raise ValueError("Không tìm thấy lượt đặt phòng.")
        if existing["status"] == "cancelled":
            raise ValueError("Lượt đặt này đã được hủy trước đó.")
        conn.execute("UPDATE booking SET status = 'cancelled' WHERE id = ?", (booking_id,))
        conn.commit()
    finally:
        conn.close()


def get_stats(today_str, week_start_str, week_end_str):
    conn = get_connection()
    try:
        total_rooms = conn.execute("SELECT COUNT(*) AS c FROM room").fetchone()["c"]
        bookings_today = conn.execute(
            "SELECT COUNT(*) AS c FROM booking WHERE date = ? AND status = 'confirmed'", (today_str,)
        ).fetchone()["c"]
        bookings_week = conn.execute(
            """SELECT COUNT(*) AS c FROM booking
               WHERE date BETWEEN ? AND ? AND status = 'confirmed'""",
            (week_start_str, week_end_str),
        ).fetchone()["c"]
        return {
            "total_rooms": total_rooms,
            "bookings_today": bookings_today,
            "bookings_this_week": bookings_week,
        }
    finally:
        conn.close()
