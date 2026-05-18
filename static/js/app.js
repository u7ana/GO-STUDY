// ── State ──────────────────────────────────────────────────────────
let currentUser = null;
let currentVenueId = null;
let bookingVenueId = null;
let selectedStars = 0;
let editingVenueId = null;

// ── Utilities ─────────────────────────────────────────────────────
function toast(msg, duration = 3000) {
  const el = document.getElementById("toast");
  el.textContent = msg;
  el.classList.remove("hidden");
  clearTimeout(el._t);
  el._t = setTimeout(() => el.classList.add("hidden"), duration);
}

function showErr(id, msg) {
  const el = document.getElementById(id);
  el.textContent = msg;
  el.classList.remove("hidden");
}
function hideEl(id) { document.getElementById(id)?.classList.add("hidden"); }
function showEl(id) { document.getElementById(id)?.classList.remove("hidden"); }

function stars(n, max = 5) {
  return "★".repeat(Math.round(n)) + "☆".repeat(max - Math.round(n));
}

function fmtDate(dateStr) {
  if (!dateStr) return "—";
  return new Date(dateStr).toLocaleDateString("en-US", { month: "long", day: "numeric", year: "numeric" });
}

function typeEmoji(type) {
  return { cafe: "☕", library: "📚", workspace: "💼" }[type] || "📍";
}

function amenityLabel(v) {
  const map = [];
  if (v.wifi) map.push("Wi-Fi");
  if (v.power_outlets) map.push("Power Outlets");
  if (v.quiet_zone) map.push("Quiet Zone");
  if (v.printing) map.push("Printing");
  if (v.coffee) map.push("Coffee");
  return map;
}

// ── Navigation ─────────────────────────────────────────────────────
function navigate(page) {
  document.querySelectorAll(".page").forEach(p => p.classList.remove("active"));
  document.querySelectorAll(".nav-item").forEach(n => n.classList.remove("active"));

  const pageEl = document.getElementById(`page-${page}`);
  if (pageEl) pageEl.classList.add("active");

  const navEl = document.querySelector(`.nav-item[data-page="${page}"]`);
  if (navEl) navEl.classList.add("active");

  // Lazy-load page data
  if (page === "home") loadHome();
  if (page === "map") loadMap();
  if (page === "bookings") loadBookings();
  if (page === "rewards") loadRewards();
  if (page === "profile") loadProfile();
  if (page === "admin") loadAdmin();
}

// ── Boot ───────────────────────────────────────────────────────────
async function boot() {
  try {
    const { user } = await API.me();
    if (user) {
      currentUser = user;
      showApp();
    } else {
      showAuth();
    }
  } catch {
    showAuth();
  }
}

function showAuth() {
  document.getElementById("auth-modal").classList.remove("hidden");
  document.getElementById("app").classList.add("hidden");
}

function showApp() {
  document.getElementById("auth-modal").classList.add("hidden");
  document.getElementById("app").classList.remove("hidden");

  // Show admin nav if admin
  if (currentUser.role === "admin") {
    document.querySelectorAll(".admin-only").forEach(el => el.classList.remove("hidden"));
  }

  updateSidebar();
  navigate("home");
}

function updateSidebar() {
  if (!currentUser) return;
  document.getElementById("sidebar-points").textContent = currentUser.points ?? 0;
}

// ── Auth forms ─────────────────────────────────────────────────────
document.querySelectorAll(".tab-btn").forEach(btn => {
  btn.addEventListener("click", () => {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
    btn.classList.add("active");
    const tab = btn.dataset.tab;
    document.getElementById("login-form").classList.toggle("hidden", tab !== "login");
    document.getElementById("register-form").classList.toggle("hidden", tab !== "register");
  });
});

document.getElementById("login-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideEl("login-error");
  const email = document.getElementById("login-email").value;
  const password = document.getElementById("login-password").value;
  try {
    const { user } = await API.login(email, password);
    currentUser = user;
    showApp();
  } catch (err) {
    showErr("login-error", err.message);
  }
});

document.getElementById("register-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideEl("reg-error");
  const name = document.getElementById("reg-name").value;
  const email = document.getElementById("reg-email").value;
  const password = document.getElementById("reg-password").value;
  try {
    const { user } = await API.register(name, email, password);
    currentUser = user;
    showApp();
  } catch (err) {
    showErr("reg-error", err.message);
  }
});

// ── Logout ─────────────────────────────────────────────────────────
document.getElementById("logout-btn").addEventListener("click", async () => {
  await API.logout();
  currentUser = null;
  showAuth();
});

