// Admin Dashboard module: KPIs, Bookings, Driver Assignment, Tours, Cars, Drivers, Pricing, Customers, Messages, Notifications.

import { apiFetch, closeModal, currency, escapeHtml, openModal, showToast, state } from "./api.js";

const adminState = {
  tab: "overview",
  overview: null,
  bookings: [],
  tours: [],
  cars: [],
  drivers: [],
  customers: [],
  pricing: [],
  messages: [],
  notifications: [],
  bookingFilter: "All",
  bookingSearch: "",
};

export async function renderAdminPage(container, navigate, refreshBootstrap) {
  if (!state.user || state.user.role !== "admin") {
    container.innerHTML = `
      <section class="section">
        <div class="container" style="max-width:480px;">
          <div class="panel">
            <span class="section-kicker">Admin Access</span>
            <h2 style="margin-bottom:8px;">Secure Admin Portal</h2>
            <p class="card-text">Sign in with an administrator account to manage bookings, fleet, tour packages, drivers, and pricing.</p>
            <div id="admin-login-err" class="alert alert-error hidden"></div>
            <form id="admin-login-form" class="form-grid" style="grid-template-columns:1fr;">
            <div class="form-group">
              <label for="adm-email">Admin Email</label>
              <input id="adm-email" type="email" class="input" required value="surendra7997462@gmail.com" />
            </div>
            <div class="form-group">
              <label for="adm-pw">Password</label>
              <input id="adm-pw" type="password" class="input" required placeholder="Enter admin password" />
            </div>
            <button type="submit" class="btn btn-primary btn-lg">Sign In to Admin Dashboard</button>
          </form>
          <div class="alert alert-info" style="margin-top:16px;margin-bottom:0;font-size:0.83rem;">
            <strong>Demo Admin Credentials:</strong><br/>
            Email: <code>surendra7997462@gmail.com</code> &nbsp;|&nbsp; Password: <code>Admin@123</code>
          </div>
          </div>
        </div>
      </section>
    `;
    document.getElementById("admin-login-form").onsubmit = async (e) => {
      e.preventDefault();
      const errBox = document.getElementById("admin-login-err");
      errBox.classList.add("hidden");
      try {
        const res = await apiFetch("/api/auth/login", {
          method: "POST",
          body: {
            email: document.getElementById("adm-email").value.trim(),
            password: document.getElementById("adm-pw").value,
          },
        });
        if (res.user.role !== "admin") {
          errBox.textContent = "This account does not have administrator privileges.";
          errBox.classList.remove("hidden");
          return;
        }
        state.user = res.user;
        await refreshBootstrap();
        showToast("Welcome back, Admin!", "success");
        renderAdminPage(container, navigate, refreshBootstrap);
      } catch (err) {
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    };
    return;
  }

  container.innerHTML = `<section class="section" style="padding:32px 0;"><div class="container"><div class="panel">Loading Admin Dashboard...</div></div></section>`;
  await loadAdminTabData(adminState.tab);
  drawAdminShell(container, navigate, refreshBootstrap);
}

async function loadAdminTabData(tab) {
  const [ov, driversRes, carsRes] = await Promise.all([
    apiFetch("/api/admin/overview"),
    apiFetch("/api/admin/drivers"),
    apiFetch("/api/admin/cars"),
  ]);
  adminState.overview = ov;
  adminState.drivers = driversRes.drivers;
  adminState.cars = carsRes.cars;

  if (tab === "bookings") {
    adminState.bookings = (await apiFetch("/api/admin/bookings")).bookings;
  } else if (tab === "tours") {
    adminState.tours = (await apiFetch("/api/admin/tours")).tours;
  } else if (tab === "customers") {
    adminState.customers = (await apiFetch("/api/admin/customers")).customers;
  } else if (tab === "pricing") {
    adminState.pricing = (await apiFetch("/api/admin/pricing")).items;
  } else if (tab === "messages") {
    adminState.messages = (await apiFetch("/api/admin/messages")).messages;
  } else if (tab === "notifications") {
    adminState.notifications = (await apiFetch("/api/admin/notifications")).notifications;
  }
}

function drawAdminShell(container, navigate, refreshBootstrap) {
  const stats = adminState.overview?.stats || {};
  const navItems = [
    { id: "overview", label: "Dashboard Overview" },
    { id: "bookings", label: "Bookings & Drivers", count: stats.total_bookings },
    { id: "tours", label: "Tour Packages" },
    { id: "cars", label: "Fleet & Cars" },
    { id: "drivers", label: "Drivers" },
    { id: "pricing", label: "Prices & Settings" },
    { id: "customers", label: "Customers", count: stats.total_customers },
    { id: "messages", label: "Contact Messages", count: stats.new_messages },
    { id: "notifications", label: "Email & WA Log" },
  ];

  container.innerHTML = `
    <section class="section" style="padding:32px 0 60px;">
      <div class="container">
        <div class="section-header" style="margin-bottom:22px;">
          <div>
            <span class="section-kicker">Administration</span>
            <h1 class="section-title">Surendra Car Travels Control Center</h1>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;">
            <button class="btn btn-outline btn-sm" id="adm-refresh-btn">Refresh Data</button>
            <button class="btn btn-primary btn-sm" id="adm-go-site">View Live Website</button>
          </div>
        </div>

        <div class="admin-shell">
          <aside class="admin-sidebar">
            <div style="font-size:0.75rem;text-transform:uppercase;letter-spacing:0.08em;color:#94a3b8;padding:6px 12px 10px;">
              Management
            </div>
            ${navItems
              .map(
                (item) => `
              <button class="admin-nav-btn ${adminState.tab === item.id ? "active" : ""}" data-tab="${item.id}">
                <span>${item.label}</span>
                ${item.count !== undefined ? `<span style="background:rgba(255,255,255,0.16);padding:2px 8px;border-radius:999px;font-size:0.75rem;">${item.count}</span>` : ""}
              </button>
            `
              )
              .join("")}
          </aside>

          <div id="admin-tab-body"></div>
        </div>
      </div>
    </section>
  `;

  document.getElementById("adm-go-site").onclick = () => navigate("/");
  document.getElementById("adm-refresh-btn").onclick = async () => {
    await loadAdminTabData(adminState.tab);
    drawAdminShell(container, navigate, refreshBootstrap);
    showToast("Dashboard refreshed.", "success");
  };

  container.querySelectorAll(".admin-nav-btn").forEach((btn) => {
    btn.onclick = async () => {
      adminState.tab = btn.dataset.tab;
      await loadAdminTabData(adminState.tab);
      drawAdminShell(container, navigate, refreshBootstrap);
    };
  });

  const bodyEl = document.getElementById("admin-tab-body");
  if (adminState.tab === "overview") renderOverviewTab(bodyEl, container, navigate, refreshBootstrap);
  else if (adminState.tab === "bookings") renderBookingsTab(bodyEl, container, navigate, refreshBootstrap);
  else if (adminState.tab === "tours") renderToursTab(bodyEl, container, navigate, refreshBootstrap);
  else if (adminState.tab === "cars") renderCarsTab(bodyEl, container, navigate, refreshBootstrap);
  else if (adminState.tab === "drivers") renderDriversTab(bodyEl, container, navigate, refreshBootstrap);
  else if (adminState.tab === "pricing") renderPricingTab(bodyEl, refreshBootstrap);
  else if (adminState.tab === "customers") renderCustomersTab(bodyEl);
  else if (adminState.tab === "messages") renderMessagesTab(bodyEl, container, navigate, refreshBootstrap);
  else if (adminState.tab === "notifications") renderNotificationsTab(bodyEl);
}

function renderOverviewTab(bodyEl, container, navigate, refreshBootstrap) {
  const s = adminState.overview.stats;
  const recent = adminState.overview.recent_bookings || [];

  bodyEl.innerHTML = `
    <div class="kpi-grid">
      <div class="kpi-card"><span>Total Bookings</span><strong>${s.total_bookings}</strong></div>
      <div class="kpi-card"><span>Today's Bookings</span><strong>${s.todays_bookings}</strong></div>
      <div class="kpi-card"><span>Upcoming Trips</span><strong>${s.upcoming_trips}</strong></div>
      <div class="kpi-card"><span>Completed Trips</span><strong>${s.completed_trips}</strong></div>
      <div class="kpi-card"><span>Cancelled</span><strong>${s.cancelled_bookings}</strong></div>
      <div class="kpi-card" style="background:linear-gradient(135deg,#0b132b,#1d4ed8);color:#fff;">
        <span style="color:#bfdbfe;">Total Revenue</span>
        <strong style="color:#fff;">${currency(s.total_revenue)}</strong>
      </div>
    </div>

    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:16px;flex-wrap:wrap;gap:10px;">
        <h3>Recent Bookings</h3>
        <button class="btn btn-primary btn-sm" id="ov-manage-bookings">Manage All Bookings</button>
      </div>
      ${renderBookingsTable(recent, true)}
    </div>
  `;

  document.getElementById("ov-manage-bookings").onclick = async () => {
    adminState.tab = "bookings";
    await loadAdminTabData("bookings");
    drawAdminShell(container, navigate, refreshBootstrap);
  };
  bindBookingTableActions(bodyEl, container, navigate, refreshBootstrap);
}

function renderBookingsTable(bookings, compact = false) {
  if (!bookings.length) {
    return `<p class="card-text">No bookings match your current filter.</p>`;
  }
  return `
    <div class="table-wrap">
      <table>
        <thead>
          <tr>
            <th>Booking ID</th>
            <th>Customer</th>
            <th>Route & Date</th>
            <th>Car</th>
            <th>Fare</th>
            <th>Status</th>
            <th>Assigned Driver</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          ${bookings
            .map(
              (b) => `
            <tr>
              <td><strong>${escapeHtml(b.booking_id)}</strong><div style="font-size:0.75rem;color:#64748b;">${escapeHtml(b.trip_type)}</div></td>
              <td>
                <strong>${escapeHtml(b.customer_name)}</strong>
                <div style="font-size:0.78rem;color:#475569;">${escapeHtml(b.customer_phone)}</div>
                ${!compact ? `<div style="font-size:0.75rem;color:#64748b;">${escapeHtml(b.customer_email)}</div>` : ""}
              </td>
              <td>
                <div>${escapeHtml(b.pickup_location)} &rarr; ${escapeHtml(b.destination)}</div>
                <div style="font-size:0.78rem;color:#64748b;">${escapeHtml(b.pickup_date)} at ${escapeHtml(b.pickup_time)}</div>
              </td>
              <td>${escapeHtml(b.car_type)}</td>
              <td><strong>${currency(b.estimated_price)}</strong></td>
              <td><span class="badge badge-${escapeHtml(b.status)}">${escapeHtml(b.status)}</span></td>
              <td>
                ${
                  b.driver
                    ? `<div><strong>${escapeHtml(b.driver.name)}</strong></div><div style="font-size:0.75rem;color:#64748b;">${escapeHtml(b.driver.car_registration_number)}</div>`
                    : `<span style="color:#94a3b8;font-size:0.8rem;">Unassigned</span>`
                }
              </td>
              <td>
                <div style="display:flex;gap:6px;flex-wrap:wrap;">
                  <button class="btn btn-outline btn-sm act-edit-booking" data-id="${escapeHtml(b.booking_id)}">Manage</button>
                  <button class="btn btn-whatsapp btn-sm act-notify-booking" data-id="${escapeHtml(b.booking_id)}" title="Send Email & WhatsApp Notification">Notify</button>
                </div>
              </td>
            </tr>
          `
            )
            .join("")}
        </tbody>
      </table>
    </div>
  `;
}

function renderBookingsTab(bodyEl, container, navigate, refreshBootstrap) {
  const statuses = ["All", "Pending", "Confirmed", "Completed", "Cancelled"];
  const filtered = adminState.bookings.filter((b) => {
    const matchStatus = adminState.bookingFilter === "All" || b.status === adminState.bookingFilter;
    const q = adminState.bookingSearch.toLowerCase();
    const matchQ =
      !q ||
      b.booking_id.toLowerCase().includes(q) ||
      b.customer_name.toLowerCase().includes(q) ||
      b.customer_phone.toLowerCase().includes(q) ||
      b.destination.toLowerCase().includes(q);
    return matchStatus && matchQ;
  });

  bodyEl.innerHTML = `
    <div class="panel">
      <div class="filter-bar" style="margin-bottom:18px;">
        <div class="filter-pills">
          ${statuses
            .map(
              (st) =>
                `<button class="filter-pill ${adminState.bookingFilter === st ? "active" : ""}" data-st="${st}">${st}</button>`
            )
            .join("")}
        </div>
        <input id="adm-bk-search" class="input" style="max-width:260px;" placeholder="Search ID, name, phone..." value="${escapeHtml(adminState.bookingSearch)}" />
      </div>
      ${renderBookingsTable(filtered, false)}
    </div>
  `;

  bodyEl.querySelectorAll("[data-st]").forEach((p) => {
    p.onclick = () => {
      adminState.bookingFilter = p.dataset.st;
      renderBookingsTab(bodyEl, container, navigate, refreshBootstrap);
    };
  });
  document.getElementById("adm-bk-search").oninput = (e) => {
    adminState.bookingSearch = e.target.value;
    renderBookingsTab(bodyEl, container, navigate, refreshBootstrap);
  };
  bindBookingTableActions(bodyEl, container, navigate, refreshBootstrap);
}

function bindBookingTableActions(bodyEl, container, navigate, refreshBootstrap) {
  bodyEl.querySelectorAll(".act-edit-booking").forEach((btn) => {
    btn.onclick = () => {
      const id = btn.dataset.id;
      const list = adminState.tab === "overview" ? adminState.overview.recent_bookings : adminState.bookings;
      const b = list.find((x) => x.booking_id === id);
      if (!b) return;
      openBookingManageModal(b, async () => {
        await loadAdminTabData(adminState.tab);
        drawAdminShell(container, navigate, refreshBootstrap);
      });
    };
  });

  bodyEl.querySelectorAll(".act-notify-booking").forEach((btn) => {
    btn.onclick = async () => {
      btn.disabled = true;
      try {
        await apiFetch(`/api/admin/bookings/${encodeURIComponent(btn.dataset.id)}/notify`, { method: "POST" });
        showToast(`Email & WhatsApp notifications sent for ${btn.dataset.id}`, "success");
      } catch (err) {
        showToast(err.message, "error");
      } finally {
        btn.disabled = false;
      }
    };
  });
}

function openBookingManageModal(b, onSaved) {
  openModal(`
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <h3>Manage Booking ${escapeHtml(b.booking_id)}</h3>
      <button class="btn btn-outline btn-sm" id="m-close">Close</button>
    </div>
    <div class="alert alert-info" style="font-size:0.86rem;">
      <strong>Customer:</strong> ${escapeHtml(b.customer_name)} (${escapeHtml(b.customer_phone)}, ${escapeHtml(b.customer_email)})<br/>
      <strong>Trip:</strong> ${escapeHtml(b.pickup_location)} &rarr; ${escapeHtml(b.destination)}<br/>
      <strong>Schedule:</strong> ${escapeHtml(b.pickup_date)} at ${escapeHtml(b.pickup_time)} ${b.return_date ? `(Return: ${escapeHtml(b.return_date)})` : ""}<br/>
      <strong>Passengers:</strong> ${b.passengers} | <strong>Car:</strong> ${escapeHtml(b.car_type)}<br/>
      ${b.additional_requirements ? `<strong>Notes:</strong> ${escapeHtml(b.additional_requirements)}` : ""}
    </div>
    <form id="m-bk-form" class="form-grid">
      <div class="form-group">
        <label>Booking Status</label>
        <select id="m-bk-status">
          ${["Pending", "Confirmed", "Completed", "Cancelled"]
            .map((s) => `<option value="${s}" ${b.status === s ? "selected" : ""}>${s}</option>`)
            .join("")}
        </select>
      </div>
      <div class="form-group">
        <label>Estimated Price</label>
        <input id="m-bk-price" type="number" step="0.01" class="input" value="${b.estimated_price}" />
      </div>
      <div class="form-group full">
        <label>Assign Driver (auto-confirms Pending bookings & notifies customer)</label>
        <select id="m-bk-driver">
          <option value="">-- No Driver Assigned --</option>
          ${adminState.drivers
            .map(
              (d) =>
                `<option value="${d.id}" ${b.driver_id === d.id ? "selected" : ""}>${escapeHtml(d.name)} — ${escapeHtml(d.car_model)} (${escapeHtml(d.car_registration_number)}) ${d.is_available ? "" : "[Busy]"}</option>`
            )
            .join("")}
        </select>
      </div>
      <div class="form-group full" style="flex-direction:row;justify-content:flex-end;gap:10px;margin-top:6px;">
        <button type="submit" class="btn btn-primary">Save & Dispatch Notifications</button>
      </div>
    </form>
  `);
  document.getElementById("m-close").onclick = closeModal;
  document.getElementById("m-bk-form").onsubmit = async (e) => {
    e.preventDefault();
    try {
      await apiFetch(`/api/admin/bookings/${encodeURIComponent(b.booking_id)}`, {
        method: "PUT",
        body: {
          status: document.getElementById("m-bk-status").value,
          driver_id: document.getElementById("m-bk-driver").value || null,
          estimated_price: Number(document.getElementById("m-bk-price").value),
        },
      });
      closeModal();
      showToast(`Booking ${b.booking_id} updated & customer notified.`, "success");
      await onSaved();
    } catch (err) {
      showToast(err.message, "error");
    }
  };
}

function renderToursTab(bodyEl, container, navigate, refreshBootstrap) {
  bodyEl.innerHTML = `
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <h3>Manage Tour Packages & Prices</h3>
        <button class="btn btn-primary btn-sm" id="adm-add-tour">+ Add Tour Package</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Tour Name</th><th>Category</th><th>Route</th><th>Duration</th><th>Car</th><th>Price</th><th>Actions</th></tr>
          </thead>
          <tbody>
            ${adminState.tours
              .map(
                (t) => `
              <tr>
                <td><strong>${escapeHtml(t.name)}</strong></td>
                <td>${escapeHtml(t.category)}</td>
                <td>${escapeHtml(t.starting_location)} &rarr; ${escapeHtml(t.destination)}</td>
                <td>${escapeHtml(t.duration)}</td>
                <td>${escapeHtml(t.car_type)}</td>
                <td><strong>${currency(t.price)}</strong></td>
                <td>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-outline btn-sm act-edit-tour" data-id="${t.id}">Edit</button>
                    <button class="btn btn-danger btn-sm act-del-tour" data-id="${t.id}">Delete</button>
                  </div>
                </td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("adm-add-tour").onclick = () => openTourModal(null, async () => {
    await refreshBootstrap();
    await loadAdminTabData("tours");
    drawAdminShell(container, navigate, refreshBootstrap);
  });

  bodyEl.querySelectorAll(".act-edit-tour").forEach((btn) => {
    btn.onclick = () => {
      const t = adminState.tours.find((x) => x.id === Number(btn.dataset.id));
      openTourModal(t, async () => {
        await refreshBootstrap();
        await loadAdminTabData("tours");
        drawAdminShell(container, navigate, refreshBootstrap);
      });
    };
  });

  bodyEl.querySelectorAll(".act-del-tour").forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm("Delete this tour package?")) return;
      await apiFetch(`/api/admin/tours/${btn.dataset.id}`, { method: "DELETE" });
      await refreshBootstrap();
      await loadAdminTabData("tours");
      drawAdminShell(container, navigate, refreshBootstrap);
      showToast("Tour package deleted.", "success");
    };
  });
}

