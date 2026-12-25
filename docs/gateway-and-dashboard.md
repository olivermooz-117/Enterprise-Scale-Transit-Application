# API gateway and dashboard

The API gateway forwards requests under `/api/{service}/...` to the fleet,
route, tracking and passenger services. It forwards the caller's bearer token;
it does not mint or elevate credentials.

The React + TypeScript dashboard is served on port 3000 and calls only the
gateway. Login tokens are held in browser local storage for this development
dashboard. For a public production deployment, move token storage to secure,
HttpOnly, SameSite cookies and add CSRF controls.

```bash
docker compose up --build
# Dashboard: http://localhost:3000
# Gateway health: http://localhost:8080/health
```