// ── HOME page ──────────────────────────────────────────────────────
async function loadHome() {
  updateSidebar();
  await loadVenues();
}

async function loadVenues(params = {}) {
  const grid = document.getElementById("venues-grid");
  grid.innerHTML = '<div class="skeleton-card"></div><div class="skeleton-card"></div><div class="skeleton-card"></div>';
  try {
    const { venues } = await API.venues(params);
    renderVenueGrid(venues);
    updateHomeStats(venues);
  } catch {
    grid.innerHTML = "<p class='muted-text' style='padding:20px'>Failed to load venues.</p>";
  }
}

function updateHomeStats(venues) {
  document.getElementById("stat-places").textContent = venues.length;
  const seats = venues.reduce((s, v) => s + (v.available_seats || 0), 0);
  document.getElementById("stat-seats").textContent = seats;
  document.getElementById("stat-points").textContent = currentUser?.points ?? 0;
}

function renderVenueCard(v) {
  const amenities = amenityLabel(v);
  const seatsClass = v.available_seats < 15 ? "limited" : "good";
  const seatsLabel = v.available_seats < 15 ? "Limited seats" : "Good availability";

  return `
    <div class="venue-card" onclick="openVenueDetail(${v.id})">
      <div class="venue-img">
        <div class="venue-img-placeholder">${typeEmoji(v.type)}</div>
        <div class="venue-badge">
          <span class="star-icon">★</span>
          ${v.avg_rating > 0 ? v.avg_rating.toFixed(1) : "New"}
        </div>
      </div>
      <div class="venue-body">
        <div class="venue-name">${v.name}</div>
        <div class="venue-meta">
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 2C8.13 2 5 5.13 5 9c0 5.25 7 13 7 13s7-7.75 7-13c0-3.87-3.13-7-7-7z"/><circle cx="12" cy="9" r="2.5"/></svg>
          ${v.distance_km} km • ${v.type.charAt(0).toUpperCase() + v.type.slice(1)}
          ${v.price_per_hour > 0 ? `• ${v.price_per_hour} EGP/hr` : "• Free"}
        </div>
        <div class="venue-seats">
          <svg class="seats-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M17 21v-2a4 4 0 00-4-4H5a4 4 0 00-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 00-3-3.87"/><path d="M16 3.13a4 4 0 010 7.75"/></svg>
          <span class="seats-text ${seatsClass}">${v.available_seats}/${v.total_seats} seats • ${seatsLabel}</span>
        </div>
        <div class="amenity-tags">
          ${amenities.map(a => `<span class="amenity-tag">${a}</span>`).join("")}
        </div>
      </div>
    </div>
  `;
}

function renderVenueGrid(venues) {
  const grid = document.getElementById("venues-grid");
  if (!venues.length) {
    grid.innerHTML = `<div class="empty-state" style="grid-column:1/-1">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><circle cx="11" cy="11" r="8"/><line x1="21" y1="21" x2="16.65" y2="16.65"/></svg>
      <p>No venues found. Try adjusting your filters.</p>
    </div>`;
    return;
  }
  grid.innerHTML = venues.map(renderVenueCard).join("");
}

function showAllVenues() { loadVenues(); }

// ── Search & Filter ────────────────────────────────────────────────
let searchTimeout;
document.getElementById("search-input").addEventListener("input", (e) => {
  clearTimeout(searchTimeout);
  searchTimeout = setTimeout(() => {
    loadVenues(buildFilterParams(e.target.value));
  }, 350);
});

document.getElementById("filter-toggle-btn").addEventListener("click", () => {
  document.getElementById("filter-panel").classList.toggle("hidden");
});

document.getElementById("apply-filters-btn").addEventListener("click", () => {
  loadVenues(buildFilterParams(document.getElementById("search-input").value));
});

function buildFilterParams(q = "") {
  const params = { q };
  params.min_rating = document.getElementById("filter-rating").value;
  params.max_price = document.getElementById("filter-price").value;
  params.max_distance = document.getElementById("filter-distance").value;
  params.amenity = [...document.querySelectorAll(".amenity-filter:checked")].map(c => c.value);
  return params;
}

// ── VENUE DETAIL modal ─────────────────────────────────────────────
async function openVenueDetail(venueId) {
  currentVenueId = venueId;
  const modal = document.getElementById("venue-modal");
  const content = document.getElementById("venue-modal-content");
  modal.classList.remove("hidden");
  content.innerHTML = `<div class="loading-text"><div class="spinner"></div></div>`;

  try {
    const { venue } = await API.venue(venueId);
    renderVenueDetail(venue, content);
  } catch {
    content.innerHTML = "<p class='error-msg'>Failed to load venue details.</p>";
  }
}

