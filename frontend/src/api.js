const JSON_HEADERS = { "Content-Type": "application/json" };

async function request(path, options = {}) {
  const res = await fetch(path, options);
  if (!res.ok) {
    let detail = `Request failed (${res.status})`;
    try {
      const body = await res.json();
      if (body?.detail) detail = body.detail;
    } catch {
      // ignore non-JSON error body
    }
    const err = new Error(detail);
    err.status = res.status;
    throw err;
  }
  return res.json();
}

export function getState() {
  return request("/api/state");
}

export function startSession({ seed = null, booking = "even" } = {}) {
  return request("/api/start", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ seed, booking }),
  });
}

export function tickMinutes(minutes = 5) {
  return request("/api/tick", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ minutes }),
  });
}

export function finishDay() {
  return request("/api/finish", { method: "POST" });
}

export function triggerEmergency() {
  return request("/api/emergency", { method: "POST" });
}

export function addWalkIn() {
  return request("/api/walkin", { method: "POST" });
}

export function setDoctorAway(doctor, minutes = 60) {
  return request("/api/doctor_away", {
    method: "POST",
    headers: JSON_HEADERS,
    body: JSON.stringify({ doctor, minutes }),
  });
}