function openTourModal(tour, onSaved) {
  const isEdit = Boolean(tour);
  const categories = ["Local City Tour", "One-Day Trip", "Family Tour", "Temple Tour", "Airport Pickup & Drop", "Outstation Trips", "Weekend Tour Packages"];
  const images = [
    ["/static/images/dest-taj.jpg", "Taj Mahal Agra"],
    ["/static/images/dest-manali.jpg", "Manali Himalayas"],
    ["/static/images/dest-jaipur.jpg", "Jaipur Heritage"],
    ["/static/images/dest-goa.jpg", "Goa Coast"],
    ["/static/images/dest-kerala.jpg", "Kerala Backwaters"],
    ["/static/images/tour-city.jpg", "City Heritage"],
    ["/static/images/tour-temple.jpg", "Sacred Temple"],
    ["/static/images/car-dzire-white.jpg", "Airport Dzire White"],
  ];

  openModal(`
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <h3>${isEdit ? "Edit Tour Package" : "Add New Tour Package"}</h3>
      <button class="btn btn-outline btn-sm" id="m-close">Close</button>
    </div>
    <form id="m-tour-form" class="form-grid">
      <div class="form-group full"><label>Tour Name</label><input id="t-name" class="input" required value="${escapeHtml(tour?.name || "")}" /></div>
      <div class="form-group"><label>Category</label>
        <select id="t-cat">${categories.map((c) => `<option ${tour?.category === c ? "selected" : ""}>${c}</option>`).join("")}</select>
      </div>
      <div class="form-group"><label>Car Type</label>
        <select id="t-car">${["Sedan", "SUV", "MUV", "Luxury Sedan", "Tempo Traveller"].map((c) => `<option ${tour?.car_type === c ? "selected" : ""}>${c}</option>`).join("")}</select>
      </div>
      <div class="form-group"><label>Starting Location</label><input id="t-start" class="input" required value="${escapeHtml(tour?.starting_location || "")}" /></div>
      <div class="form-group"><label>Destination</label><input id="t-dest" class="input" required value="${escapeHtml(tour?.destination || "")}" /></div>
      <div class="form-group"><label>Duration</label><input id="t-dur" class="input" required value="${escapeHtml(tour?.duration || "1 Day / 120 km")}" /></div>
      <div class="form-group"><label>Distance (km)</label><input id="t-dist" type="number" class="input" value="${tour?.distance_km ?? 120}" /></div>
      <div class="form-group"><label>Package Price</label><input id="t-price" type="number" class="input" required value="${tour?.price ?? 3499}" /></div>
      <div class="form-group"><label>Cover Image</label>
        <select id="t-img">${images.map(([url, lbl]) => `<option value="${url}" ${tour?.image_url === url ? "selected" : ""}>${lbl}</option>`).join("")}</select>
      </div>
      <div class="form-group full"><label>Description</label><textarea id="t-desc" rows="3" required>${escapeHtml(tour?.description || "")}</textarea></div>
      <div class="form-group full"><label>Highlights (comma separated)</label><input id="t-high" class="input" value="${escapeHtml((tour?.highlights || []).join(", "))}" /></div>
      <div class="form-group full" style="flex-direction:row;justify-content:flex-end;gap:10px;">
        <button type="submit" class="btn btn-primary">${isEdit ? "Update Tour" : "Create Tour"}</button>
      </div>
    </form>
  `);
  document.getElementById("m-close").onclick = closeModal;
  document.getElementById("m-tour-form").onsubmit = async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById("t-name").value.trim(),
      category: document.getElementById("t-cat").value,
      car_type: document.getElementById("t-car").value,
      starting_location: document.getElementById("t-start").value.trim(),
      destination: document.getElementById("t-dest").value.trim(),
      duration: document.getElementById("t-dur").value.trim(),
      distance_km: Number(document.getElementById("t-dist").value || 0),
      price: Number(document.getElementById("t-price").value || 0),
      image_url: document.getElementById("t-img").value,
      description: document.getElementById("t-desc").value.trim(),
      highlights: document.getElementById("t-high").value,
      is_popular: true,
      is_active: true,
    };
    if (isEdit) await apiFetch(`/api/admin/tours/${tour.id}`, { method: "PUT", body: payload });
    else await apiFetch("/api/admin/tours", { method: "POST", body: payload });
    closeModal();
    showToast("Tour package saved.", "success");
    await onSaved();
  };
}