function renderVenueDetail(v, container) {
  const amenities = amenityLabel(v);
  const isAdmin = currentUser?.role === "admin";

  container.innerHTML = `
    <div class="venue-detail-header">
      <div class="venue-detail-img">${typeEmoji(v.type)}</div>
    </div>
    <div class="venue-detail-body">
      <div style="display:flex;align-items:flex-start;justify-content:space-between;gap:16px">
        <div>
          <div class="venue-detail-title">${v.name}</div>
          <div style="color:#fcc419;font-size:1rem">${stars(v.avg_rating)} <span style="color:#6c757d;font-size:0.8rem">(${v.reviews?.length || 0} reviews)</span></div>
        </div>
        <button class="btn-primary" onclick="openBooking(${v.id}, '${v.name.replace(/'/g, "\\'")}')">Book Now</button>
      </div>
      <div class="venue-detail-meta">
        <span>📍 ${v.address}</span>
        <span>🕐 ${v.operating_hours}</span>
        <span>${v.price_per_hour > 0 ? `💰 ${v.price_per_hour} EGP/hr` : "🆓 Free"}</span>
        <span>🪑 ${v.available_seats}/${v.total_seats} seats</span>
      </div>
      <p class="venue-desc">${v.description || ""}</p>
      <div class="venue-amenities-row">
        ${amenities.map(a => `<span class="venue-amenity">✓ ${a}</span>`).join("")}
      </div>

      <div class="detail-tabs">
        <button class="detail-tab active" onclick="switchDetailTab(this,'reviews-section')">Reviews</button>
        <button class="detail-tab" onclick="switchDetailTab(this,'write-review-section')">Write Review</button>
        ${isAdmin ? `<button class="detail-tab" onclick="switchDetailTab(this,'admin-reply-section')">Manager Reply</button>` : ""}
      </div>

      <div id="reviews-section">
        ${renderReviews(v.reviews, isAdmin)}
      </div>

      <div id="write-review-section" class="hidden">
        <div class="star-rating-input" id="star-input">
          ${[1,2,3,4,5].map(i => `<span data-star="${i}" onclick="setStars(${i})">☆</span>`).join("")}
        </div>
        <div class="field-group">
          <textarea id="review-text" rows="3" placeholder="Share your experience..."></textarea>
        </div>
        <div id="review-error" class="error-msg hidden"></div>
        <div id="review-success" class="success-msg hidden">Review submitted!</div>
        <button class="btn-primary" onclick="submitReview(${v.id})">Submit Review</button>
      </div>

      ${isAdmin ? `
      <div id="admin-reply-section" class="hidden">
        <p class="muted-text" style="margin-bottom:8px">Select a review above and reply to it as a manager.</p>
        <div id="reply-target-info" class="muted-text"></div>
        <div class="field-group" style="margin-top:8px">
          <textarea id="reply-text" rows="2" placeholder="Write your reply..."></textarea>
        </div>
        <button class="btn-primary" onclick="submitReply()">Send Reply</button>
      </div>` : ""}
    </div>
  `;
}

