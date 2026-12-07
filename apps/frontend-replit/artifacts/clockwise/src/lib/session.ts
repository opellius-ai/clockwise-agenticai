export function getSessionId(): string {
  let sessionId = localStorage.getItem("clockwise_session_id");
  if (!sessionId) {
    sessionId = crypto.randomUUID();
    localStorage.setItem("clockwise_session_id", sessionId);
  }
  return sessionId;
}

// Concierge conversation history should follow the signed-in customer, not
// just the browser. Using the anonymous per-browser session id meant demo
// logins (a different random customer every time) would show the previous
// visitor's conversation history, and a real customer would lose history
// switching browsers/devices. Falls back to the anonymous session id when
// signed out, so anonymous browsing still works as before.
export function getEffectiveSessionId(): string {
  try {
    const raw = localStorage.getItem("clockwise_user");
    const profile = raw ? JSON.parse(raw) : null;
    if (profile?.isLoggedIn && profile?.customerId) {
      return `customer-${profile.customerId}`;
    }
  } catch {
    // fall through to the anonymous session id
  }
  return getSessionId();
}