function renderCarsTab(bodyEl, container, navigate, refreshBootstrap) {
  bodyEl.innerHTML = `
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <h3>Manage Cars & Rental Rates</h3>
        <button class="btn btn-primary btn-sm" id="adm-add-car">+ Add Vehicle</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Car</th><th>Category</th><th>Seats</th><th>Base Fare</th><th>Per km</th><th>Daily Rate</th><th>Reg. No.</th><th>Actions</th></tr>
          </thead>
          <tbody>
            ${adminState.cars
              .map(
                (c) => `
              <tr>
                <td><strong>${escapeHtml(c.name)}</strong><div style="font-size:0.76rem;color:#64748b;">${escapeHtml(c.fuel_type)} &bull; ${escapeHtml(c.transmission)}</div></td>
                <td>${escapeHtml(c.category)}</td>
                <td>${c.seating_capacity} Seats</td>
                <td>${currency(c.base_fare)}</td>
                <td>${currency(c.per_km_rate)}/km</td>
                <td>${currency(c.daily_rate)}/day</td>
                <td>${escapeHtml(c.registration_number)}</td>
                <td>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-outline btn-sm act-edit-car" data-id="${c.id}">Edit</button>
                    <button class="btn btn-danger btn-sm act-del-car" data-id="${c.id}">Delete</button>
                  </div>
                </td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("adm-add-car").onclick = () => openCarModal(null, async () => {
    await refreshBootstrap();
    await loadAdminTabData("cars");
    drawAdminShell(container, navigate, refreshBootstrap);
  });
  bodyEl.querySelectorAll(".act-edit-car").forEach((btn) => {
    btn.onclick = () => {
      const c = adminState.cars.find((x) => x.id === Number(btn.dataset.id));
      openCarModal(c, async () => {
        await refreshBootstrap();
        await loadAdminTabData("cars");
        drawAdminShell(container, navigate, refreshBootstrap);
      });
    };
  });
  bodyEl.querySelectorAll(".act-del-car").forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm("Delete this vehicle?")) return;
      await apiFetch(`/api/admin/cars/${btn.dataset.id}`, { method: "DELETE" });
      await refreshBootstrap();
      await loadAdminTabData("cars");
      drawAdminShell(container, navigate, refreshBootstrap);
      showToast("Vehicle removed.", "success");
    };
  });
}

