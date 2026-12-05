// Main application router, streamlined Home, Interactive Map Round-Trip Booking, Track, Contact, and Admin.

import { apiFetch, buildWaLink, closeModal, currency, escapeHtml, openModal, showToast, state, todayISO } from "./api.js";
import { renderAdminPage } from "./admin.js";

const INDIA_CITIES = [
  "Annavaram Satyanarayana Swamy Temple", "Maredumilli Forest & Waterfalls", "Kakinada Beach & Coringa",
  "Vijayawada (Kanaka Durga Temple)", "Visakhapatnam (Vizag)", "Araku Valley", "Tirupati (Tirumala Balaji)",
  "Hyderabad", "Srisailam Mallikarjuna Temple", "Bhadrachalam Temple", "Bengaluru", "Mysuru", "Ooty",
  "Chennai", "Pondicherry", "Goa", "Mumbai", "Pune", "Shirdi", "Puri Jagannath Temple",
  "Varanasi (Kashi)", "New Delhi", "Agra (Taj Mahal)", "Jaipur", "Manali", "Shimla"
];

const DESTINATIONS = [
  { name: "Tirupati (Tirumala Balaji)", tag: "Pilgrimage", desc: "Direct round-trip from Rajahmundry.", img: "/static/images/tour-temple.jpg" },
  { name: "Araku & Maredumilli Hills", tag: "Nature & Falls", desc: "Waterfalls, coffee valleys & ghat roads.", img: "/static/images/dest-manali.jpg" },
  { name: "Agra & Golden Triangle", tag: "All Over India", desc: "Taj Mahal, Delhi & Jaipur heritage drives.", img: "/static/images/dest-taj.jpg" },
  { name: "Goa & Coastal Highways", tag: "Beaches", desc: "Scenic coastal round-trips in Thar or SUV.", img: "/static/images/dest-goa.jpg" },
];

const PHONE_SVG = `
  <svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
    <path d="M22 16.92v3a2 2 0 0 1-2.18 2 19.79 19.79 0 0 1-8.63-3.07 19.5 19.5 0 0 1-6-6 19.79 19.79 0 0 1-3.07-8.67A2 2 0 0 1 4.11 2h3a2 2 0 0 1 2 1.72c.127.96.361 1.903.7 2.81a2 2 0 0 1-.45 2.11L8.09 9.91a16 16 0 0 0 6 6l1.27-1.27a2 2 0 0 1 2.11-.45c.907.339 1.85.573 2.81.7A2 2 0 0 1 22 16.92z"/>
  </svg>
`;

let mobileMenuOpen = false;

export function navigate(path) {
  if (window.location.pathname !== path) {
    window.history.pushState({}, "", path);
  }
  mobileMenuOpen = false;
  window.scrollTo({ top: 0, behavior: "smooth" });
  renderCurrentRoute();
}

async function refreshBootstrap() {
  const data = await apiFetch("/api/bootstrap");
  state.cars = data.cars || [];
  state.reviews = data.reviews || [];
  state.config = data.config || {};
  state.geo = data.geo || {};
  state.user = data.user || null;
  updateFloatingButtons();
  renderNavbar();
  renderFooter();
}

function updateFloatingButtons() {
  const waBtn = document.getElementById("floating-wa");
  const callBtn = document.getElementById("floating-call");
  const phone = state.config.company_phone || "+919390366266";
  const waNum = state.config.company_whatsapp || "+919390366266";
  if (waBtn) {
    waBtn.href = buildWaLink(waNum, `Hello ${state.config.company_name || "Surendra Car Travels"}, I want to book a Round-Trip car from Rajahmundry.`);
  }
  if (callBtn) {
    callBtn.href = `tel:${phone.replace(/\s+/g, "")}`;
  }
}

function renderNavbar() {
  const nav = document.getElementById("navbar");
  const curPath = window.location.pathname;
  const links = [
    ["/", "Home"],
    ["/cars", "Cars"],
    ["/book", "Book Now"],
    ["/track", "Track Booking"],
    ["/contact", "Contact"],
  ];

  const phoneClean = (state.config.company_phone || "+919390366266").replace(/\s+/g, "");
  const adminBtn =
    state.user && state.user.role === "admin"
      ? `<button class="btn btn-outline-light btn-sm nav-desktop-only" data-nav="/admin">Admin</button>`
      : "";

  nav.innerHTML = `
    <div class="container nav-inner">
      <a href="/" class="brand" data-nav="/">
        <span class="brand-icon">
          <svg viewBox="0 0 24 24" width="22" height="22" fill="none" stroke="currentColor" stroke-width="2.2">
            <path d="M5 17h14M6 17l1.5-5.5A2 2 0 0 1 9.4 10h5.2a2 2 0 0 1 1.9 1.5L18 17M7 17v2m10-2v2M4 13h16"/>
            <circle cx="8" cy="14" r="1"/><circle cx="16" cy="14" r="1"/>
          </svg>
        </span>
        <span>${escapeHtml(state.config.company_name || "Surendra Car Travels")}</span>
      </a>

      <nav class="nav-links" aria-label="Primary">
        ${links
          .map(
            ([href, label]) =>
              `<a href="${href}" class="nav-link ${curPath === href ? "active" : ""}" data-nav="${href}">${label}</a>`
          )
          .join("")}
      </nav>

      <div class="nav-actions">
        <a href="tel:${escapeHtml(phoneClean)}" class="btn btn-outline-light btn-sm nav-desktop-only" title="Call 9390366266">
          ${PHONE_SVG}
          <span>9390366266</span>
        </a>
        ${adminBtn}
        <button class="btn btn-primary btn-sm nav-desktop-only" data-nav="/book">Book Round-Trip</button>
        <button class="mobile-menu-btn" id="mobile-toggle" aria-label="Toggle Menu">☰</button>
      </div>
    </div>
    ${
      mobileMenuOpen
        ? `
      <div class="mobile-drawer">
        ${links.map(([href, label]) => `<a href="${href}" class="nav-link ${curPath === href ? "active" : ""}" data-nav="${href}">${label}</a>`).join("")}
        <a href="tel:${escapeHtml(phoneClean)}" class="nav-link" style="color:#38bdf8;font-weight:700;">📞 Call 9390366266</a>
        ${state.user && state.user.role === "admin" ? `<a href="/admin" class="nav-link" data-nav="/admin">Admin Dashboard</a>` : ""}
      </div>
    `
        : ""
    }
  `;

  nav.querySelectorAll("[data-nav]").forEach((el) => {
    el.onclick = (e) => {
      e.preventDefault();
      navigate(el.getAttribute("data-nav"));
    };
  });

  const toggle = document.getElementById("mobile-toggle");
  if (toggle) {
    toggle.onclick = () => {
      mobileMenuOpen = !mobileMenuOpen;
      renderNavbar();
    };
  }
}