function renderReviews(reviews, isAdmin) {
  if (!reviews?.length) return "<p class='muted-text'>No reviews yet. Be the first!</p>";
  return reviews.map(r => `
    <div class="review-item">
      <div class="review-header">
        <div class="review-avatar">${r.avatar_initials || "??"}</div>
        <div>
          <div class="review-name">${r.user_name}</div>
          <div class="review-stars">${stars(r.rating)}</div>
        </div>
        ${isAdmin ? `<button class="btn-sm btn-outline" style="margin-left:auto;font-size:0.72rem" onclick="selectReplyTarget(${r.id}, '${r.user_name.replace(/'/g,"\\'")}')">Reply</button>` : ""}
      </div>
      <p class="review-text">${r.comment || ""}</p>
      ${r.manager_reply ? `<div class="manager-reply"><strong>Manager:</strong> ${r.manager_reply}</div>` : ""}
    </div>
  `).join("");
}

let selectedReviewId = null;
function selectReplyTarget(reviewId, name) {
  selectedReviewId = reviewId;
  switchDetailTab(document.querySelectorAll(".detail-tab")[2], "admin-reply-section");
  document.getElementById("reply-target-info").textContent = `Replying to review by: ${name}`;
}

function switchDetailTab(btn, sectionId) {
  document.querySelectorAll(".detail-tab").forEach(t => t.classList.remove("active"));
  btn.classList.add("active");
  ["reviews-section", "write-review-section", "admin-reply-section"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.classList.toggle("hidden", id !== sectionId);
  });
}

function setStars(n) {
  selectedStars = n;
  document.querySelectorAll("#star-input span").forEach((s, i) => {
    s.textContent = i < n ? "★" : "☆";
    s.classList.toggle("selected", i < n);
  });
}

async function submitReview(venueId) {
  hideEl("review-error");
  hideEl("review-success");
  if (!selectedStars) return showErr("review-error", "Please select a star rating");
  const comment = document.getElementById("review-text").value;
  try {
    await API.addReview(venueId, selectedStars, comment);
    showEl("review-success");
    toast("Review submitted!");
    setTimeout(() => openVenueDetail(venueId), 1000);
  } catch (err) {
    showErr("review-error", err.message);
  }
}

async function submitReply() {
  if (!selectedReviewId) return;
  const reply = document.getElementById("reply-text").value;
  try {
    await API.replyReview(selectedReviewId, reply);
    toast("Reply posted!");
    openVenueDetail(currentVenueId);
  } catch (err) {
    toast("Error: " + err.message);
  }
}

function closeVenueModal() {
  document.getElementById("venue-modal").classList.add("hidden");
  currentVenueId = null;
}

// ── BOOKING modal ──────────────────────────────────────────────────
function openBooking(venueId, venueName) {
  bookingVenueId = venueId;
  closeVenueModal();
  document.getElementById("booking-venue-name").textContent = venueName;
  document.getElementById("booking-modal").classList.remove("hidden");
  hideEl("booking-error");
  hideEl("booking-success");
  document.getElementById("booking-form").reset();

  // Set min date to today
  const today = new Date().toISOString().split("T")[0];
  document.getElementById("b-date").min = today;
  document.getElementById("b-date").value = today;
}

function closeBookingModal() {
  document.getElementById("booking-modal").classList.add("hidden");
  bookingVenueId = null;
}

document.getElementById("booking-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideEl("booking-error");
  hideEl("booking-success");

  const data = {
    venue_id: bookingVenueId,
    date: document.getElementById("b-date").value,
    start_time: document.getElementById("b-start").value,
    end_time: document.getElementById("b-end").value,
    seat_type: document.getElementById("b-seat").value,
  };

  if (!data.start_time || !data.end_time) return showErr("booking-error", "Please select start and end times");
  if (data.start_time >= data.end_time) return showErr("booking-error", "End time must be after start time");

  try {
    const { reservation_id } = await API.reserve(data);
    const successEl = document.getElementById("booking-success");
    successEl.textContent = `Booking confirmed! Reference #${reservation_id}. You'll earn 25 points on check-in.`;
    successEl.classList.remove("hidden");
    toast("Booking confirmed!");
    setTimeout(() => closeBookingModal(), 2500);
  } catch (err) {
    showErr("booking-error", err.message);
  }
});

// ── MAP page ───────────────────────────────────────────────────────
async function loadMap() {
  const list = document.getElementById("map-list");
  list.innerHTML = "<p class='muted-text'>Loading...</p>";
  try {
    const { venues } = await API.venues();
    list.innerHTML = venues.map((v, i) => `
      <div class="map-item" onclick="openVenueDetail(${v.id})">
        <div class="map-pin">${i + 1}</div>
        <div class="map-item-body">
          <div class="map-item-title">${v.name}</div>
          <div class="map-item-meta">📍 ${v.address} • ${v.distance_km} km • ${stars(v.avg_rating)}</div>
        </div>
        <div style="font-size:1.6rem">${typeEmoji(v.type)}</div>
      </div>
    `).join("");
  } catch {
    list.innerHTML = "<p class='error-msg'>Failed to load map data.</p>";
  }
}