function openCarModal(car, onSaved) {
  const isEdit = Boolean(car);
  const images = [
    ["/static/images/car-dzire-white.jpg", "Swift Dzire (White)"],
    ["/static/images/car-ertiga-white.jpg", "Maruti Ertiga (White)"],
    ["/static/images/car-carens-white.jpg", "Kia Carens (White)"],
    ["/static/images/car-innova-white.jpg", "Innova Crysta (White)"],
    ["/static/images/car-thar-black.jpg", "Mahindra Thar (Black)"],
  ];
  openModal(`
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <h3>${isEdit ? "Edit Vehicle" : "Add Vehicle"}</h3>
      <button class="btn btn-outline btn-sm" id="m-close">Close</button>
    </div>
    <form id="m-car-form" class="form-grid">
      <div class="form-group full"><label>Display Name</label><input id="c-name" class="input" required value="${escapeHtml(car?.name || "")}" /></div>
      <div class="form-group"><label>Category</label>
        <select id="c-cat">${["Sedan", "SUV", "MUV", "Luxury Sedan", "Tempo Traveller"].map((c) => `<option ${car?.category === c ? "selected" : ""}>${c}</option>`).join("")}</select>
      </div>
      <div class="form-group"><label>Model</label><input id="c-model" class="input" required value="${escapeHtml(car?.model || "")}" /></div>
      <div class="form-group"><label>Seating Capacity</label><input id="c-seats" type="number" class="input" required value="${car?.seating_capacity ?? 4}" /></div>
      <div class="form-group"><label>Registration Number</label><input id="c-reg" class="input" required value="${escapeHtml(car?.registration_number || "")}" /></div>
      <div class="form-group"><label>Base Fare</label><input id="c-base" type="number" class="input" required value="${car?.base_fare ?? 800}" /></div>
      <div class="form-group"><label>Per km Rate</label><input id="c-km" type="number" class="input" required value="${car?.per_km_rate ?? 14}" /></div>
      <div class="form-group"><label>Daily Rate</label><input id="c-day" type="number" class="input" required value="${car?.daily_rate ?? 2400}" /></div>
      <div class="form-group"><label>Image</label>
        <select id="c-img">${images.map(([url, lbl]) => `<option value="${url}" ${car?.image_url === url ? "selected" : ""}>${lbl}</option>`).join("")}</select>
      </div>
      <div class="form-group full"><label>Features (comma separated)</label><input id="c-feat" class="input" value="${escapeHtml((car?.features || []).join(", "))}" /></div>
      <div class="form-group full" style="flex-direction:row;justify-content:flex-end;">
        <button type="submit" class="btn btn-primary">${isEdit ? "Update Vehicle" : "Add Vehicle"}</button>
      </div>
    </form>
  `);
  document.getElementById("m-close").onclick = closeModal;
  document.getElementById("m-car-form").onsubmit = async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById("c-name").value.trim(),
      category: document.getElementById("c-cat").value,
      model: document.getElementById("c-model").value.trim(),
      seating_capacity: Number(document.getElementById("c-seats").value || 4),
      registration_number: document.getElementById("c-reg").value.trim(),
      base_fare: Number(document.getElementById("c-base").value || 0),
      per_km_rate: Number(document.getElementById("c-km").value || 0),
      daily_rate: Number(document.getElementById("c-day").value || 0),
      image_url: document.getElementById("c-img").value,
      features: document.getElementById("c-feat").value,
      is_available: true,
    };
    if (isEdit) await apiFetch(`/api/admin/cars/${car.id}`, { method: "PUT", body: payload });
    else await apiFetch("/api/admin/cars", { method: "POST", body: payload });
    closeModal();
    showToast("Vehicle saved.", "success");
    await onSaved();
  };
}