function renderFooter() {
  const footer = document.getElementById("footer");
  const cfg = state.config;
  const phoneClean = (cfg.company_phone || "+919390366266").replace(/\s+/g, "");
  const waHref = buildWaLink(cfg.company_whatsapp || "+919390366266", "Hello Surendra Car Travels! I want to book a Round-Trip car.");
  footer.innerHTML = `
    <div class="container">
      <div class="footer-grid" style="grid-template-columns:1.4fr 1fr 1.2fr;">
        <div>
          <div class="brand" style="margin-bottom:12px;">
            <span class="brand-icon">S</span>
            <span>${escapeHtml(cfg.company_name || "Surendra Car Travels")}</span>
          </div>
          <p style="font-size:0.9rem;color:#94a3b8;max-width:340px;">
            Rajahmundry Round-Trip car rentals across All Over India — exact map kilometer fare with zero hidden fees.
          </p>
          <div style="display:flex;gap:10px;margin-top:14px;flex-wrap:wrap;">
            <a href="tel:${escapeHtml(phoneClean)}" class="btn btn-primary btn-sm">${PHONE_SVG} Call 9390366266</a>
            <a href="${waHref}" target="_blank" rel="noopener noreferrer" class="btn btn-whatsapp btn-sm">WhatsApp</a>
          </div>
        </div>

        <div>
          <h4>Quick Links</h4>
          <ul class="footer-links">
            <li><a href="/" data-nav="/">Home</a></li>
            <li><a href="/cars" data-nav="/cars">Cars &amp; Rates</a></li>
            <li><a href="/book" data-nav="/book">Book Round-Trip</a></li>
            <li><a href="/track" data-nav="/track">Track Booking</a></li>
            <li><a href="/contact" data-nav="/contact">Contact Us</a></li>
            <li><a href="/admin" data-nav="/admin">Admin Portal</a></li>
          </ul>
        </div>

        <div>
          <h4>Direct Contact</h4>
          <ul class="footer-links" style="color:#cbd5e1;">
            <li><strong>Phone / Call:</strong> <a href="tel:${escapeHtml(phoneClean)}">${escapeHtml(cfg.company_phone || "+91 93903 66266")}</a></li>
            <li><strong>WhatsApp:</strong> <a href="${waHref}" target="_blank" rel="noopener noreferrer">${escapeHtml(cfg.company_whatsapp || "+919390366266")}</a></li>
            <li><strong>Email:</strong> <a href="mailto:${escapeHtml(cfg.company_email || "surendra7997462@gmail.com")}">${escapeHtml(cfg.company_email || "surendra7997462@gmail.com")}</a></li>
            <li><strong>Pickup Zone:</strong> Rajahmundry &amp; Nearby Areas</li>
          </ul>
        </div>
      </div>

      <div class="footer-bottom">
        <span>&copy; ${new Date().getFullYear()} ${escapeHtml(cfg.company_name || "Surendra Car Travels")}.</span>
        <span>Rajahmundry Pickup &bull; Round-Trip All Over India</span>
      </div>
    </div>
  `;
  footer.querySelectorAll("[data-nav]").forEach((el) => {
    el.onclick = (e) => {
      e.preventDefault();
      navigate(el.getAttribute("data-nav"));
    };
  });
}

// -------------------- Reusable Car Card --------------------
function renderCarCard(c) {
  return `
    <article class="card">
      <div class="card-img-wrap">
        <img src="${escapeHtml(c.image_url)}" alt="${escapeHtml(c.name)}" loading="lazy" />
        <span class="card-price-pill">${currency(c.per_km_rate)}/km</span>
      </div>
      <div class="card-body" style="padding:16px 18px;">
        <h3 class="card-title" style="margin-bottom:4px;">${escapeHtml(c.name)}</h3>
        <div class="card-meta" style="margin-bottom:12px;">
          <span>👥 ${c.seating_capacity} Seats</span>
          <span>❄ AC</span>
        </div>
        <div class="card-footer" style="margin-top:auto;padding-top:12px;">
          <strong style="font-size:1.12rem;color:var(--primary-dark);">${currency(c.per_km_rate)} / km</strong>
          <button class="btn btn-primary btn-sm btn-book-car" data-car-id="${c.id}">Book Now</button>
        </div>
      </div>
    </article>
  `;
}

function bindCardBookButtons(rootEl) {
  rootEl.querySelectorAll(".btn-book-car").forEach((btn) => {
    btn.onclick = () => {
      const car = state.cars.find((c) => c.id === Number(btn.dataset.carId));
      if (!car) return;
      state.bookingDraft = { car_type: car.category, car_id: car.id };
      navigate("/book");
    };
  });
}

