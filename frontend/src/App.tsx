import { FormEvent, useCallback, useEffect, useState } from "react";

type Vehicle = { id: number; registration: string; capacity: number; status: string };
type Trip = { id: number; route_id: number; vehicle_id: number; starts_at: string; ends_at: string };
type Position = { vehicle_id: number; route_id: number; trip_id: number; latitude: number; longitude: number; speed_kph: number; deviation_m: number | null; occurred_at: string };
type Incident = { id: number; kind: string; description: string; route_id: number | null; vehicle_id: number | null; status: string; created_at: string };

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

export default function App() {
  const [token, setToken] = useState(localStorage.getItem(tokenKey) || "");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [vehicles, setVehicles] = useState<Vehicle[]>([]);
  const [trips, setTrips] = useState<Trip[]>([]);
  const [positions, setPositions] = useState<Position[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [kind, setKind] = useState("delay");
  const [description, setDescription] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const refresh = useCallback(async () => {
    if (!token) return;
    setLoading(true);
    setError("");
    try {
      const [tripRows, positionRows, incidentRows] = await Promise.all([
        request<Trip[]>("/routes/trips", token),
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
    try {
      const body = new URLSearchParams({ username, password });
      const response = await fetch(`${API}/fleet/auth/token`, {
        method: "POST",
        headers: { "Content-Type": "application/x-www-form-urlencoded" },
        body,
      });
      if (!response.ok) throw new Error("Login failed. Check your credentials.");
      const data = await response.json();
      localStorage.setItem(tokenKey, data.access_token);
      setToken(data.access_token);
      setPassword("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  }

  function logout() {
    localStorage.removeItem(tokenKey);
    setToken("");
    setVehicles([]);
    setTrips([]);
    setPositions([]);
    setIncidents([]);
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
      <main className="login-shell">
        <form className="login-card" onSubmit={login}>
          <div className="eyebrow">TRANSIT OPERATIONS PLATFORM</div>
          <h1>Keep the network moving.</h1>
          <p>Sign in with your fleet platform account to view live operations and incidents.</p>
          <label>Username<input value={username} onChange={e => setUsername(e.target.value)} required autoComplete="username" /></label>
          <label>Password<input type="password" value={password} onChange={e => setPassword(e.target.value)} required autoComplete="current-password" /></label>
          {error && <p className="error">{error}</p>}
          <button type="submit">Sign in</button>
          <small>Use an account created with <code>app.create_user</code>.</small>
        </form>
      </main>
    );
  }

  return (
    <main className="shell">
      <header className="topbar">
        <div><div className="eyebrow">CITY TRANSIT / CONTROL ROOM</div><h1>Operations overview</h1></div>
        <div className="header-actions"><span className="live-dot">Live data</span><button className="secondary" onClick={() => void refresh()} disabled={loading}>Refresh</button><button className="secondary" onClick={logout}>Sign out</button></div>
      </header>
      {error && <div className="error-banner">{error}</div>}
      <section className="metrics">
        <article><span>Fleet vehicles</span><strong>{vehicles.length || "—"}</strong><small>Visible to staff roles</small></article>
        <article><span>Scheduled trips</span><strong>{trips.length}</strong><small>From route service</small></article>
        <article><span>Tracked vehicles</span><strong>{positions.length}</strong><small>Latest received positions</small></article>
        <article><span>Open incidents</span><strong>{incidents.filter(i => i.status === "open").length}</strong><small>Passenger and operator reports</small></article>
      </section>
      <section className="panel">
        <div className="panel-heading"><div><div className="eyebrow">GPS FEED</div><h2>Vehicle positions</h2></div><span className="muted">{positions.length} records</span></div>
        <div className="table-wrap"><table><thead><tr><th>Vehicle</th><th>Route</th><th>Trip</th><th>Coordinates</th><th>Speed</th><th>Deviation</th></tr></thead>
          <tbody>{positions.map(p => <tr key={`${p.vehicle_id}-${p.trip_id}`}><td>#{p.vehicle_id}</td><td>{p.route_id}</td><td>{p.trip_id}</td><td>{p.latitude.toFixed(5)}, {p.longitude.toFixed(5)}</td><td>{p.speed_kph.toFixed(1)} km/h</td><td>{p.deviation_m == null ? "—" : `${p.deviation_m.toFixed(0)} m`}</td></tr>)}
          {!positions.length && <tr><td colSpan={6} className="empty">No GPS positions yet. Start the simulator after creating a route and trip.</td></tr>}</tbody></table></div>
      </section>
      <section className="two-column">
        <article className="panel">
          <div className="panel-heading"><div><div className="eyebrow">SERVICE PLAN</div><h2>Upcoming trips</h2></div></div>
          <div className="table-wrap"><table><thead><tr><th>Trip</th><th>Route</th><th>Vehicle</th><th>Start</th></tr></thead><tbody>
            {trips.slice(0, 8).map(t => <tr key={t.id}><td>#{t.id}</td><td>{t.route_id}</td><td>{t.vehicle_id}</td><td>{new Date(t.starts_at).toLocaleString()}</td></tr>)}
            {!trips.length && <tr><td colSpan={4} className="empty">No trips scheduled.</td></tr>}
          </tbody></table></div>
        </article>
        <article className="panel">
          <div className="panel-heading"><div><div className="eyebrow">REPORT A PROBLEM</div><h2>New incident</h2></div></div>
          <form className="incident-form" onSubmit={reportIncident}>
            <label>Category<select value={kind} onChange={e => setKind(e.target.value)}><option value="delay">Delay</option><option value="breakdown">Breakdown</option><option value="safety">Safety</option><option value="accessibility">Accessibility</option><option value="other">Other</option></select></label>
            <label>Description<textarea value={description} onChange={e => setDescription(e.target.value)} minLength={5} maxLength={2000} required placeholder="Describe what happened..." /></label>
            <button type="submit">Submit incident</button>
          </form>
        </article>
      </section>
      <section className="panel">
        <div className="panel-heading"><div><div className="eyebrow">SERVICE QUALITY</div><h2>Incident register</h2></div><span className="muted">{incidents.length} reports</span></div>
        <div className="incident-list">{incidents.map(item => <article className="incident-row" key={item.id}><div><span className={`status ${item.status}`}>{item.status}</span><strong>{item.kind}</strong><p>{item.description}</p><small>Report #{item.id} · {new Date(item.created_at).toLocaleString()}</small></div>{item.status === "open" && <button className="secondary" onClick={() => void resolveIncident(item.id)}>Resolve</button>}</article>)}
          {!incidents.length && <p className="empty">No incidents reported.</p>}</div>
      </section>
      <footer>Transit Operations · API gateway · {loading ? "Refreshing…" : "Connected"}</footer>
    </main>
  );
}