function renderDriversTab(bodyEl, container, navigate, refreshBootstrap) {
  bodyEl.innerHTML = `
    <div class="panel">
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:18px;">
        <h3>Manage Drivers</h3>
        <button class="btn btn-primary btn-sm" id="adm-add-drv">+ Add Driver</button>
      </div>
      <div class="table-wrap">
        <table>
          <thead>
            <tr><th>Driver Name</th><th>Phone / WhatsApp</th><th>License</th><th>Assigned Car</th><th>Reg. No.</th><th>Status</th><th>Actions</th></tr>
          </thead>
          <tbody>
            ${adminState.drivers
              .map(
                (d) => `
              <tr>
                <td><strong>${escapeHtml(d.name)}</strong><div style="font-size:0.75rem;color:#64748b;">${d.experience_years} yrs exp &bull; ${d.rating}★</div></td>
                <td>${escapeHtml(d.phone)}</td>
                <td>${escapeHtml(d.license_number)}</td>
                <td>${escapeHtml(d.car_model)}</td>
                <td>${escapeHtml(d.car_registration_number)}</td>
                <td><span class="badge ${d.is_available ? "badge-Confirmed" : "badge-Pending"}">${d.is_available ? "Available" : "On Trip"}</span></td>
                <td>
                  <div style="display:flex;gap:6px;">
                    <button class="btn btn-outline btn-sm act-edit-drv" data-id="${d.id}">Edit</button>
                    <button class="btn btn-danger btn-sm act-del-drv" data-id="${d.id}">Delete</button>
                  </div>
                </td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;

  document.getElementById("adm-add-drv").onclick = () => openDriverModal(null, async () => {
    await loadAdminTabData("drivers");
    drawAdminShell(container, navigate, refreshBootstrap);
  });
  bodyEl.querySelectorAll(".act-edit-drv").forEach((btn) => {
    btn.onclick = () => {
      const d = adminState.drivers.find((x) => x.id === Number(btn.dataset.id));
      openDriverModal(d, async () => {
        await loadAdminTabData("drivers");
        drawAdminShell(container, navigate, refreshBootstrap);
      });
    };
  });
  bodyEl.querySelectorAll(".act-del-drv").forEach((btn) => {
    btn.onclick = async () => {
      if (!confirm("Delete this driver?")) return;
      await apiFetch(`/api/admin/drivers/${btn.dataset.id}`, { method: "DELETE" });
      await loadAdminTabData("drivers");
      drawAdminShell(container, navigate, refreshBootstrap);
      showToast("Driver deleted.", "success");
    };
  });
}