// ── BOOKINGS page ──────────────────────────────────────────────────
async function loadBookings() {
  const list = document.getElementById("bookings-list");
  list.innerHTML = "<div class='loading-text'>Loading bookings...</div>";
  try {
    const { reservations } = await API.myReservations();
    if (!reservations.length) {
      list.innerHTML = `<div class="empty-state">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5"><rect x="3" y="4" width="18" height="18" rx="2"/><line x1="3" y1="10" x2="21" y2="10"/></svg>
        <p>No bookings yet. <a href="#" onclick="navigate('home')">Discover study spots</a></p>
      </div>`;
      return;
    }
    list.innerHTML = reservations.map(r => {
      const canCancel = r.status === "confirmed";
      const canCheckin = r.status === "confirmed";
      return `
        <div class="booking-list-item">
          <div class="booking-list-img">${typeEmoji("cafe")}</div>
          <div class="booking-list-body">
            <div class="booking-list-title">${r.venue_name}</div>
            <div class="booking-list-meta">${fmtDate(r.date)} • ${r.start_time} – ${r.end_time} • ${r.seat_type.replace("_", " ")}</div>
            <div class="booking-list-meta">${r.venue_address}</div>
            <span class="status-badge status-${r.status}">${r.status.replace("_", " ")}</span>
            ${r.points_awarded ? `<span class="booking-pts">+${r.points_awarded} pts</span>` : ""}
          </div>
          <div class="booking-list-actions">
            ${canCheckin ? `<button class="btn-primary btn-sm" onclick="doCheckin(${r.id})">Check In</button>` : ""}
            ${canCancel ? `<button class="btn-outline btn-sm danger-btn" onclick="doCancel(${r.id})">Cancel</button>` : ""}
          </div>
        </div>
      `;
    }).join("");
  } catch {
    list.innerHTML = "<p class='error-msg' style='padding:20px'>Failed to load bookings.</p>";
  }
}

async function doCancel(resId) {
  if (!confirm("Cancel this booking?")) return;
  try {
    await API.cancelReservation(resId);
    toast("Booking cancelled.");
    loadBookings();
  } catch (err) {
    toast("Error: " + err.message);
  }
}

async function doCheckin(resId) {
  try {
    const { points_awarded } = await API.checkin(resId);
    toast(`Checked in! +${points_awarded} points earned.`);
    const { user } = await API.me();
    currentUser = user;
    updateSidebar();
    loadBookings();
  } catch (err) {
    toast("Error: " + err.message);
  }
}

// ── REWARDS page ───────────────────────────────────────────────────
async function loadRewards() {
  try {
    const data = await API.rewards();
    document.getElementById("reward-points").textContent = data.points;
    document.getElementById("sidebar-points").textContent = data.points;
    document.getElementById("reward-bookings").textContent = data.total_bookings;
    document.getElementById("reward-redeemed").textContent = data.redeemed_count;

    // Milestone progress
    const tiers = [
      { name: "Silver", pts: 100 },
      { name: "Gold", pts: 200 },
      { name: "Platinum", pts: 500 },
    ];
    const next = tiers.find(t => data.points < t.pts) || { name: "Max", pts: 500 };
    const prev = tiers.find(t => data.points >= t.pts) || { name: "Bronze", pts: 0 };
    const toGo = Math.max(0, next.pts - data.points);
    const pct = Math.min(100, ((data.points - prev.pts) / (next.pts - prev.pts)) * 100) || 0;
    document.getElementById("milestone-text").textContent = toGo > 0 ? `${toGo} to go` : "Max tier!";
    document.getElementById("milestone-bar").style.width = pct + "%";

    // Available rewards
    const rewardsEl = document.getElementById("available-rewards");
    const icons = { coffee: "☕", discount: "%", session: "🕐", priority: "⚡" };
    rewardsEl.innerHTML = data.available_rewards.map(r => `
      <div class="reward-card">
        <div class="reward-icon">${icons[r.type] || "🎁"}</div>
        <div class="reward-body">
          <div class="reward-title">${r.name}</div>
          <div class="reward-desc">${r.description}</div>
          <div class="reward-valid">Valid at: ${r.valid_at}</div>
          <div class="reward-pts">${r.points_cost} points</div>
        </div>
        <button class="btn-primary btn-sm purple" onclick="redeemReward(${r.id})"
          ${data.points < r.points_cost ? "disabled style='opacity:0.5;cursor:not-allowed'" : ""}>
          Redeem
        </button>
      </div>
    `).join("");

    // My coupons
    const couponsEl = document.getElementById("my-coupons-list");
    if (data.coupons.length) {
      couponsEl.innerHTML = data.coupons.map(c => `
        <div class="coupon-card">
          <div class="coupon-code">${c.code}</div>
          <div class="coupon-meta">${c.discount_percent}% discount • Expires ${fmtDate(c.expires_at)}</div>
          <div class="coupon-status">${c.status.toUpperCase()}</div>
        </div>
      `).join("");
    } else {
      couponsEl.innerHTML = "<p class='muted-text'>No coupons yet. Redeem your points!</p>";
    }
  } catch (err) {
    toast("Failed to load rewards: " + err.message);
  }
}