// -------------------- 1. Home Page (Clean, Focused, High-Impact) --------------------
function renderHomePage(main) {
  const cfg = state.config;
  const phoneClean = (cfg.company_phone || "+919390366266").replace(/\s+/g, "");
  const waHref = buildWaLink(cfg.company_whatsapp || "+919390366266", "Hello Surendra Car Travels! I want to book a Round-Trip car from Rajahmundry.");

  main.innerHTML = `
    <section class="hero">
      <div class="hero-bg" style="background-image:url('/static/images/hero-godavari-bridge.jpg');"></div>
      <div class="hero-overlay"></div>
      <div class="container hero-grid">
        <div>
          <h1>Surendra <span>Car Travels</span>.</h1>
          <p class="hero-sub">
            Pickup near Rajahmundry &bull; All Over India &bull; Min 250 km/day + ₹300 Driver Fare (Tolls &amp; Parking extra).
          </p>
          <div class="hero-ctas" style="align-items:center;margin-bottom:0;">
            <button class="btn btn-primary btn-lg" id="hero-book-btn">Book on Map</button>
            <a href="tel:${escapeHtml(phoneClean)}" class="call-logo-badge">
              <span class="call-logo-icon">${PHONE_SVG}</span>
              <span>
                <small style="display:block;font-size:0.72rem;color:#7dd3fc;line-height:1;">Call 24/7</small>
                <strong style="font-size:1.05rem;">9390366266</strong>
              </span>
            </a>
            <a href="${waHref}" target="_blank" rel="noopener noreferrer" class="btn btn-whatsapp btn-lg">WhatsApp</a>
          </div>
        </div>

        <div class="quick-book-card">
          <h3>Check Map Fare</h3>
          <p>Pickup near Rajahmundry &rarr; Drop anywhere in India</p>
          <form id="quick-book-form" class="form-grid" style="grid-template-columns:1fr;">
            <div class="form-group">
              <label for="qb-pickup">Pickup (Rajahmundry)</label>
              <input id="qb-pickup" list="rjy-pickups-list" class="input" required value="Rajahmundry City Center (Main Road)" />
            </div>
            <div class="form-group">
              <label for="qb-dest">Destination</label>
              <input id="qb-dest" list="india-cities-list" class="input" required placeholder="Enter destination" value="Annavaram Satyanarayana Swamy Temple" />
            </div>
            <datalist id="rjy-pickups-list">
              ${(state.geo.pickups || []).map((p) => `<option value="${escapeHtml(p.name)}"></option>`).join("")}
            </datalist>
            <datalist id="india-cities-list">
              ${(state.geo.destinations || []).map((d) => `<option value="${escapeHtml(d.name)}"></option>`).join("")}
              ${INDIA_CITIES.map((c) => `<option value="${escapeHtml(c)}"></option>`).join("")}
            </datalist>
            <div style="display:grid;grid-template-columns:1fr 1fr;gap:12px;">
              <div class="form-group">
                <label for="qb-date">Pickup Date</label>
                <input id="qb-date" type="date" class="input" required min="${todayISO()}" value="${todayISO()}" />
              </div>
              <div class="form-group">
                <label for="qb-car">Car</label>
                <select id="qb-car">
                  ${state.cars.map((c) => `<option value="${escapeHtml(c.category)}" data-car-id="${c.id}">${escapeHtml(c.name)} (${currency(c.per_km_rate)}/km)</option>`).join("")}
                </select>
              </div>
            </div>
            <button type="submit" class="btn btn-primary btn-lg" style="width:100%;margin-top:4px;">Calculate Exact Fare &rarr;</button>
          </form>
        </div>
      </div>
    </section>

    <!-- Fleet & Rates -->
    <section class="section bg-fleet-grid" style="padding:52px 0;">
      <div class="container">
        <div class="section-header" style="margin-bottom:24px;">
          <div>
            <h2 class="section-title">Our Cars &amp; Rates</h2>
            <p class="section-desc">Min 250 km/day &bull; ₹300/day Driver Fare &bull; Tollgates &amp; Parking excluded.</p>
          </div>
        </div>
        <div class="grid-3">
          ${state.cars.map(renderCarCard).join("")}
        </div>
      </div>
    </section>

    <!-- Customer Reviews & Add Review Option -->
    <section class="section bg-reviews-glow" style="padding:52px 0;">
      <div class="container">
        <div class="section-header" style="margin-bottom:24px;">
          <div>
            <h2 class="section-title">Customer Reviews</h2>
          </div>
          <button class="btn btn-primary" id="open-review-modal-btn">&#9997; Write a Review</button>
        </div>
        <div class="grid-4" id="home-reviews-grid">
          ${state.reviews
            .slice(0, 4)
            .map(
              (r) => `
            <div class="panel" style="display:flex;flex-direction:column;padding:20px;">
              <div style="color:#f59e0b;font-weight:700;margin-bottom:8px;">${"★".repeat(Math.round(r.rating || 5))}${"☆".repeat(5 - Math.round(r.rating || 5))}</div>
              <p class="card-text" style="font-size:0.88rem;margin-bottom:12px;">"${escapeHtml(r.comment)}"</p>
              <div style="margin-top:auto;padding-top:10px;border-top:1px solid var(--border);">
                <strong style="display:block;font-size:0.9rem;">${escapeHtml(r.customer_name)}</strong>
                <small style="color:#64748b;">${escapeHtml(r.location)}</small>
              </div>
            </div>
          `
            )
            .join("")}
        </div>
      </div>
    </section>
  `;

  document.getElementById("hero-book-btn").onclick = () => navigate("/book");
  document.getElementById("open-review-modal-btn").onclick = () => {
    openModal(`
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <h3>Share Your Trip Review</h3>
        <button class="btn btn-outline btn-sm" id="rev-close">Close</button>
      </div>
      <div id="rev-err" class="alert alert-error hidden"></div>
      <form id="rev-form" class="form-grid">
        <div class="form-group">
          <label for="rev-name">Your Name *</label>
          <input id="rev-name" class="input" required placeholder="e.g., Srinivas Rao" />
        </div>
        <div class="form-group">
          <label for="rev-loc">City / Area *</label>
          <input id="rev-loc" class="input" required value="Rajahmundry" />
        </div>
        <div class="form-group">
          <label for="rev-rating">Rating *</label>
          <select id="rev-rating">
            <option value="5">5 ★ — Excellent</option>
            <option value="4">4 ★ — Very Good</option>
            <option value="3">3 ★ — Good</option>
            <option value="2">2 ★ — Fair</option>
            <option value="1">1 ★ — Poor</option>
          </select>
        </div>
        <div class="form-group">
          <label for="rev-trip">Car / Trip</label>
          <input id="rev-trip" class="input" placeholder="e.g., White Ertiga — Tirupati" />
        </div>
        <div class="form-group full">
          <label for="rev-comment">Your Review *</label>
          <textarea id="rev-comment" rows="3" required placeholder="Share how your ride and driver experience was..."></textarea>
        </div>
        <div class="form-group full" style="flex-direction:row;justify-content:flex-end;gap:10px;">
          <button type="submit" class="btn btn-primary btn-lg">Submit Review</button>
        </div>
      </form>
    `);
    document.getElementById("rev-close").onclick = closeModal;
    document.getElementById("rev-form").onsubmit = async (ev) => {
      ev.preventDefault();
      const errEl = document.getElementById("rev-err");
      errEl.classList.add("hidden");
      try {
        const res = await apiFetch("/api/reviews", {
          method: "POST",
          body: {
            customer_name: document.getElementById("rev-name").value.trim(),
            location: document.getElementById("rev-loc").value.trim(),
            rating: Number(document.getElementById("rev-rating").value),
            trip_name: document.getElementById("rev-trip").value.trim() || "Round-Trip Car Ride",
            comment: document.getElementById("rev-comment").value.trim(),
          },
        });
        state.reviews = [res.review, ...state.reviews];
        closeModal();
        showToast("Thank you! Your review has been added.", "success");
        renderHomePage(main);
      } catch (err) {
        errEl.textContent = err.message;
        errEl.classList.remove("hidden");
      }
    };
  };

  document.getElementById("quick-book-form").onsubmit = (e) => {
    e.preventDefault();
    const sel = document.getElementById("qb-car");
    const opt = sel.options[sel.selectedIndex];
    state.bookingDraft = {
      pickup_location: document.getElementById("qb-pickup").value.trim(),
      destination: document.getElementById("qb-dest").value.trim(),
      pickup_date: document.getElementById("qb-date").value,
      car_type: sel.value,
      car_id: opt?.dataset?.carId ? Number(opt.dataset.carId) : "",
    };
    navigate("/book");
  };

  bindCardBookButtons(main);
}

// -------------------- 2. Cars Fleet Page --------------------
let carCatFilter = "All";