function openDriverModal(driver, onSaved) {
  const isEdit = Boolean(driver);
  openModal(`
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
      <h3>${isEdit ? "Edit Driver" : "Add Driver"}</h3>
      <button class="btn btn-outline btn-sm" id="m-close">Close</button>
    </div>
    <form id="m-drv-form" class="form-grid">
      <div class="form-group"><label>Driver Name</label><input id="d-name" class="input" required value="${escapeHtml(driver?.name || "")}" /></div>
      <div class="form-group"><label>Phone Number</label><input id="d-phone" class="input" required value="${escapeHtml(driver?.phone || "")}" /></div>
      <div class="form-group"><label>WhatsApp Number</label><input id="d-wa" class="input" required value="${escapeHtml(driver?.whatsapp_number || "")}" /></div>
      <div class="form-group"><label>License Number</label><input id="d-lic" class="input" required value="${escapeHtml(driver?.license_number || "")}" /></div>
      <div class="form-group"><label>Car Model</label><input id="d-car" class="input" required value="${escapeHtml(driver?.car_model || "")}" /></div>
      <div class="form-group"><label>Car Registration No.</label><input id="d-reg" class="input" required value="${escapeHtml(driver?.car_registration_number || "")}" /></div>
      <div class="form-group"><label>Experience (Years)</label><input id="d-exp" type="number" class="input" value="${driver?.experience_years ?? 5}" /></div>
      <div class="form-group"><label>Availability</label>
        <select id="d-avail">
          <option value="1" ${driver?.is_available !== 0 ? "selected" : ""}>Available</option>
          <option value="0" ${driver?.is_available === 0 ? "selected" : ""}>On Trip / Off Duty</option>
        </select>
      </div>
      <div class="form-group full" style="flex-direction:row;justify-content:flex-end;">
        <button type="submit" class="btn btn-primary">${isEdit ? "Update Driver" : "Add Driver"}</button>
      </div>
    </form>
  `);
  document.getElementById("m-close").onclick = closeModal;
  document.getElementById("m-drv-form").onsubmit = async (e) => {
    e.preventDefault();
    const payload = {
      name: document.getElementById("d-name").value.trim(),
      phone: document.getElementById("d-phone").value.trim(),
      whatsapp_number: document.getElementById("d-wa").value.trim(),
      license_number: document.getElementById("d-lic").value.trim(),
      car_model: document.getElementById("d-car").value.trim(),
      car_registration_number: document.getElementById("d-reg").value.trim(),
      experience_years: Number(document.getElementById("d-exp").value || 5),
      is_available: document.getElementById("d-avail").value === "1",
    };
    if (isEdit) await apiFetch(`/api/admin/drivers/${driver.id}`, { method: "PUT", body: payload });
    else await apiFetch("/api/admin/drivers", { method: "POST", body: payload });
    closeModal();
    showToast("Driver saved.", "success");
    await onSaved();
  };
}

