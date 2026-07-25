import os
import sys
from datetime import date, timedelta
from pathlib import Path

from flask import Flask, flash, jsonify, redirect, render_template, request, send_from_directory, url_for

sys.path.insert(0, str(Path(__file__).resolve().parent))
import db

BASE_DIR = Path(__file__).resolve().parent.parent
IMAGES_DIR = BASE_DIR / "images"

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static"),
)
app.secret_key = os.environ.get("SECRET_KEY", "office-booking-dev-secret")

# Chạy khi module được import (kể cả dưới gunicorn, không chỉ khi `python app.py`)
# để đảm bảo schema + dữ liệu seed luôn sẵn sàng trước request đầu tiên.
db.init_db()

# Ảnh thật trong /images được đặt tên khác với trường "image" gốc trong rooms.json
# (vd: "phong hop sen.jpg" thay vì "room-sen.jpg"). Ánh xạ theo mã phòng để hiển thị
# đúng ảnh có sẵn mà không sửa dữ liệu gốc; phòng không khớp sẽ dùng placeholder.
ROOM_IMAGE_OVERRIDES = {
    "R101": "phong hop sen.jpg",
    "R102": "phong hop mai.jpg",
    "R201": "phong hop cuc.jpg",
    "R202": "phong hop lan.jpg",
    "R301": "phong hop dao.jpg",
    "R302": "phong hop truc.jpg",
}


def resolve_room_image(room):
    override = ROOM_IMAGE_OVERRIDES.get(room["code"])
    if override:
        return override
    image = room.get("image")
    if image:
        return image.rsplit("/", 1)[-1]
    return None


app.jinja_env.globals["resolve_room_image"] = resolve_room_image


@app.route("/images/<path:filename>")
def serve_image(filename):
    return send_from_directory(IMAGES_DIR, filename)


def _week_bounds(today):
    start = today - timedelta(days=today.weekday())
    end = start + timedelta(days=6)
    return start.isoformat(), end.isoformat()


@app.route("/")
def home():
    today = date.today()
    week_start, week_end = _week_bounds(today)
    stats = db.get_stats(today.isoformat(), week_start, week_end)
    return render_template("home.html", stats=stats)


@app.route("/rooms")
def rooms():
    all_rooms = db.get_rooms()
    return render_template("rooms.html", rooms=all_rooms)


@app.route("/rooms/new", methods=["GET", "POST"])
def room_new():
    if request.method == "POST":
        try:
            equipment_list = [e.strip() for e in request.form.get("equipment", "").split(",") if e.strip()]
            db.create_room(
                name=request.form.get("name", ""),
                floor_number=_to_int(request.form.get("floor")),
                capacity=_to_int(request.form.get("capacity")),
                image=request.form.get("image", ""),
                status=request.form.get("status", "active"),
                equipment_list=equipment_list,
            )
            flash("Đã thêm phòng họp mới.", "success")
            return redirect(url_for("rooms"))
        except ValueError as e:
            flash(str(e), "error")
        except Exception:
            flash("Không thể thêm phòng lúc này. Vui lòng kiểm tra lại thông tin.", "error")
    return render_template("room_form.html", room=None, mode="new")


@app.route("/rooms/<int:room_id>/edit", methods=["GET", "POST"])
def room_edit(room_id):
    room = db.get_room(room_id)
    if not room:
        flash("Không tìm thấy phòng họp.", "error")
        return redirect(url_for("rooms"))

    if request.method == "POST":
        try:
            equipment_list = [e.strip() for e in request.form.get("equipment", "").split(",") if e.strip()]
            db.update_room(
                room_id=room_id,
                name=request.form.get("name", ""),
                floor_number=_to_int(request.form.get("floor")),
                capacity=_to_int(request.form.get("capacity")),
                image=request.form.get("image", ""),
                status=request.form.get("status", "active"),
                equipment_list=equipment_list,
            )
            flash("Đã cập nhật thông tin phòng.", "success")
            return redirect(url_for("rooms"))
        except ValueError as e:
            flash(str(e), "error")
        except Exception:
            flash("Không thể lưu thay đổi lúc này. Vui lòng kiểm tra lại thông tin.", "error")
        room = db.get_room(room_id) or room

    return render_template("room_form.html", room=room, mode="edit")


@app.route("/rooms/<int:room_id>/status", methods=["POST"])
def room_status(room_id):
    new_status = request.form.get("status")
    try:
        db.set_room_status(room_id, new_status)
        flash("Đã cập nhật trạng thái phòng.", "success")
    except ValueError as e:
        flash(str(e), "error")
    except Exception:
        flash("Không thể cập nhật trạng thái lúc này.", "error")
    return redirect(url_for("rooms"))