function renderCarsPage(main) {
  const categories = ["All", ...new Set(state.cars.map((c) => c.category))];
  const filtered = state.cars.filter((c) => carCatFilter === "All" || c.category === carCatFilter);

  main.innerHTML = `
    <section class="section bg-fleet-grid" style="padding:44px 0 70px;">
      <div class="container">
        <div class="section-header">
          <div>
            <span class="section-kicker">Our Fleet</span>
            <h1 class="section-title">Available Cars &amp; Round-Trip Rates</h1>
            <p class="section-desc">Pickup near Rajahmundry &bull; Exact round-trip fare calculated on map kilometers.</p>
          </div>
        </div>
        <div class="filter-bar">
          <div class="filter-pills">
            ${categories.map((cat) => `<button class="filter-pill ${carCatFilter === cat ? "active" : ""}" data-ccat="${escapeHtml(cat)}">${escapeHtml(cat)}</button>`).join("")}
          </div>
        </div>
        <div class="grid-3">
          ${filtered.map(renderCarCard).join("")}
        </div>
      </div>
    </section>
  `;

  main.querySelectorAll("[data-ccat]").forEach((btn) => {
    btn.onclick = () => {
      carCatFilter = btn.dataset.ccat;
      renderCarsPage(main);
    };
  });
  bindCardBookButtons(main);
}

