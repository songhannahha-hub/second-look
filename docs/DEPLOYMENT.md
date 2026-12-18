# Offline demonstration container

The service requires Python, local DuckDB files and transactional state. Static hosting alone cannot serve this implementation. A single always-on managed container behind HTTPS avoids wake-up delays. A scale-to-zero instance costs less at low traffic but loses in-memory sessions and may make the first visitor wait. Check provider limits and rates before selecting a plan. No host is provisioned.

Build locally with BuildKit. If a corporate proxy signs outbound connections, mount the verified system trust bundle during the build with the optional secret shown below. Never disable TLS checks.

```sh
docker build -t second-look:offline .
# With a managed CA on Debian or Ubuntu
docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -t second-look:offline .
```

After separate publication approval, configure one replica and one worker, internal port 8080, health path /health and DEMO_HOST set to the exact external hostname without a scheme or port. Terminate TLS upstream and preserve Host and Origin. Do not inject provider credentials. Disable outbound traffic. No login is required.

The non-root image copies an allowlisted subset of the checkout. It excludes answer keys, held-out conversations, traces and databases. The app disables the paid reader regardless of environment. Secure, HttpOnly, same-site cookies select an isolated in-memory database for each browser. Tabs in that browser share the same sandbox. The service rejects foreign writes and expires sessions after 30 minutes. Capacity is 24 sessions per process and 600 requests per session. Restarts discard everything. These are demo limits, not capacity measurements.

Before going live, configure request-size and rate limits at the edge, disable body logging, check memory under load, review image dependencies and confirm secure cookies in two separate browsers. In A, approve and hold stock. Check B's capacity is unchanged. Exercise all four conditions in B. Verify the Claude option stays disabled, test expiry and restart, and verify held-out files return no data. Keep the last tested image digest for rollback. No external orders or customer data belong here.