async function redeemReward(rewardId) {
  try {
    const { code, qr_data } = await API.redeem(rewardId);
    toast(`Coupon generated: ${code}`);
    const { user } = await API.me();
    currentUser = user;
    loadRewards();
  } catch (err) {
    toast("Error: " + err.message);
  }
}

// ── PROFILE page ───────────────────────────────────────────────────
async function loadProfile() {
  if (!currentUser) return;
  const { user } = await API.me();
  currentUser = user;

  document.getElementById("profile-avatar").textContent = user.avatar_initials || "?";
  document.getElementById("profile-name").textContent = user.name;
  document.getElementById("profile-email").textContent = user.email;
  document.getElementById("profile-membership").textContent = (user.membership || "Bronze") + " Member";
  document.getElementById("p-points").textContent = user.points || 0;
  document.getElementById("sidebar-points").textContent = user.points || 0;

  // Booking count
  const { reservations } = await API.myReservations().catch(() => ({ reservations: [] }));
  document.getElementById("p-bookings").textContent = reservations.length;

  // Recent bookings (last 3)
  const recent = reservations.slice(0, 3);
  const recentEl = document.getElementById("profile-recent-bookings");
  recentEl.innerHTML = recent.map(r => `
    <div class="booking-card">
      <div class="booking-card-img">${typeEmoji("cafe")}</div>
      <div class="booking-card-body">
        <div class="booking-card-title">${r.venue_name}</div>
        <div class="booking-card-date">${fmtDate(r.date)} • ${r.start_time}</div>
        ${r.points_awarded ? `<span class="booking-pts">+${r.points_awarded} pts</span>` : ""}
        <span class="status-badge status-${r.status}">${r.status}</span>
      </div>
    </div>
  `).join("") || "<p class='muted-text'>No bookings yet.</p>";

  // Favorite
  try {
    const { favorites } = await API.get("/api/user/favorites").catch(() => ({ favorites: [] }));
    const favEl = document.getElementById("favorite-place");
    if (favorites.length) {
      const fav = favorites[0];
      favEl.innerHTML = `
        <div class="map-item" onclick="openVenueDetail(${fav.id})" style="padding:0;box-shadow:none">
          <div class="map-pin" style="background:var(--red)">❤</div>
          <div class="map-item-body">
            <div class="map-item-title">${fav.name}</div>
            <div class="map-item-meta">${fav.distance_km} km away</div>
          </div>
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" style="width:16px;color:var(--text-muted)"><polyline points="9 18 15 12 9 6"/></svg>
        </div>`;
    } else {
      favEl.innerHTML = "<p class='muted-text'>Make bookings to track favorites!</p>";
    }
  } catch {}
}

function openEditProfile() {
  document.getElementById("edit-name").value = currentUser?.name || "";
  hideEl("edit-error");
  hideEl("edit-success");
  document.getElementById("edit-profile-modal").classList.remove("hidden");
}

document.getElementById("edit-profile-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideEl("edit-error");
  hideEl("edit-success");
  const name = document.getElementById("edit-name").value;
  try {
    await API.updateProfile(name);
    showEl("edit-success");
    const { user } = await API.me();
    currentUser = user;
    loadProfile();
    toast("Profile updated!");
  } catch (err) {
    showErr("edit-error", err.message);
  }
});

document.getElementById("change-pw-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideEl("pw-error");
  hideEl("pw-success");
  const oldPw = document.getElementById("old-pw").value;
  const newPw = document.getElementById("new-pw").value;
  try {
    await API.changePassword(oldPw, newPw);
    showEl("pw-success");
    document.getElementById("change-pw-form").reset();
  } catch (err) {
    showErr("pw-error", err.message);
  }
});

// ── COUPON VALIDATION ──────────────────────────────────────────────
async function validateCoupon() {
  const code = document.getElementById("coupon-code-input").value.toUpperCase().trim();
  const resultEl = document.getElementById("coupon-result");
  resultEl.classList.remove("hidden");
  resultEl.innerHTML = "<div class='spinner'></div>";
  try {
    const { valid, coupon } = await API.validateCoupon(code);
    if (valid) {
      resultEl.innerHTML = `<div class="coupon-valid-result valid">
        <span class="icon">✓</span>
        Coupon <strong>${coupon.code}</strong> is valid and has been marked as used.
        <br><span style="font-size:0.8rem">${coupon.discount_percent}% discount</span>
      </div>`;
    }
  } catch (err) {
    resultEl.innerHTML = `<div class="coupon-valid-result invalid">
      <span class="icon">✗</span>
      ${err.message}
    </div>`;
  }
}