// -------------------- 3. Round-Trip Car Booking System (Map + Exact Km Fare, Clean Form) --------------------
function renderBookPage(main) {
  const draft = state.bookingDraft || {};
  const selectedCar =
    state.cars.find((c) => c.id === Number(draft.car_id)) ||
    state.cars.find((c) => c.category === draft.car_type) ||
    state.cars[0];

  const pickups = state.geo.pickups || [];
  const destinations = state.geo.destinations || [];
  const defaultPickup = draft.pickup_location || "Rajahmundry City Center (Main Road)";
  const defaultDest = draft.destination || "Annavaram Satyanarayana Swamy Temple";

  main.innerHTML = `
    <section class="section" style="padding:36px 0 70px;">
      <div class="container">
        <div class="section-header" style="margin-bottom:20px;">
          <div>
            <span class="section-kicker">Round-Trip Only &bull; Pickup Near Rajahmundry</span>
            <h1 class="section-title">Book Your Round-Trip Car</h1>
            <p class="section-desc">Pick your Rajahmundry pickup and destination on the map to get the exact round-trip kilometer fare.</p>
          </div>
        </div>

        <div class="booking-layout">
          <div class="panel">
            <!-- Interactive Map Widget -->
            <div class="map-card">
              <div class="map-toolbar">
                <div style="font-size:0.86rem;font-weight:700;">Interactive Map (Rajahmundry Pickup Zone)</div>
                <div class="map-mode-btns">
                  <button type="button" class="map-mode-btn active" id="mode-pickup-btn">📍 Click Map: Set Pickup</button>
                  <button type="button" class="map-mode-btn" id="mode-dest-btn">🏁 Click Map: Set Destination</button>
                </div>
              </div>
              <div id="route-map"></div>
              <div class="map-summary-bar">
                <span id="map-route-text">Calculating map distance from Rajahmundry...</span>
                <strong id="map-km-badge">-- km</strong>
              </div>
            </div>

            <div id="bk-error" class="alert alert-error hidden"></div>
            <form id="booking-form" class="form-grid">
              <div class="form-group">
                <label for="bk-pickup">Pickup Location (Only Near Rajahmundry) *</label>
                <input id="bk-pickup" list="bk-rjy-pickups" class="input" required placeholder="Rajahmundry, Airport, Kovvur, Kadiyam..." value="${escapeHtml(defaultPickup)}" />
              </div>
              <div class="form-group">
                <label for="bk-dest">Destination (All Over India) *</label>
                <input id="bk-dest" list="bk-india-dests" class="input" required placeholder="Any city or place in India" value="${escapeHtml(defaultDest)}" />
              </div>
              <datalist id="bk-rjy-pickups">
                ${pickups.map((p) => `<option value="${escapeHtml(p.name)}"></option>`).join("")}
              </datalist>
              <datalist id="bk-india-dests">
                ${destinations.map((d) => `<option value="${escapeHtml(d.name)}"></option>`).join("")}
                ${INDIA_CITIES.map((c) => `<option value="${escapeHtml(c)}"></option>`).join("")}
              </datalist>

              <div class="form-group">
                <label for="bk-date">Pickup Date *</label>
                <input id="bk-date" type="date" class="input" required min="${todayISO()}" value="${escapeHtml(draft.pickup_date || todayISO())}" />
              </div>
              <div class="form-group">
                <label for="bk-time">Pickup Time *</label>
                <input id="bk-time" type="time" class="input" required value="${escapeHtml(draft.pickup_time || "09:00")}" />
              </div>

              <div class="form-group">
                <label for="bk-car">Select Car &amp; Rate *</label>
                <select id="bk-car" required>
                  ${state.cars
                    .map(
                      (c) =>
                        `<option value="${c.id}" data-cat="${escapeHtml(c.category)}" data-seats="${c.seating_capacity}" ${selectedCar?.id === c.id ? "selected" : ""}>${escapeHtml(c.name)} (${c.seating_capacity} Seats — ${currency(c.per_km_rate)}/km)</option>`
                    )
                    .join("")}
                </select>
              </div>
              <div class="form-group">
                <label for="bk-pax">Number of Passengers *</label>
                <input id="bk-pax" type="number" min="1" max="20" class="input" required value="${draft.passengers || 2}" />
              </div>

              <div class="form-group">
                <label for="bk-dist">One-Way Map Distance (km)</label>
                <input id="bk-dist" type="number" step="0.1" class="input" readonly value="84" style="background:#f1f5f9;font-weight:700;" />
              </div>
              <div class="form-group">
                <label for="bk-days">Trip Days (Min 250 km / day) *</label>
                <input id="bk-days" type="number" min="1" max="30" class="input" required value="1" />
              </div>

              <div class="form-group">
                <label for="bk-name">Your Full Name *</label>
                <input id="bk-name" class="input" required placeholder="Enter your name" />
              </div>
              <div class="form-group">
                <label for="bk-phone">Phone / WhatsApp Number *</label>
                <input id="bk-phone" type="tel" class="input" required placeholder="+91 98765 43210" />
              </div>

              <div class="form-group full">
                <button type="submit" id="bk-submit-btn" class="btn btn-primary btn-lg" style="width:100%;">Review Booking Summary &amp; Confirm &rarr;</button>
              </div>
            </form>
          </div>

          <aside class="price-box">
            <span class="section-kicker" style="color:#38bdf8;">Round-Trip Map Fare</span>
            <h3 style="font-size:1.3rem;margin-bottom:14px;">Exact Fare Breakdown</h3>
            <div id="price-breakdown-rows">
              <div class="price-line"><span>Calculating map route...</span><span>--</span></div>
            </div>
            <div class="price-total">
              <span>Exact Round-Trip Fare</span>
              <strong id="price-total-val">--</strong>
            </div>
            <p style="font-size:0.8rem;color:#94a3b8;margin-top:12px;">
              Minimum 250 km/day charge + ₹300/day Driver Fare.<br/>
              <strong style="color:#fbbf24;">Excluded:</strong> Tollgates &amp; Parking charges (payable extra as per actuals).
            </p>
          </aside>
        </div>
      </div>
    </section>
  `;

  const elPickup = document.getElementById("bk-pickup");
  const elDest = document.getElementById("bk-dest");
  const elDate = document.getElementById("bk-date");
  const elTime = document.getElementById("bk-time");
  const elDist = document.getElementById("bk-dist");
  const elDays = document.getElementById("bk-days");
  const elCar = document.getElementById("bk-car");
  const elPax = document.getElementById("bk-pax");
  const errBox = document.getElementById("bk-error");
  const submitBtn = document.getElementById("bk-submit-btn");

  let latestEstimate = null;
  let routeCoords = { pickup_lat: null, pickup_lng: null, dest_lat: null, dest_lng: null };
  let pickupValid = true;
  let mapClickMode = "pickup";

  let map = null;
  let pickupMarker = null;
  let destMarker = null;
  let routeLine = null;
  const rjyCenter = state.geo.rajahmundry_center || { lat: 17.0005, lng: 81.8040 };
  const maxKm = state.geo.max_pickup_km || 65;

  if (window.L && document.getElementById("route-map")) {
    map = window.L.map("route-map").setView([rjyCenter.lat, rjyCenter.lng], 9);
    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap",
      maxZoom: 18,
    }).addTo(map);

    window.L.circle([rjyCenter.lat, rjyCenter.lng], {
      radius: maxKm * 1000,
      color: "#2563eb",
      weight: 2,
      dashArray: "6 6",
      fillColor: "#3b82f6",
      fillOpacity: 0.08,
    })
      .addTo(map)
      .bindPopup(`Rajahmundry Pickup Zone (${maxKm} km radius)`);

    map.on("click", (ev) => {
      const { lat, lng } = ev.latlng;
      if (mapClickMode === "pickup") {
        routeCoords.pickup_lat = lat;
        routeCoords.pickup_lng = lng;
        elPickup.value = `Rajahmundry Area (${lat.toFixed(4)}, ${lng.toFixed(4)})`;
      } else {
        routeCoords.dest_lat = lat;
        routeCoords.dest_lng = lng;
        elDest.value = `Map Pin (${lat.toFixed(4)}, ${lng.toFixed(4)})`;
      }
      refreshMapRouteAndFare();
    });
  }

  document.getElementById("mode-pickup-btn").onclick = (e) => {
    mapClickMode = "pickup";
    e.target.classList.add("active");
    document.getElementById("mode-dest-btn").classList.remove("active");
  };
  document.getElementById("mode-dest-btn").onclick = (e) => {
    mapClickMode = "dest";
    e.target.classList.add("active");
    document.getElementById("mode-pickup-btn").classList.remove("active");
  };

  function drawRouteOnMap(routeData) {
    if (!map || !window.L) return;
    const pLatLng = [routeData.pickup.lat, routeData.pickup.lng];
    const dLatLng = [routeData.destination.lat, routeData.destination.lng];

    if (pickupMarker) map.removeLayer(pickupMarker);
    if (destMarker) map.removeLayer(destMarker);
    if (routeLine) map.removeLayer(routeLine);

    pickupMarker = window.L.marker(pLatLng).addTo(map).bindPopup(`<strong>Pickup:</strong> ${escapeHtml(routeData.pickup.label)}`).openPopup();
    destMarker = window.L.marker(dLatLng).addTo(map).bindPopup(`<strong>Destination:</strong> ${escapeHtml(routeData.destination.label)}`);

    const polyPts = routeData.polyline && routeData.polyline.length >= 2 ? routeData.polyline : [pLatLng, dLatLng];
    routeLine = window.L.polyline(polyPts, { color: "#1d4ed8", weight: 4, opacity: 0.85 }).addTo(map);
    map.fitBounds(routeLine.getBounds(), { padding: [36, 36] });
  }

  async function refreshMapRouteAndFare() {
    errBox.classList.add("hidden");
    try {
      const routeData = await apiFetch("/api/route-distance", {
        method: "POST",
        body: {
          pickup_location: elPickup.value.trim(),
          destination: elDest.value.trim(),
          pickup_lat: routeCoords.pickup_lat,
          pickup_lng: routeCoords.pickup_lng,
          dest_lat: routeCoords.dest_lat,
          dest_lng: routeCoords.dest_lng,
        },
      });
      pickupValid = true;
      submitBtn.disabled = false;
      elDist.value = routeData.distance_km;
      document.getElementById("map-route-text").textContent = `${routeData.pickup.label} ↔ ${routeData.destination.label} (~${routeData.duration_minutes} mins one-way)`;
      document.getElementById("map-km-badge").textContent = `${routeData.distance_km} km × 2 = ${(routeData.distance_km * 2).toFixed(1)} km Round-Trip`;
      drawRouteOnMap(routeData);
      await updateEstimate();
    } catch (err) {
      pickupValid = false;
      submitBtn.disabled = true;
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
      document.getElementById("map-route-text").textContent = err.message;
      document.getElementById("map-km-badge").textContent = "Invalid Pickup";
    }
  }

  async function updateEstimate() {
    const carId = Number(elCar.value);
    const car = state.cars.find((c) => c.id === carId);
    const daysVal = Math.max(1, Number(elDays.value || 1));
    const payload = {
      car_id: carId,
      car_type: car?.category || "Sedan",
      trip_type: "Round-Trip",
      distance_km: Number(elDist.value || 20),
      days: daysVal,
      pickup_date: elDate.value,
      pickup_time: elTime.value,
    };
    try {
      const res = await apiFetch("/api/estimate-price", { method: "POST", body: payload });
      latestEstimate = res.estimate;
      const e = latestEstimate;
      document.getElementById("price-breakdown-rows").innerHTML = `
        <div class="price-line"><span>One-Way Map Distance</span><span>${e.distance_km} km</span></div>
        <div class="price-line"><span>Actual Round-Trip (×2)</span><span>${e.actual_round_trip_km} km</span></div>
        <div class="price-line"><span>Minimum Charge (${e.min_km_per_day} km × ${e.days} day${e.days > 1 ? "s" : ""})</span><span>${e.min_km} km</span></div>
        <div class="price-line" style="color:#38bdf8;font-weight:700;"><span>Billable Km ${e.min_km_applied ? "(Min 250/day applied)" : "(Actual km)"}</span><span>${e.billable_km} km</span></div>
        <div class="price-line"><span>Car Rate (${escapeHtml(car?.name || "")})</span><span>${currency(e.per_km_rate)} / km</span></div>
        <div class="price-line"><span>Distance Fare (${e.billable_km} km × ${currency(e.per_km_rate)})</span><span>${currency(e.distance_amount)}</span></div>
        <div class="price-line"><span>Driver Fare (₹300 × ${e.days} day${e.days > 1 ? "s" : ""})</span><span>${currency(e.driver_fare ?? e.extra_charges ?? 300)}</span></div>
        ${e.tax_amount > 0 ? `<div class="price-line"><span>Taxes (${e.tax_percent}%)</span><span>${currency(e.tax_amount)}</span></div>` : ""}
        <div class="price-line" style="color:#fbbf24;font-size:0.82rem;border-bottom:none;"><span>Tollgates &amp; Parking</span><span>Excluded (Actuals)</span></div>
      `;
      document.getElementById("price-total-val").textContent = currency(e.estimated_price);
    } catch (_) {}
  }

  let routeTimer = null;
  const scheduleRouteRefresh = () => {
    clearTimeout(routeTimer);
    routeTimer = setTimeout(refreshMapRouteAndFare, 450);
  };

  elPickup.addEventListener("input", () => {
    routeCoords.pickup_lat = null;
    routeCoords.pickup_lng = null;
    scheduleRouteRefresh();
  });
  elPickup.addEventListener("change", refreshMapRouteAndFare);
  elDest.addEventListener("input", () => {
    routeCoords.dest_lat = null;
    routeCoords.dest_lng = null;
    scheduleRouteRefresh();
  });
  elDest.addEventListener("change", refreshMapRouteAndFare);
  [elDate, elTime, elCar, elDays].forEach((inp) => inp.addEventListener("change", updateEstimate));
  elDays.addEventListener("input", updateEstimate);

  refreshMapRouteAndFare();

  document.getElementById("booking-form").onsubmit = async (e) => {
    e.preventDefault();
    errBox.classList.add("hidden");
    if (!pickupValid) {
      errBox.textContent = "Pickup is only available near Rajahmundry. Please select a valid Rajahmundry pickup location.";
      errBox.classList.remove("hidden");
      return;
    }

    const carId = Number(elCar.value);
    const car = state.cars.find((c) => c.id === carId);
    const pax = Number(elPax.value || 1);
    if (car && pax > car.seating_capacity) {
      errBox.textContent = `${car.name} has a maximum seating capacity of ${car.seating_capacity} passengers. Please choose a larger car.`;
      errBox.classList.remove("hidden");
      return;
    }

    const payload = {
      trip_type: "Round-Trip",
      pickup_location: elPickup.value.trim(),
      destination: elDest.value.trim(),
      pickup_lat: routeCoords.pickup_lat,
      pickup_lng: routeCoords.pickup_lng,
      dest_lat: routeCoords.dest_lat,
      dest_lng: routeCoords.dest_lng,
      pickup_date: elDate.value,
      pickup_time: elTime.value,
      distance_km: Number(elDist.value || 20),
      days: Math.max(1, Number(elDays.value || 1)),
      passengers: pax,
      car_id: carId,
      car_type: car?.category || "Sedan",
      customer_name: document.getElementById("bk-name").value.trim(),
      customer_phone: document.getElementById("bk-phone").value.trim(),
    };

    await updateEstimate();
    const estTotal = latestEstimate ? latestEstimate.estimated_price : 0;

    openModal(`
      <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:14px;">
        <h3>Confirm Round-Trip Booking</h3>
        <button class="btn btn-outline btn-sm" id="sum-close">Edit</button>
      </div>
      <div class="alert alert-info" style="font-size:0.9rem;">
        <div style="display:grid;grid-template-columns:1fr 1fr;gap:8px;">
          <div><strong>Name:</strong><br/>${escapeHtml(payload.customer_name)}</div>
          <div><strong>Phone:</strong><br/>${escapeHtml(payload.customer_phone)}</div>
          <div><strong>Pickup (Rajahmundry):</strong><br/>${escapeHtml(payload.pickup_location)}</div>
          <div><strong>Destination:</strong><br/>${escapeHtml(payload.destination)}</div>
          <div><strong>Round-Trip Distance:</strong><br/>${latestEstimate?.billable_km || payload.distance_km * 2} km (${currency(car?.per_km_rate || 15)}/km)</div>
          <div><strong>Date &amp; Time:</strong><br/>${escapeHtml(payload.pickup_date)} at ${escapeHtml(payload.pickup_time)}</div>
          <div><strong>Vehicle:</strong><br/>${escapeHtml(car?.name || payload.car_type)} (${payload.passengers} pax)</div>
          <div><strong>Driver Fare:</strong><br/>${currency(latestEstimate?.driver_fare ?? 300)}</div>
        </div>
        <div style="margin-top:8px;color:#92400e;font-weight:600;font-size:0.84rem;">
          Note: Tollgates &amp; Parking charges are excluded (payable extra as per actuals).
        </div>
      </div>
      <div style="display:flex;justify-content:space-between;align-items:center;padding:12px 0;border-top:1px solid var(--border);border-bottom:1px solid var(--border);margin-bottom:16px;">
        <strong>Exact Round-Trip Fare</strong>
        <strong style="font-size:1.5rem;color:var(--primary-dark);">${currency(estTotal)}</strong>
      </div>
      <div style="display:flex;justify-content:flex-end;gap:10px;">
        <button class="btn btn-outline" id="sum-cancel">Back</button>
        <button class="btn btn-primary btn-lg" id="sum-confirm">Confirm Booking Now</button>
      </div>
    `);

    document.getElementById("sum-close").onclick = closeModal;
    document.getElementById("sum-cancel").onclick = closeModal;
    document.getElementById("sum-confirm").onclick = async () => {
      const btn = document.getElementById("sum-confirm");
      btn.disabled = true;
      btn.textContent = "Confirming...";
      try {
        const res = await apiFetch("/api/bookings", { method: "POST", body: payload });
        state.lastBookingContact = payload.customer_phone;
        state.bookingDraft = null;
        closeModal();
        showToast(`Booking ${res.booking.booking_id} confirmed!`, "success");
        navigate(`/booking/${encodeURIComponent(res.booking.booking_id)}`);
      } catch (err) {
        closeModal();
        errBox.textContent = err.message;
        errBox.classList.remove("hidden");
      }
    };
  };
}

