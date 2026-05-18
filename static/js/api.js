// ── Lightweight API wrapper ────────────────────────────────────────

const API = {
  async request(method, path, body = null) {
    const opts = {
      method,
      headers: { "Content-Type": "application/json" },
      credentials: "include",
    };
    if (body) opts.body = JSON.stringify(body);
    const res = await fetch(path, opts);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  },

  get: (path) => API.request("GET", path),
  post: (path, body) => API.request("POST", path, body),
  put: (path, body) => API.request("PUT", path, body),
  delete: (path) => API.request("DELETE", path),

  // Auth
  me: () => API.get("/api/auth/me"),
  login: (email, password) => API.post("/api/auth/login", { email, password }),
  register: (name, email, password) => API.post("/api/auth/register", { name, email, password }),
  logout: () => API.post("/api/auth/logout"),

  // Venues
  venues: (params = {}) => {
    const qs = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (Array.isArray(v)) v.forEach(val => qs.append(k, val));
      else if (v !== undefined && v !== null && v !== "") qs.set(k, v);
    });
    return API.get("/api/venues?" + qs.toString());
  },
  venue: (id) => API.get(`/api/venues/${id}`),
  addReview: (venueId, rating, comment) =>
    API.post(`/api/venues/${venueId}/reviews`, { rating, comment }),
  replyReview: (reviewId, reply) =>
    API.post(`/api/reviews/${reviewId}/reply`, { reply }),

  // Reservations
  reserve: (data) => API.post("/api/reservations", data),
  myReservations: () => API.get("/api/reservations"),
  cancelReservation: (id) => API.post(`/api/reservations/${id}/cancel`),
  checkin: (id) => API.post(`/api/reservations/${id}/checkin`),

  // Rewards
  rewards: () => API.get("/api/rewards"),
  redeem: (rewardId) => API.post("/api/rewards/redeem", { reward_id: rewardId }),
  validateCoupon: (code) => API.post("/api/coupons/validate", { code }),

  // Profile
  updateProfile: (name) => API.put("/api/user/profile", { name }),
  changePassword: (oldPw, newPw) =>
    API.put("/api/user/password", { old_password: oldPw, new_password: newPw }),

  // Admin
  adminStats: () => API.get("/api/admin/stats"),
  adminVenues: () => API.get("/api/admin/venues"),
  adminAddVenue: (data) => API.post("/api/admin/venues", data),
  adminUpdateVenue: (id, data) => API.put(`/api/admin/venues/${id}`, data),
  adminDeleteVenue: (id) => API.delete(`/api/admin/venues/${id}`),
  adminUsers: () => API.get("/api/admin/users"),
  adminReservations: () => API.get("/api/admin/reservations"),
  adminMarkNoShow: (id) => API.post(`/api/admin/reservations/${id}/no_show`),
};
