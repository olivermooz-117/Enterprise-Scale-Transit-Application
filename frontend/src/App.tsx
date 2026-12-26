import { FormEvent, useCallback, useEffect, useState } from "react";

type Vehicle = { id: number; registration: string; capacity: number; status: string };
type Trip = { id: number; route_id: number; vehicle_id: number; starts_at: string; ends_at: string };
type Position = { vehicle_id: number; route_id: number; trip_id: number; latitude: number; longitude: number; speed_kph: number; deviation_m: number | null; occurred_at: string };
type Incident = { id: number; kind: string; description: string; route_id: number | null; vehicle_id: number | null; status: string; created_at: string };
type AuthMode = "login" | "signup";
type AuthResponse = { access_token: string; token_type: string; username?: string; role?: string };

const API = "/api";
const tokenKey = "transit-access-token";

async function request<T>(path: string, token: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API}${path}`, {
    ...init,
    headers: {
      ...(init.body ? { "Content-Type": "application/json" } : {}),
      Authorization: `Bearer ${token}`,
      ...init.headers,
    },
  });
  if (!response.ok) {
    const message = await response.text();
    throw new Error(`${response.status}: ${message || response.statusText}`);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

// Only decides what to show. The API enforces permissions.
function canResolve(token: string): boolean {
  try {
    const part = token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/");
    return ["admin", "operator"].includes(JSON.parse(atob(part)).role);
  } catch {
    return false;
  }
}

export default function App() {
  const [token, setToken] = useState(localStorage.getItem(tokenKey) || "");
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [kind, setKind] = useState("delay");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const saveSession = (data: AuthResponse) => {
    localStorage.setItem(tokenKey, data.access_token);
    setToken(data.access_token);
    setPassword("");
    setConfirmPassword("");
    setError("");
  };

  const openAuth = (mode: AuthMode) => {
    setAuthMode(mode);
    setError("");
    document.getElementById("access-panel")?.scrollIntoView({ behavior: "smooth", block: "center" });
  };

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [tripRows, positionRows, incidentRows] = await Promise.all([
        request<Trip[]>("/routes/trips?upcoming=true", token),
        request<Position[]>("/tracking/positions", token),
        request<Incident[]>("/passenger/incidents", token),
      ]);
      setTrips(tripRows);
      setPositions(positionRows);
      setIncidents(incidentRows);
      try {
        setVehicles(await request<Vehicle[]>("/fleet/vehicles", token));
      } catch {
        setVehicles([]); // Passenger accounts are intentionally denied fleet access.
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not load dashboard");
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void refresh();
    if (!token) return;
    const timer = window.setInterval(() => void refresh(), 10000);
    return () => window.clearInterval(timer);
  }, [refresh, token]);

  async function login(event: FormEvent) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const body = new URLSearchParams({ username: username.trim(), password });
      const response = await fetch(`${API}/fleet/auth/token`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body,
      });
      if (!response.ok) {
        const detail = await response.text();
        throw new Error(response.status === 401 ? "Those details did not match an account. Try again." : `${response.status}: ${detail}`);
      }
      saveSession(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    } finally {
      setLoading(false);
    }
  }

  async function signup(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (password !== confirmPassword) {
      setError("Your passwords do not match.");
      return;
    }
    setLoading(true);
    try {
      const response = await fetch(`${API}/fleet/auth/register`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username: username.trim(), password }),
      });
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        const detail = body.detail || "Could not create your account.";
        throw new Error(typeof detail === "string" ? detail : "Please check your details and try again.");
      }
      saveSession(await response.json());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Signup failed");
    } finally {
      setLoading(false);
    }
  }

  function logout() {
    localStorage.removeItem(tokenKey);
    setToken("");
    setVehicles([]);
    setTrips([]);
    setPositions([]);
    setIncidents([]);
    setAuthMode("login");
  }

  async function reportIncident(event: FormEvent) {
    event.preventDefault();
    try {
      await request<Incident>("/passenger/incidents", token, {
        method: "POST",
        body: JSON.stringify({ kind, description }),
      });
      setDescription("");
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not submit incident");
    }
  }

  async function resolveIncident(id: number) {
    try {
      await request<Incident>(`/passenger/incidents/${id}/resolve`, token, { method: "PATCH" });
      await refresh();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not resolve incident");
    }
  }

  if (!token) {
    return (
      <div className="landing-page" id="top">
        <div className="ambient ambient-one" />
        <div className="ambient ambient-two" />
        <header className="site-nav">
          <a className="brand" href="#top" aria-label="Transit home">
            <span className="brand-mark"><span /><span /><span /></span>
            <span>Transit<span className="brand-light">OS</span></span>
          </a>
          <nav className="nav-links" aria-label="Main navigation">
            <a href="#platform">Platform</a>
            <a href="#capabilities">Capabilities</a>
            <a href="#access-panel">For passengers</a>
          </nav>
          <div className="nav-actions">
            <button className="nav-login" onClick={() => openAuth("login")}>Log in</button>
            <button className="nav-signup" onClick={() => openAuth("signup")}>Create account <span>↗</span></button>
          </div>
        </header>

        <main>
          <section className="hero-section" id="platform">
            <div className="hero-copy">
              <div className="hero-kicker"><span className="pulse-dot" /> THE CONNECTED TRANSIT PLATFORM</div>
              <h1>Move your city.<br /><span>See the whole picture.</span></h1>
              <p className="hero-description">From fleet readiness to live journeys, bring the moving parts of public transport into one beautifully clear operating picture.</p>
              <div className="hero-buttons">
                <button className="button-primary" onClick={() => openAuth("signup")}>Get started <span>↗</span></button>
                <a className="button-secondary" href="#capabilities">Explore the platform <span>↓</span></a>
              </div>
              <div className="hero-note"><span className="note-icon">✳</span><span>One connected view for the people who keep cities moving.</span></div>
            </div>

            <div className="hero-visual" aria-label="Illustration of connected transit operations">
              <div className="visual-glow" />
              <div className="orbit orbit-large" />
              <div className="orbit orbit-small" />
              <div className="map-grid" />
              <svg className="route-lines" viewBox="0 0 620 500" role="img" aria-label="Abstract route network">
                <path d="M70 365 C155 365 150 230 245 230 S355 115 465 155 S520 280 570 280" />
                <path d="M85 120 C190 120 185 300 300 300 S390 390 520 390" />
                <path d="M245 230 C250 150 325 110 390 75" />
                <circle cx="70" cy="365" r="7" /><circle cx="245" cy="230" r="8" /><circle cx="465" cy="155" r="8" /><circle cx="570" cy="280" r="7" /><circle cx="85" cy="120" r="6" /><circle cx="300" cy="300" r="7" /><circle cx="520" cy="390" r="6" /><circle cx="390" cy="75" r="6" />
              </svg>
              <div className="visual-card card-live">
                <div className="card-live-top"><span className="live-indicator" /> NETWORK OVERVIEW <span className="card-menu">•••</span></div>
                <div className="live-number">Connected<span> operations</span></div>
                <div className="live-bars"><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /><i /></div>
                <div className="live-foot"><span>Fleet · Routes · Tracking</span><span className="live-status">● CONNECTED VIEW</span></div>
              </div>
              <div className="visual-card card-route">
                <span className="route-label">ROUTE STATUS</span>
                <div className="route-row"><span className="route-badge">M</span><span><strong>Metro line</strong><small>Journey overview</small></span><b>↗</b></div>
                <div className="route-progress"><i /></div>
                <div className="route-meta"><span>Stops connected</span><strong>Live feed</strong></div>
              </div>
              <div className="floating-chip chip-one"><span>✦</span> Real-time visibility</div>
              <div className="floating-chip chip-two"><span className="chip-dot" /> Smart coordination</div>
            </div>
          </section>

          <section className="platform-strip" aria-label="Platform modules">
            <span>ONE PLATFORM</span><i /> <strong>Fleet</strong><i /> <strong>Scheduling</strong><i /> <strong>Live tracking</strong><i /> <strong>Passenger experience</strong>
          </section>

          <section className="access-section" id="access-panel">
            <div className="access-intro">
              <div className="section-kicker">YOUR TRANSIT, IN SYNC</div>
              <h2>A better journey<br />starts with <em>one sign in.</em></h2>
              <p>Create a passenger account to follow the platform and report service incidents. Operations accounts are provisioned by an administrator.</p>
              <div className="access-points">
                <div><span>01</span><p><strong>Stay informed</strong><small>See service information and incident updates.</small></p></div>
                <div><span>02</span><p><strong>Be part of the network</strong><small>Send reports directly to the operations team.</small></p></div>
              </div>
            </div>
            <div className="auth-card">
              <div className="auth-card-heading"><span className="auth-mark">✳</span><div><span className="section-kicker">WELCOME TO TRANSITOS</span><h3>{authMode === "login" ? "Good to have you back." : "Make your next move."}</h3></div></div>
              <div className="auth-tabs" role="tablist" aria-label="Account access">
                <button role="tab" aria-selected={authMode === "login"} className={authMode === "login" ? "active" : ""} onClick={() => { setAuthMode("login"); setError(""); }}>Log in</button>
                <button role="tab" aria-selected={authMode === "signup"} className={authMode === "signup" ? "active" : ""} onClick={() => { setAuthMode("signup"); setError(""); }}>Create account</button>
              </div>
              <form className="auth-form" method="post" onSubmit={authMode === "login" ? login : signup}>
                <label>Username<input value={username} onChange={e => setUsername(e.target.value)} required minLength={3} maxLength={50} pattern={authMode === "signup" ? "[A-Za-z0-9_.\\-]+" : undefined} title="Letters, numbers, dots, hyphens and underscores only, with no spaces" autoComplete="username" placeholder="Your username" /></label>
                <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} required minLength={authMode === "signup" ? 12 : 1} maxLength={128} autoComplete={authMode === "login" ? "current-password" : "new-password"} placeholder={authMode === "signup" ? "At least 12 characters" : "Your password"} /></label>
                {authMode === "signup" && <label>Confirm password<input type="password" value={confirmPassword} onChange={e => setConfirmPassword(e.target.value)} required minLength={12} maxLength={128} autoComplete="new-password" placeholder="Enter your password again" /></label>}
                {authMode === "signup" && <p className="signup-note">New accounts are created with the passenger role. Admin and operator access is managed by your transit administrator.</p>}
                {error && <p className="auth-error" role="alert">{error}</p>}
                <button className="auth-submit" type="submit" disabled={loading}>{loading ? "Please wait…" : authMode === "login" ? "Sign in to TransitOS" : "Create passenger account"}<span>↗</span></button>
              </form>
              <p className="auth-switch">{authMode === "login" ? "New to the network?" : "Already have an account?"} <button onClick={() => { setAuthMode(authMode === "login" ? "signup" : "login"); setError(""); }}>{authMode === "login" ? "Create an account" : "Log in"}</button></p>
              <div className="auth-security"><span>⌑</span> Passwords are stored as salted hashes, never as plain text.</div>
            </div>
          </section>

          <section className="capabilities-section" id="capabilities">
            <div className="capabilities-heading"><div><div className="section-kicker">DESIGNED TO WORK AS ONE</div><h2>Everything moving.<br /><em>Nothing missed.</em></h2></div><p>Connect the day-to-day essentials of transit operations, from the depot to the passenger.</p></div>
            <div className="feature-grid">
              <article className="feature-card feature-dark"><div className="feature-icon">▦</div><span>01 / FLEET</span><h3>Ready vehicles.<br />Reliable service.</h3><p>Keep vehicle records, status and scheduled maintenance in view.</p><div className="feature-arrow">↗</div></article>
              <article className="feature-card"><div className="feature-icon">⌁</div><span>02 / ROUTES</span><h3>Schedules that<br />stay in sync.</h3><p>Organise stops, routes and trips while preventing vehicle booking conflicts.</p><div className="feature-arrow">↗</div></article>
              <article className="feature-card"><div className="feature-icon">◎</div><span>03 / TRACKING</span><h3>See the network<br />as it moves.</h3><p>Process vehicle positions and surface delays and route deviations.</p><div className="feature-arrow">↗</div></article>
              <article className="feature-card"><div className="feature-icon">✳</div><span>04 / PASSENGERS</span><h3>Better journeys<br />start with insight.</h3><p>Bring passenger information and incident reporting into the same picture.</p><div className="feature-arrow">↗</div></article>
            </div>
          </section>
        </main>

        <footer className="site-footer"><a className="brand" href="#top"><span className="brand-mark"><span /><span /><span /></span><span>Transit<span className="brand-light">OS</span></span></a><span>Connected transit. Clearer decisions.</span><a href="#top">Back to top ↑</a></footer>
      </div>
    );
  }

  return (
    <main className="dashboard-shell">
      <header className="dashboard-topbar">
        <div className="brand"><span className="brand-mark"><span /><span /><span /></span><span>Transit<span className="brand-light">OS</span></span><small>OPERATIONS</small></div>
        <div className="dashboard-actions"><span className="live-pill"><i /> LIVE WORKSPACE</span><button className="dashboard-button" onClick={() => void refresh()} disabled={loading}>↻ Refresh</button><button className="dashboard-button" onClick={logout}>Sign out ↗</button></div>
      </header>
      <section className="dashboard-heading"><div><div className="section-kicker">CITY TRANSIT / CONTROL ROOM</div><h1>Operations overview</h1><p>Your network at a glance. Updated automatically every 10 seconds.</p></div><div className="dashboard-date">TRANSIT OPERATIONS<br /><strong>NETWORK STATUS</strong></div></section>
      {error && <div className="error-banner">{error}</div>}
      <section className="metrics">
        <article><span>Fleet vehicles</span><strong>{vehicles.length || "—"}</strong><small>Visible to staff roles</small></article>
        <article><span>Upcoming trips</span><strong>{trips.length}</strong><small>From route service</small></article>
        <article><span>Tracked vehicles</span><strong>{positions.length}</strong><small>Latest received positions</small></article>
        <article><span>Open incidents</span><strong>{incidents.filter(i => i.status === "open").length}</strong><small>Passenger and operator reports</small></article>
      </section>
      <section className="panel">
        <div className="panel-heading"><div><div className="section-kicker">GPS FEED</div><h2>Vehicle positions</h2></div><span className="muted">{positions.length} records</span></div>
        <div className="table-wrap"><table><thead><tr><th>Vehicle</th><th>Route</th><th>Trip</th><th>Coordinates</th><th>Speed</th><th>Deviation</th></tr></thead>
          <tbody>{positions.map(p => <tr key={`${p.vehicle_id}-${p.trip_id}`}><td>#{p.vehicle_id}</td><td>{p.route_id}</td><td>{p.trip_id}</td><td>{p.latitude.toFixed(5)}, {p.longitude.toFixed(5)}</td><td>{p.speed_kph.toFixed(1)} km/h</td><td>{p.deviation_m == null ? "—" : `${p.deviation_m.toFixed(0)} m`}</td></tr>)}
          {!positions.length && <tr><td colSpan={6} className="empty">No GPS positions yet. Start the simulator after creating a route and trip.</td></tr>}</tbody></table></div>
      </section>
      <section className="two-column">
        <article className="panel"><div className="panel-heading"><div><div className="section-kicker">SERVICE PLAN</div><h2>Upcoming trips</h2></div></div>
          <div className="table-wrap"><table><thead><tr><th>Trip</th><th>Route</th><th>Vehicle</th><th>Start</th></tr></thead><tbody>
            {trips.slice(0, 8).map(t => <tr key={t.id}><td>#{t.id}</td><td>{t.route_id}</td><td>{t.vehicle_id}</td><td>{new Date(t.starts_at).toLocaleString()}</td></tr>)}
            {!trips.length && <tr><td colSpan={4} className="empty">No trips scheduled.</td></tr>}
          </tbody></table></div>
        </article>
        <article className="panel"><div className="panel-heading"><div><div className="section-kicker">REPORT A PROBLEM</div><h2>New incident</h2></div></div>
          <form className="incident-form" onSubmit={reportIncident}>
            <label>Category<select value={kind} onChange={e => setKind(e.target.value)}><option value="delay">Delay</option><option value="breakdown">Breakdown</option><option value="safety">Safety</option><option value="accessibility">Accessibility</option><option value="other">Other</option></select></label>
            <label>Description<textarea value={description} onChange={e => setDescription(e.target.value)} minLength={5} maxLength={2000} required placeholder="Describe what happened..." /></label>
            <button type="submit">Submit incident</button>
          </form>
        </article>
      </section>
      <section className="panel"><div className="panel-heading"><div><div className="section-kicker">SERVICE QUALITY</div><h2>Incident register</h2></div><span className="muted">{incidents.length} reports</span></div>
        <div className="incident-list">{incidents.map(item => <article className="incident-row" key={item.id}><div><span className={`status ${item.status}`}>{item.status}</span><strong>{item.kind}</strong><p>{item.description}</p><small>Report #{item.id} · {new Date(item.created_at).toLocaleString()}</small></div>{item.status === "open" && canResolve(token) && <button className="dashboard-button" onClick={() => void resolveIncident(item.id)}>Resolve</button>}</article>)}
          {!incidents.length && <p className="empty">No incidents reported.</p>}</div>
      </section>
      <footer className="dashboard-footer">TransitOS · API gateway · {loading ? "Refreshing…" : "Connected"}</footer>
    </main>
  );
}