// -------------------- 4. Booking Details & Tracking Page --------------------
async function renderBookingDetailsPage(main, bookingId = "") {
  if (!bookingId) {
    main.innerHTML = `
      <section class="section" style="padding:54px 0 80px;">
        <div class="container" style="max-width:540px;">
          <div class="panel">
            <span class="section-kicker">Booking Tracker</span>
            <h1 style="margin-bottom:8px;">Track Your Booking</h1>
            <p class="card-text">Enter your Booking ID and Phone Number to check status and assigned driver details.</p>
            <form id="track-form" class="form-grid" style="grid-template-columns:1fr;">
              <div class="form-group">
                <label for="trk-id">Booking ID</label>
                <input id="trk-id" class="input" required placeholder="e.g., VD-20261130-1001" />
              </div>
              <div class="form-group">
                <label for="trk-contact">Phone Number</label>
                <input id="trk-contact" class="input" required placeholder="e.g., 9840112233" />
              </div>
              <button type="submit" class="btn btn-primary btn-lg">Track Booking</button>
            </form>
            <div class="alert alert-info" style="margin-top:16px;margin-bottom:0;font-size:0.83rem;">
              <strong>Sample Confirmed Booking:</strong> ID <code>VD-20261130-1001</code> &nbsp;|&nbsp; Phone <code>9840112233</code>
            </div>
          </div>
        </div>
      </section>
    `;
    document.getElementById("track-form").onsubmit = (e) => {
      e.preventDefault();
      state.lastBookingContact = document.getElementById("trk-contact").value.trim();
      navigate(`/booking/${encodeURIComponent(document.getElementById("trk-id").value.trim())}`);
    };
    return;
  }

  main.innerHTML = `<section class="section"><div class="container"><div class="panel">Loading booking ${escapeHtml(bookingId)}...</div></div></section>`;
  try {
    const q = state.lastBookingContact ? `?contact=${encodeURIComponent(state.lastBookingContact)}` : "";
    const res = await apiFetch(`/api/bookings/${encodeURIComponent(bookingId)}${q}`);
    const b = res.booking;

    const waConfirmMsg =
      `Your car booking request has been received!\n\n` +
      `Booking ID: ${b.booking_id}\n` +
      `Pickup: ${b.pickup_location}\n` +
      `Destination: ${b.destination}\n` +
      `Date: ${b.pickup_date}\n` +
      `Time: ${b.pickup_time}\n` +
      `Estimated Price: ${currency(b.estimated_price)}\n\n` +
      `We will contact you shortly to confirm your booking.`;
    const waSupportLink = buildWaLink(state.config.company_whatsapp || "+919390366266", waConfirmMsg);

    let driverHtml = "";
    if (b.driver && (b.status === "Confirmed" || b.status === "Completed")) {
      const d = b.driver;
      const initials = d.name.split(" ").map((p) => p[0]).join("").slice(0, 2).toUpperCase();
      driverHtml = `
        <div class="driver-card" style="margin-top:20px;">
          <div class="driver-avatar">${escapeHtml(initials)}</div>
          <div style="flex:1;min-width:220px;">
            <span class="chip" style="margin-bottom:6px;">Assigned Chauffeur</span>
            <h3 style="margin-bottom:4px;">${escapeHtml(d.name)} <small style="color:#f59e0b;">★ ${d.rating}</small></h3>
            <div style="font-size:0.9rem;color:#334155;">
              <strong>Phone:</strong> ${escapeHtml(d.phone)} &nbsp;|&nbsp; <strong>Car:</strong> ${escapeHtml(d.car_model)}<br/>
              <strong>Reg. No:</strong> <code>${escapeHtml(d.car_registration_number)}</code><br/>
              <strong>Pickup:</strong> ${escapeHtml(b.pickup_location)} on ${escapeHtml(b.pickup_date)} at ${escapeHtml(b.pickup_time)}
            </div>
          </div>
          <div style="display:flex;gap:10px;flex-wrap:wrap;">
            <a href="tel:${escapeHtml(d.phone)}" class="btn btn-primary">📞 Call Driver</a>
            <a href="${escapeHtml(d.whatsapp_link)}" target="_blank" rel="noopener noreferrer" class="btn btn-whatsapp">💬 WhatsApp Driver</a>
          </div>
        </div>
      `;
    } else {
      driverHtml = `
        <div class="alert alert-info" style="margin-top:20px;margin-bottom:0;">
          <strong>Driver Assignment Status:</strong> ${
            b.status === "Cancelled"
              ? "This booking has been cancelled."
              : "A verified chauffeur will be assigned once your booking is confirmed."
          }
        </div>
      `;
    }

    main.innerHTML = `
      <section class="section" style="padding:44px 0 70px;">
        <div class="container" style="max-width:920px;">
          <div class="panel">
            <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:14px;padding-bottom:18px;border-bottom:1px solid var(--border);">
              <div>
                <span class="section-kicker">Round-Trip Booking</span>
                <h1 style="font-size:1.7rem;">Booking ID: ${escapeHtml(b.booking_id)}</h1>
              </div>
              <span class="badge badge-${escapeHtml(b.status)}" style="font-size:0.92rem;padding:7px 16px;">${escapeHtml(b.status)}</span>
            </div>

            <div class="grid-2" style="margin-top:20px;">
              <div>
                <h4 style="margin-bottom:10px;color:var(--primary-dark);">Trip Details</h4>
                <p style="margin:6px 0;"><strong>Customer Name:</strong> ${escapeHtml(b.customer_name)}</p>
                <p style="margin:6px 0;"><strong>Phone:</strong> ${escapeHtml(b.customer_phone)}</p>
                <p style="margin:6px 0;"><strong>Pickup:</strong> ${escapeHtml(b.pickup_location)}</p>
                <p style="margin:6px 0;"><strong>Destination:</strong> ${escapeHtml(b.destination)}</p>
                <p style="margin:6px 0;"><strong>Pickup Date &amp; Time:</strong> ${escapeHtml(b.pickup_date)} at ${escapeHtml(b.pickup_time)}</p>
                <p style="margin:6px 0;"><strong>Selected Car:</strong> ${escapeHtml(b.car?.name || b.car_type)} (${b.passengers} passengers)</p>
              </div>
              <div>
                <h4 style="margin-bottom:10px;color:var(--primary-dark);">Round-Trip Fare</h4>
                <div style="background:#f8fafc;border:1px solid var(--border);border-radius:12px;padding:16px;">
                  <div style="display:flex;justify-content:space-between;margin-bottom:6px;"><span>One-Way Map Distance</span><span>${b.distance_km} km</span></div>
                  <div style="display:flex;justify-content:space-between;margin-bottom:6px;"><span>Total Round-Trip Km (×2)</span><span>${(Number(b.distance_km) * 2).toFixed(1)} km</span></div>
                  <div style="display:flex;justify-content:space-between;margin-bottom:6px;"><span>Distance Fare</span><span>${currency(b.distance_amount)}</span></div>
                  <div style="display:flex;justify-content:space-between;margin-bottom:6px;"><span>Driver Fare</span><span>${currency(b.extra_charges || 300)}</span></div>
                  <div style="display:flex;justify-content:space-between;margin-bottom:8px;font-size:0.84rem;color:#92400e;"><span>Tollgates &amp; Parking</span><span>Excluded (Extra as per actuals)</span></div>
                  <div style="display:flex;justify-content:space-between;padding-top:10px;border-top:1px solid var(--border);font-size:1.15rem;">
                    <strong>Exact Total Fare</strong>
                    <strong style="color:var(--primary-dark);">${currency(b.estimated_price)}</strong>
                  </div>
                </div>
                <div style="margin-top:14px;display:flex;flex-wrap:wrap;gap:10px;">
                  <a href="${waSupportLink}" target="_blank" rel="noopener noreferrer" class="btn btn-whatsapp">Send on WhatsApp</a>
                  <a href="tel:+919390366266" class="btn btn-primary">${PHONE_SVG} Call 9390366266</a>
                  <button class="btn btn-outline" id="bk-track-another">Track Another</button>
                </div>
              </div>
            </div>

            ${driverHtml}
          </div>
        </div>
      </section>
    `;

    document.getElementById("bk-track-another").onclick = () => navigate("/track");
  } catch (err) {
    main.innerHTML = `
      <section class="section" style="padding:54px 0;">
        <div class="container" style="max-width:540px;">
          <div class="panel">
            <h2 style="margin-bottom:8px;">Verify Your Phone Number</h2>
            <div class="alert alert-error">${escapeHtml(err.message)}</div>
            <form id="verify-bk-form" class="form-grid" style="grid-template-columns:1fr;">
              <div class="form-group">
                <label>Booking ID</label>
                <input id="v-id" class="input" required value="${escapeHtml(bookingId)}" />
              </div>
              <div class="form-group">
                <label>Phone Number used for Booking</label>
                <input id="v-contact" class="input" required placeholder="Enter phone number" />
              </div>
              <button type="submit" class="btn btn-primary">View Booking Details</button>
            </form>
          </div>
        </div>
      </section>
    `;
    document.getElementById("verify-bk-form").onsubmit = (e) => {
      e.preventDefault();
      state.lastBookingContact = document.getElementById("v-contact").value.trim();
      renderBookingDetailsPage(main, document.getElementById("v-id").value.trim());
    };
  }
}

