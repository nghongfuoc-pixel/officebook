(function () {
  const form = document.getElementById("availability-form");
  const resultsEl = document.getElementById("checker-results");
  const clearBtn = document.getElementById("btn-clear-check");

  if (!form) return;

  function escapeHtml(str) {
    return String(str).replace(/[&<>"']/g, (c) => ({
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    }[c]));
  }

  function showMessage(text, type) {
    resultsEl.innerHTML = `<div class="message-box ${type}">${escapeHtml(text)}</div>`;
  }

  function roomCardHtml(room, ctx) {
    const initial = escapeHtml(room.name.charAt(0) || "?");
    const media = room.image_url
      ? `<img class="room-image" src="${room.image_url}" alt="Ảnh ${escapeHtml(room.name)}" loading="lazy" onerror="this.replaceWith(Object.assign(document.createElement('div'),{className:'room-image-placeholder',textContent:'${initial}'}))" />`
      : `<div class="room-image-placeholder">${initial}</div>`;
    const equipmentTags = (room.equipment || [])
      .map((e) => `<span class="tag">${escapeHtml(e)}</span>`)
      .join("");
    const bookUrl = `/bookings/new?room_id=${encodeURIComponent(room.id)}&date=${encodeURIComponent(ctx.date)}&start=${encodeURIComponent(ctx.start)}&end=${encodeURIComponent(ctx.end)}`;
    return `
      <article class="card room-card">
        ${media}
        <div class="room-body">
          <span class="badge status-active">✅ Đang hoạt động</span>
          <h3>${escapeHtml(room.name)}</h3>
          <div class="room-meta">
            <span>🏢 Tầng ${escapeHtml(room.floor_number)}</span>
            <span>👥 ${escapeHtml(room.capacity)} người</span>
          </div>
          <div class="room-equipment">${equipmentTags || '<span class="tag">Không có thiết bị ghi nhận</span>'}</div>
          <div class="room-actions">
            <a class="btn btn-sm" href="${bookUrl}">Đặt phòng</a>
          </div>
        </div>
      </article>
    `;
  }

  async function handleCheck(event) {
    event.preventDefault();

    const dateVal = document.getElementById("input-date").value;
    const startVal = document.getElementById("input-start").value;
    const endVal = document.getElementById("input-end").value;

    if (!dateVal || !startVal || !endVal) {
      showMessage("Vui lòng chọn đầy đủ ngày, giờ bắt đầu và giờ kết thúc.", "info");
      return;
    }
    if (startVal >= endVal) {
      showMessage("Giờ kết thúc phải sau giờ bắt đầu. Vui lòng kiểm tra lại khung giờ.", "info");
      return;
    }

    resultsEl.innerHTML = `<div class="skeleton-text">Đang kiểm tra…</div>`;

    try {
      const params = new URLSearchParams({ date: dateVal, start: startVal, end: endVal });
      const res = await fetch(`/api/available-rooms?${params.toString()}`);
      const data = await res.json();

      if (!res.ok) {
        showMessage(data.error || "Không thể kiểm tra phòng trống lúc này. Vui lòng thử lại.", "info");
        return;
      }

      const rooms = data.rooms || [];
      const dateLabel = dateVal.split("-").reverse().join("/");

      if (rooms.length === 0) {
        showMessage(
          `Không có phòng nào trống vào ${startVal}–${endVal} ngày ${dateLabel}. Vui lòng thử ngày hoặc khung giờ khác.`,
          "info"
        );
        return;
      }

      const ctx = { date: dateVal, start: startVal, end: endVal };
      resultsEl.innerHTML =
        `<div class="message-box success" style="margin-bottom:14px;">Tìm thấy ${rooms.length} phòng trống vào ${startVal}–${endVal} ngày ${dateLabel}:</div>` +
        `<div class="rooms-grid">${rooms.map((r) => roomCardHtml(r, ctx)).join("")}</div>`;
    } catch (err) {
      showMessage("Không thể kết nối máy chủ để kiểm tra phòng trống. Vui lòng thử lại.", "info");
    }
  }

  function clearCheck() {
    form.reset();
    resultsEl.innerHTML = "";
  }

  form.addEventListener("submit", handleCheck);
  if (clearBtn) clearBtn.addEventListener("click", clearCheck);
})();