function renderPricingTab(bodyEl, refreshBootstrap) {
  bodyEl.innerHTML = `
    <div class="panel">
      <h3 style="margin-bottom:6px;">Configurable Pricing & Service Details</h3>
      <p class="card-text">Changes here update live booking price estimates, emails, WhatsApp links, and contact details across the entire website.</p>
      <form id="adm-pricing-form" class="form-grid">
        ${adminState.pricing
          .map(
            (item) => `
          <div class="form-group">
            <label for="cfg-${escapeHtml(item.key)}">${escapeHtml(item.label)} ${item.unit ? `(${escapeHtml(item.unit)})` : ""}</label>
            <input id="cfg-${escapeHtml(item.key)}" data-key="${escapeHtml(item.key)}" class="input cfg-input" value="${escapeHtml(item.value)}" />
            <small style="color:#64748b;font-size:0.76rem;">${escapeHtml(item.description)}</small>
          </div>
        `
          )
          .join("")}
        <div class="form-group full" style="flex-direction:row;justify-content:flex-end;">
          <button type="submit" class="btn btn-primary btn-lg">Save Configuration</button>
        </div>
      </form>
    </div>
  `;

  document.getElementById("adm-pricing-form").onsubmit = async (e) => {
    e.preventDefault();
    const updates = {};
    bodyEl.querySelectorAll(".cfg-input").forEach((inp) => {
      updates[inp.dataset.key] = inp.value;
    });
    await apiFetch("/api/admin/pricing", { method: "PUT", body: { updates } });
    await refreshBootstrap();
    showToast("Pricing & company settings updated!", "success");
  };
}