@app.route("/api/available-rooms")
def api_available_rooms():
    query_date = request.args.get("date", "")
    start_time = request.args.get("start", "")
    end_time = request.args.get("end", "")

    if not query_date or not start_time or not end_time:
        return jsonify({"error": "Vui lòng chọn đầy đủ ngày, giờ bắt đầu và giờ kết thúc."}), 400
    if start_time >= end_time:
        return jsonify({"error": "Giờ kết thúc phải sau giờ bắt đầu."}), 400

    try:
        rooms_available = db.available_rooms(query_date, start_time, end_time)
        for r in rooms_available:
            img = resolve_room_image(r)
            r["image_url"] = url_for("serve_image", filename=img) if img else None
        return jsonify({"rooms": rooms_available, "date": query_date, "start": start_time, "end": end_time})
    except Exception:
        return jsonify({"error": "Không thể kiểm tra phòng trống lúc này. Vui lòng thử lại."}), 500


@app.route("/bookings")
def bookings():
    room_id = request.args.get("room_id", type=int)
    booking_date = request.args.get("date") or None
    status = request.args.get("status") or None

    all_rooms = db.get_rooms()
    booking_list = db.get_bookings(room_id=room_id, date=booking_date, status=status)
    return render_template(
        "bookings.html",
        bookings=booking_list,
        rooms=all_rooms,
        filter_room_id=room_id,
        filter_date=booking_date or "",
        filter_status=status or "",
    )


@app.route("/bookings/new", methods=["GET", "POST"])
def booking_new():
    all_rooms = [r for r in db.get_rooms() if r["status"] == "active"]

    if request.method == "POST":
        try:
            room_id = _to_int(request.form.get("room_id"))
            if room_id is None:
                raise ValueError("Vui lòng chọn phòng họp.")
            db.create_booking(
                room_id=room_id,
                date=request.form.get("date", ""),
                start_time=request.form.get("start_time", ""),
                end_time=request.form.get("end_time", ""),
                booked_by=request.form.get("booked_by", ""),
                department=request.form.get("department", ""),
                purpose=request.form.get("purpose", ""),
            )
            flash("Đặt phòng thành công.", "success")
            return redirect(url_for("bookings"))
        except ValueError as e:
            flash(str(e), "error")
        except Exception:
            flash("Không thể đặt phòng lúc này. Vui lòng kiểm tra lại thông tin.", "error")

    prefill = {
        "room_id": request.values.get("room_id", type=int),
        "date": request.values.get("date", ""),
        "start_time": request.values.get("start", request.values.get("start_time", "")),
        "end_time": request.values.get("end", request.values.get("end_time", "")),
    }
    return render_template("booking_form.html", rooms=all_rooms, booking=None, prefill=prefill, mode="new")


@app.route("/bookings/<int:booking_id>/edit", methods=["GET", "POST"])
def booking_edit(booking_id):
    booking = db.get_booking(booking_id)
    if not booking:
        flash("Không tìm thấy lượt đặt phòng.", "error")
        return redirect(url_for("bookings"))

    if request.method == "POST":
        try:
            db.update_booking(
                booking_id=booking_id,
                date=request.form.get("date", ""),
                start_time=request.form.get("start_time", ""),
                end_time=request.form.get("end_time", ""),
                booked_by=request.form.get("booked_by", ""),
                department=request.form.get("department", ""),
                purpose=request.form.get("purpose", ""),
            )
            flash("Đã cập nhật lượt đặt phòng.", "success")
            return redirect(url_for("bookings"))
        except ValueError as e:
            flash(str(e), "error")
        except Exception:
            flash("Không thể lưu thay đổi lúc này. Vui lòng kiểm tra lại thông tin.", "error")
        booking = db.get_booking(booking_id) or booking

    return render_template("booking_form.html", rooms=None, booking=booking, prefill=None, mode="edit")


@app.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
def booking_cancel(booking_id):
    try:
        db.cancel_booking(booking_id)
        flash("Đã hủy lượt đặt phòng.", "success")
    except ValueError as e:
        flash(str(e), "error")
    except Exception:
        flash("Không thể hủy lượt đặt lúc này.", "error")
    return redirect(request.referrer or url_for("bookings"))


def _to_int(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


@app.errorhandler(404)
def not_found(_e):
    return render_template("error.html", message="Không tìm thấy trang bạn yêu cầu."), 404


@app.errorhandler(500)
def server_error(_e):
    return render_template("error.html", message="Đã có lỗi xảy ra. Vui lòng thử lại sau."), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)