// ── ADMIN page ─────────────────────────────────────────────────────
async function loadAdmin() {
  if (currentUser?.role !== "admin") return;
  loadAdminOverview();
  loadAdminVenues();
  loadAdminUsers();
  loadAdminReservations();
}

async function loadAdminOverview() {
  try {
    const stats = await API.adminStats();
    document.getElementById("admin-stats-row").innerHTML = `
      <div class="stat-card"><span class="stat-num blue">${stats.total_users}</span><span class="stat-label">Total Students</span></div>
      <div class="stat-card"><span class="stat-num green">${stats.total_bookings}</span><span class="stat-label">Total Bookings</span></div>
      <div class="stat-card"><span class="stat-num purple">${stats.total_venues}</span><span class="stat-label">Active Venues</span></div>
    `;

    document.getElementById("popular-venues-list").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Venue</th><th>Type</th><th>Bookings</th></tr></thead>
        <tbody>
          ${stats.popular_venues.map(v => `
            <tr><td><strong>${v.name}</strong></td><td>${v.type}</td><td>${v.booking_count}</td></tr>
          `).join("") || "<tr><td colspan='3' class='muted-text'>No data yet</td></tr>"}
        </tbody>
      </table>
    `;
  } catch (err) {
    toast("Failed to load stats: " + err.message);
  }
}

async function loadAdminVenues() {
  try {
    const { venues } = await API.adminVenues();
    document.getElementById("admin-venues-table").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Name</th><th>Type</th><th>Rating</th><th>Price</th><th>Seats</th><th>Actions</th></tr></thead>
        <tbody>
          ${venues.map(v => `
            <tr>
              <td><strong>${v.name}</strong><br><span class="muted-text" style="font-size:0.75rem">${v.address}</span></td>
              <td>${v.type}</td>
              <td>${v.avg_rating > 0 ? "★ " + v.avg_rating : "New"}</td>
              <td>${v.price_per_hour > 0 ? v.price_per_hour + " EGP" : "Free"}</td>
              <td>${v.available_seats}/${v.total_seats}</td>
              <td style="display:flex;gap:6px">
                <button class="btn-sm btn-outline" onclick="openVenueModal(${v.id})">Edit</button>
                <button class="btn-sm btn-outline danger-btn" onclick="deleteVenue(${v.id})">Delete</button>
              </td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;
  } catch (err) {
    toast("Failed to load venues.");
  }
}