// -------------------- 5. Contact Us --------------------
function renderContactPage(main) {
  const cfg = state.config;
  const phoneClean = (cfg.company_phone || "+919390366266").replace(/\s+/g, "");
  const waHref = buildWaLink(cfg.company_whatsapp || "+919390366266", "Hello Surendra Car Travels! I have a question about a Round-Trip booking.");
  main.innerHTML = `
    <section class="section bg-aurora-light" style="padding:48px 0 70px;">
      <div class="container">
        <div class="section-header">
          <div>
            <span class="section-kicker">Contact Us</span>
            <h1 class="section-title">Call or Message Surendra Car Travels</h1>
            <p class="section-desc">Rajahmundry pickup &bull; Round-Trip drops across India &bull; 24/7 support on 9390366266.</p>
          </div>
        </div>

        <div class="grid-2" style="align-items:start;">
          <div class="panel">
            <h3 style="margin-bottom:14px;">Send Us a Message</h3>
            <div id="ct-msg" class="alert hidden"></div>
            <form id="contact-form" class="form-grid">
              <div class="form-group"><label>Your Name *</label><input id="ct-name" class="input" required /></div>
              <div class="form-group"><label>Phone Number *</label><input id="ct-phone" type="tel" class="input" required /></div>
              <div class="form-group full"><label>Email Address *</label><input id="ct-email" type="email" class="input" required /></div>
              <div class="form-group full"><label>Message *</label><textarea id="ct-body" rows="4" required placeholder="Tell us your pickup near Rajahmundry, destination, and date..."></textarea></div>
              <div class="form-group full"><button type="submit" class="btn btn-primary btn-lg">Send Message</button></div>
            </form>
          </div>

          <div class="panel">
            <h3 style="margin-bottom:14px;">Direct Contact</h3>
            <p style="margin:10px 0;"><strong>📞 Phone:</strong> <a href="tel:${escapeHtml(phoneClean)}" style="color:var(--primary);font-weight:700;">${escapeHtml(cfg.company_phone || "+91 93903 66266")}</a></p>
            <p style="margin:10px 0;"><strong>💬 WhatsApp:</strong> <a href="${waHref}" target="_blank" rel="noopener noreferrer" style="color:#16a34a;font-weight:700;">${escapeHtml(cfg.company_whatsapp || "+919390366266")}</a></p>
            <p style="margin:10px 0;"><strong>📧 Email:</strong> <a href="mailto:${escapeHtml(cfg.company_email || "surendra7997462@gmail.com")}" style="color:var(--primary);">${escapeHtml(cfg.company_email || "surendra7997462@gmail.com")}</a></p>
            <p style="margin:10px 0;"><strong>📍 Pickup Zone:</strong> Rajahmundry &amp; Nearby Areas (Drops All Over India)</p>
            <div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:18px;">
              <a href="tel:${escapeHtml(phoneClean)}" class="btn btn-primary">${PHONE_SVG} Call 9390366266</a>
              <a href="${waHref}" target="_blank" rel="noopener noreferrer" class="btn btn-whatsapp">Chat on WhatsApp</a>
            </div>
          </div>
        </div>
      </div>
    </section>
  `;

  document.getElementById("contact-form").onsubmit = async (e) => {
    e.preventDefault();
    const box = document.getElementById("ct-msg");
    try {
      const res = await apiFetch("/api/contact", {
        method: "POST",
        body: {
          name: document.getElementById("ct-name").value.trim(),
          email: document.getElementById("ct-email").value.trim(),
          phone: document.getElementById("ct-phone").value.trim(),
          subject: "Website Inquiry",
          message: document.getElementById("ct-body").value.trim(),
        },
      });
      box.className = "alert alert-success";
      box.textContent = res.message;
      box.classList.remove("hidden");
      document.getElementById("contact-form").reset();
      showToast("Inquiry submitted!", "success");
    } catch (err) {
      box.className = "alert alert-error";
      box.textContent = err.message;
      box.classList.remove("hidden");
    }
  };
}

// -------------------- Route Dispatcher --------------------
function renderCurrentRoute() {
  const path = window.location.pathname;
  const main = document.getElementById("main-content");
  renderNavbar();

  if (path === "/" || path === "") renderHomePage(main);
  else if (path === "/cars") renderCarsPage(main);
  else if (path === "/book") renderBookPage(main);
  else if (path === "/track") renderBookingDetailsPage(main, "");
  else if (path.startsWith("/booking/")) renderBookingDetailsPage(main, decodeURIComponent(path.slice("/booking/".length)));
  else if (path === "/contact") renderContactPage(main);
  else if (path === "/admin") renderAdminPage(main, navigate, refreshBootstrap);
  else renderHomePage(main);
}

window.addEventListener("popstate", renderCurrentRoute);

(async function init() {
  try {
    await refreshBootstrap();
    renderCurrentRoute();
  } catch (err) {
    document.getElementById("main-content").innerHTML = `
      <section class="section"><div class="container"><div class="alert alert-error">Failed to load application: ${escapeHtml(err.message)}</div></div></section>
    `;
  }
})();
