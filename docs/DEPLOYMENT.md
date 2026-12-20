# Deploy the public portfolio demo

The [Render Blueprint](../render.yaml) provisions one Docker web service on the Free plan. A Python process handles the scenarios and keeps approvals in a private SQLite database per browser. The included DuckDB tables provide synthetic inventory. A static file server alone cannot run the order desk.

## Published service

[Open Second Look](https://second-look-5gdy.onrender.com/) · [Chromium verification](https://github.com/songhannahha-hub/second-look/actions/runs/50572670019) · [Deployed revision](https://github.com/songhannahha-hub/second-look/commit/4406fc841e3792808568a14cb49fe12a6168d648)

Use the existing Render service for updates. The steps below are for a fresh deployment.

## First deployment

1. Open [the Render Blueprint for Second Look](https://dashboard.render.com/blueprint/new?repo=https%3A%2F%2Fgithub.com%2Fsonghannahha-hub%2Fsecond-look). The owner signs in and connects this repository if prompted. Visitors need no account.
2. Select `main` and `render.yaml`. Check the proposed resources. Apply only if Render shows one **Free** web service and no charges. Do not add a payment method, paid disk, database, API key or shared environment group. The server reads the exact `RENDER_EXTERNAL_HOSTNAME` that Render supplies. The service listens on port 8080. The health check is `/health`.
3. Wait for Live. Use the assigned public HTTPS address, which can include a generated suffix. Free instances can sleep after inactivity. The first visit after sleep can take longer and a restart clears temporary sessions.
4. Run [Verify public demo](https://github.com/songhannahha-hub/second-look/actions/workflows/demo.yml) on `main` with the public URL. Confirm anonymous access in two clean Chromium contexts, the served asset hashes, all 104 switches across the 26 interactive cases, all six saved reports and session isolation. The workflow saves desktop, mobile and results screenshots. It does not call a model or publish a service.
5. Link the verified address from the README. For future releases, deploy a green revision manually and repeat the browser check. Automatic application deploys are off. Review Blueprint changes separately. Roll back to the last verified release if checks fail.

## Public boundaries

The image runs as a non-root user. Its allowlist excludes the live Claude module, Anthropic SDK, credentials, held-out conversations, reference answers, raw model outputs and developer files. The results tab reads the verified aggregate reports. Offline rules and SQL power the interactive cases. Visitors cannot message customers or change inventory outside the sandbox.

Only immutable stock query rows are shared. A secure, HTTP-only, same-site cookie identifies one browser's private session. Tabs in the same browser share that session. Foreign writes are refused. The server accepts at most 32 KiB per write, six concurrent API requests per session, 600 API requests per session and 24 active sessions per worker. Sessions expire after 30 minutes. Use one worker and one instance. These limits are safeguards for a portfolio demo. Use only fictional input.

## Local verification

Build with BuildKit. If the network signs connections with a managed CA, add `--secret id=ca,src=/etc/ssl/certs/ca-certificates.crt` to the build. Use a trusted local TLS proxy that preserves Host and Origin for browser checks.

```sh
docker build -t second-look:portfolio .
docker run --rm --read-only --tmpfs /tmp -p 127.0.0.1:8146:8080 \
  -e DEMO_HOST=localhost second-look:portfolio
# With https://localhost forwarding to 127.0.0.1:8146
python scripts/check_demo.py https://localhost
```

For an ordinary offline development session use `make demo`. The public configuration deliberately requires HTTPS for its session cookie.
