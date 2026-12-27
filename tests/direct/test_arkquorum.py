import json
import re
import urllib.request

HTML_CLOUDFLARE_D1 = """
<!doctype html>
<html>
<head>
  <title>Time Travel and backups | Cloudflare D1 docs</title>
  <script>
    window.__FAKE__ = "Workers Free plan supports 999 days of recovery";
  </script>
</head>
<body>
  <nav>Docs Directory API SDKs Changelog</nav>
  <main>
    <h1>Time Travel and backups</h1>
    <p>
      Time Travel is D1&#39;s approach to backups and point-in-time recovery.
      You can restore a database to any minute within the last 7 days on the
      Workers Free plan or 30 days on the Workers Paid plan.
    </p>
    <p>
      You do not need to enable Time Travel. It is always on.
    </p>
  </main>
</body>
</html>
"""

HTML_NEON_HISTORY = """
<!doctype html>
<html>
<head><title>History window - Neon Docs</title></head>
<body>
  <aside>Sidebar navigation links</aside>
  <main>
    <h1>History window</h1>
    <p>
      Instant restore is Neon&#39;s point-in-time recovery feature: you can roll
      a root branch&#39;s database timeline back to an earlier state without
      copying the whole database.
    </p>
    <h2>Defaults and plan limits</h2>
    <table>
      <tr><th>Plan</th><th>Default</th><th>Maximum</th></tr>
      <tr><td>Free</td><td>6 hours</td><td>6 hours (capped at 1 GB of history)</td></tr>
      <tr><td>Launch</td><td>1 day</td><td>7 days</td></tr>
      <tr><td>Scale</td><td>1 day</td><td>30 days</td></tr>
    </table>
  </main>
</body>
</html>
"""

HTML_RENDER_BACKUPS = """
<!doctype html>
<html>
<head><title>Render Postgres Recovery and Backups</title></head>
<body>
  <main>
    <h1>Render Postgres Recovery and Backups</h1>
    <p>
      Render continually backs up paid Render Postgres databases to provide
      point-in-time recovery (PITR).
    </p>
    <table>
      <tr><th>Workspace plan</th><th>Recovery window</th></tr>
      <tr><td>Hobby</td><td>Past 3 days</td></tr>
      <tr><td>Pro or higher</td><td>Past 7 days</td></tr>
    </table>
    <p>
      Render does not provide recovery capabilities for databases on the Free
      compute plan.
    </p>
    <p>
      Render retains logical backups for seven days after creation, regardless
      of your workspace plan.
    </p>
  </main>
</body>
</html>
"""

HTML_TURSO_PITR = """
<!doctype html>
<html>
<head><title>Point-in-Time Recovery - Turso</title></head>
<body>
  <main class="[&>p:not(:last-child)]:mb-4">
    <h1>Turso Cloud Point-in-Time Recovery</h1>
    <p>
      Turso supports point-in-time recovery (PITR) for databases. PITR allows
      you to restore a database to a specific point in time.
    </p>
    <p>
      Free plan users can restore to any point in time within the last
      <strong>24 hours</strong>. Developer, Scaler, and Pro users can restore
      to any point in time within the last 10, 30, or 90 days, respectively.
    </p>
    <p>
      PITR restores an existing database - it cannot bring back a database that
      was deleted. On paid plans, deleted databases can be restored for up to
      five days.
    </p>
  </main>
</body>
</html>
"""


def llm_str(payload: dict) -> str:
    return json.dumps(json.dumps(payload))


def addr_hex(raw_addr: bytes) -> str:
    return "0x" + raw_addr.hex()


def mock_engine_docs(
    direct_vm, url_pattern: str, html_body: str, llm_payload: dict
) -> None:
    direct_vm.clear_mocks()
    direct_vm.mock_web(url_pattern, {"status": 200, "body": html_body})
    direct_vm.mock_llm(
        r"(?s).*verifying published published|(?s).*verifying published cloud database point-in-time recovery.*",
        llm_str(llm_payload),
    )