function renderCustomersTab(bodyEl) {
  bodyEl.innerHTML = `
    <div class="panel">
      <h3 style="margin-bottom:16px;">Registered Customers</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Name</th><th>Email</th><th>Phone</th><th>Address</th><th>Bookings</th><th>Total Spend</th><th>Joined</th></tr></thead>
          <tbody>
            ${adminState.customers
              .map(
                (c) => `
              <tr>
                <td><strong>${escapeHtml(c.name)}</strong></td>
                <td>${escapeHtml(c.email)}</td>
                <td>${escapeHtml(c.phone)}</td>
                <td>${escapeHtml(c.address || "-")}</td>
                <td>${c.booking_count}</td>
                <td><strong>${currency(c.total_spent)}</strong></td>
                <td style="font-size:0.8rem;color:#64748b;">${escapeHtml(c.created_at.slice(0, 10))}</td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}

function renderMessagesTab(bodyEl, container, navigate, refreshBootstrap) {
  bodyEl.innerHTML = `
    <div class="panel">
      <h3 style="margin-bottom:16px;">Customer Contact Messages</h3>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Sender</th><th>Subject & Message</th><th>Status</th><th>Action</th></tr></thead>
          <tbody>
            ${adminState.messages
              .map(
                (m) => `
              <tr>
                <td>
                  <strong>${escapeHtml(m.name)}</strong>
                  <div style="font-size:0.78rem;color:#475569;">${escapeHtml(m.email)}</div>
                  <div style="font-size:0.78rem;color:#475569;">${escapeHtml(m.phone)}</div>
                </td>
                <td>
                  <strong>${escapeHtml(m.subject)}</strong>
                  <p style="margin:4px 0 0;color:#475569;font-size:0.84rem;">${escapeHtml(m.message)}</p>
                </td>
                <td><span class="badge badge-${escapeHtml(m.status)}">${escapeHtml(m.status)}</span></td>
                <td>
                  <button class="btn btn-outline btn-sm act-reply-msg" data-id="${m.id}">Mark Replied</button>
                </td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
  bodyEl.querySelectorAll(".act-reply-msg").forEach((btn) => {
    btn.onclick = async () => {
      await apiFetch(`/api/admin/messages/${btn.dataset.id}`, {
        method: "PUT",
        body: { status: "Replied", admin_reply: "Responded by admin" },
      });
      await loadAdminTabData("messages");
      drawAdminShell(container, navigate, refreshBootstrap);
      showToast("Message marked as replied.", "success");
    };
  });
}

function renderNotificationsTab(bodyEl) {
  bodyEl.innerHTML = `
    <div class="panel">
      <h3 style="margin-bottom:6px;">Email & WhatsApp Notifications Log</h3>
      <p class="card-text">Every booking confirmation, status update, driver alert, and password reset email/WhatsApp dispatch is recorded here.</p>
      <div class="table-wrap">
        <table>
          <thead><tr><th>Booking</th><th>Channel</th><th>Target</th><th>Recipient</th><th>Message Preview</th><th>Status / Link</th></tr></thead>
          <tbody>
            ${adminState.notifications
              .map(
                (n) => `
              <tr>
                <td><strong>${escapeHtml(n.booking_id)}</strong><div style="font-size:0.75rem;color:#64748b;">${escapeHtml(n.created_at)}</div></td>
                <td><span class="chip">${escapeHtml(n.channel.toUpperCase())}</span></td>
                <td>${escapeHtml(n.recipient_type)}</td>
                <td>${escapeHtml(n.recipient)}</td>
                <td style="max-width:340px;"><div style="white-space:pre-wrap;font-size:0.78rem;color:#334155;">${escapeHtml(n.body)}</div></td>
                <td>
                  <span class="badge badge-${n.status === "sent" ? "Confirmed" : "Pending"}">${escapeHtml(n.status)} (${escapeHtml(n.provider)})</span>
                  ${n.external_link ? `<div style="margin-top:6px;"><a href="${escapeHtml(n.external_link)}" target="_blank" rel="noopener noreferrer" class="btn btn-whatsapp btn-sm">Open WhatsApp</a></div>` : ""}
                </td>
              </tr>
            `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    </div>
  `;
}