async function loadAdminUsers() {
  try {
    const { users } = await API.adminUsers();
    document.getElementById("admin-users-table").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Name</th><th>Email</th><th>Role</th><th>Points</th><th>Tier</th><th>Joined</th></tr></thead>
        <tbody>
          ${users.map(u => `
            <tr>
              <td><div style="display:flex;align-items:center;gap:8px">
                <div style="width:30px;height:30px;border-radius:50%;background:linear-gradient(135deg,#667eea,#764ba2);display:flex;align-items:center;justify-content:center;color:white;font-size:0.7rem;font-weight:700">${u.avatar_initials || "?"}</div>
                ${u.name}
              </div></td>
              <td>${u.email}</td>
              <td><span class="status-badge ${u.role === "admin" ? "status-confirmed" : "status-completed"}">${u.role}</span></td>
              <td>${u.points}</td>
              <td>${u.membership}</td>
              <td>${fmtDate(u.created_at)}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;
  } catch {
    toast("Failed to load users.");
  }
}

async function loadAdminReservations() {
  try {
    const { reservations } = await API.adminReservations();
    document.getElementById("admin-reservations-table").innerHTML = `
      <table class="data-table">
        <thead><tr><th>Student</th><th>Venue</th><th>Date & Time</th><th>Seat</th><th>Status</th><th>Action</th></tr></thead>
        <tbody>
          ${reservations.map(r => `
            <tr>
              <td>${r.user_name}</td>
              <td>${r.venue_name}</td>
              <td>${fmtDate(r.date)}, ${r.start_time}–${r.end_time}</td>
              <td>${r.seat_type.replace("_", " ")}</td>
              <td><span class="status-badge status-${r.status}">${r.status}</span></td>
              <td>${r.status === "confirmed" ? `<button class="btn-sm btn-outline danger-btn" onclick="markNoShow(${r.id})">No Show</button>` : ""}</td>
            </tr>
          `).join("")}
        </tbody>
      </table>
    `;
  } catch {
    toast("Failed to load reservations.");
  }
}

async function markNoShow(resId) {
  try {
    await API.adminMarkNoShow(resId);
    toast("Marked as no-show.");
    loadAdminReservations();
  } catch (err) {
    toast("Error: " + err.message);
  }
}

async function deleteVenue(venueId) {
  if (!confirm("Delete this venue? This action cannot be undone.")) return;
  try {
    await API.adminDeleteVenue(venueId);
    toast("Venue removed.");
    loadAdminVenues();
    loadAdminOverview();
  } catch (err) {
    toast("Error: " + err.message);
  }
}

function openVenueModal(venueId = null) {
  editingVenueId = venueId;
  document.getElementById("admin-venue-modal-title").textContent = venueId ? "Edit Venue" : "Add Venue";
  document.getElementById("av-id").value = venueId || "";

  if (venueId) {
    // Load current data
    API.adminVenues().then(({ venues }) => {
      const v = venues.find(x => x.id === venueId);
      if (!v) return;
      document.getElementById("av-name").value = v.name;
      document.getElementById("av-type").value = v.type;
      document.getElementById("av-address").value = v.address;
      document.getElementById("av-distance").value = v.distance_km;
      document.getElementById("av-price").value = v.price_per_hour;
      document.getElementById("av-seats").value = v.total_seats;
      document.getElementById("av-avail").value = v.available_seats;
      document.getElementById("av-hours").value = v.operating_hours;
      document.getElementById("av-desc").value = v.description || "";
      document.getElementById("av-wifi").checked = !!v.wifi;
      document.getElementById("av-power").checked = !!v.power_outlets;
      document.getElementById("av-quiet").checked = !!v.quiet_zone;
      document.getElementById("av-print").checked = !!v.printing;
      document.getElementById("av-coffee").checked = !!v.coffee;
    });
  } else {
    document.getElementById("admin-venue-form").reset();
  }

  hideEl("av-error");
  document.getElementById("admin-venue-modal").classList.remove("hidden");
}

document.getElementById("admin-venue-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  hideEl("av-error");

  const data = {
    name: document.getElementById("av-name").value,
    type: document.getElementById("av-type").value,
    address: document.getElementById("av-address").value,
    distance_km: parseFloat(document.getElementById("av-distance").value) || 0,
    price_per_hour: parseFloat(document.getElementById("av-price").value) || 0,
    total_seats: parseInt(document.getElementById("av-seats").value) || 20,
    available_seats: parseInt(document.getElementById("av-avail").value) || 20,
    operating_hours: document.getElementById("av-hours").value,
    description: document.getElementById("av-desc").value,
    wifi: document.getElementById("av-wifi").checked ? 1 : 0,
    power_outlets: document.getElementById("av-power").checked ? 1 : 0,
    quiet_zone: document.getElementById("av-quiet").checked ? 1 : 0,
    printing: document.getElementById("av-print").checked ? 1 : 0,
    coffee: document.getElementById("av-coffee").checked ? 1 : 0,
  };

  try {
    if (editingVenueId) {
      await API.adminUpdateVenue(editingVenueId, data);
      toast("Venue updated!");
    } else {
      await API.adminAddVenue(data);
      toast("Venue added!");
    }
    document.getElementById("admin-venue-modal").classList.add("hidden");
    loadAdminVenues();
    loadAdminOverview();
    if (document.getElementById("page-home").classList.contains("active")) loadVenues();
  } catch (err) {
    showErr("av-error", err.message);
  }
});

// ── Admin tab switching ────────────────────────────────────────────
document.querySelectorAll(".admin-tab").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".admin-tab").forEach(t => t.classList.remove("active"));
    document.querySelectorAll(".admin-panel").forEach(p => p.classList.remove("active"));
    tab.classList.add("active");
    document.getElementById("admin-" + tab.dataset.atab).classList.add("active");
  });
});

// ── Nav click handlers ─────────────────────────────────────────────
document.querySelectorAll(".nav-item").forEach(item => {
  item.addEventListener("click", (e) => {
    e.preventDefault();
    navigate(item.dataset.page);
  });
});

// ── Close modals on overlay click ─────────────────────────────────
document.getElementById("venue-modal").addEventListener("click", (e) => {
  if (e.target === e.currentTarget) closeVenueModal();
});
document.getElementById("booking-modal").addEventListener("click", (e) => {
  if (e.target === e.currentTarget) closeBookingModal();
});

// ── Init ───────────────────────────────────────────────────────────
boot();
