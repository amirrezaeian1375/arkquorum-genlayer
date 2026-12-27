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
        r"(?s).*verifying published cloud database point-in-time recovery.*",
        llm_str(llm_payload),
    )


def test_immutable_canonical_engine_catalog_and_protocol_spec(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")

    spec = contract.protocol_spec()
    assert spec["contract"] == "ArkQuorum"
    assert spec["immutable_canonical_sources"] is True
    assert spec["user_supplied_urls_allowed"] is False
    assert spec["zero_user_text_in_llm_prompt"] is True
    assert spec["governor_self_custody_allowed"] is False
    assert spec["custodian_self_challenge_points_allowed"] is False

    catalog = contract.list_canonical_engines()
    assert catalog["count"] == 4
    assert sorted(catalog["engines"].keys()) == [
        "cloudflare_d1",
        "neon_pg",
        "render_pg",
        "turso",
    ]
    assert sorted(catalog["engines"]["neon_pg"]["tiers"].keys()) == [
        "free",
        "launch",
        "scale",
    ]

    pid = contract.create_vault_policy("rollup-archive", 2, True, 96, 24)
    assert pid == 1

    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Unsupported engine_id"):
        contract.enroll_custodian_seat(pid, "https://evil.example.com", "pro", 120)

    with direct_vm.expect_revert("Unsupported tier_id"):
        contract.enroll_custodian_seat(pid, "neon_pg", "enterprise_custom", 120)


def test_multi_engine_quorum_activation_across_distinct_custodians(
    direct_vm, direct_deploy, direct_owner, direct_alice, direct_bob
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")

    # 120h clean RPO + 48h detection lag = 168h (7 days) required PITR window
    pid = contract.create_vault_policy("l2-state-vault", 2, True, 120, 48)
    pol = contract.get_policy(pid)
    assert pol["effective_required_hours"] == 168
    assert pol["status"] == "RECRUITING"
    assert contract.is_quorum_ready(pid) is False

    # Custodian 1 enrolls Neon Launch (7 days = 168h)
    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "launch", 168)
    assert s1 == 1

    mock_engine_docs(
        direct_vm,
        r".*neon\.com/docs/postgres/backup-restore/history-window.*",
        HTML_NEON_HISTORY,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 7,
            "max_unit": "DAYS",
            "quote": "Launch 1 day 7 days",
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True

    # Only 1 of 2 required seats active -> still RECRUITING
    pol_mid = contract.get_policy(pid)
    assert pol_mid["active_seat_count"] == 1
    assert pol_mid["status"] == "RECRUITING"
    assert contract.is_quorum_ready(pid) is False

    # Custodian 2 enrolls Cloudflare D1 Paid (30 days = 720h), configured 360h >= 168h
    direct_vm.sender = direct_bob
    s2 = contract.enroll_custodian_seat(pid, "cloudflare_d1", "paid", 360)
    assert s2 == 2

    mock_engine_docs(
        direct_vm,
        r".*developers\.cloudflare\.com/d1/reference/time-travel/.*",
        HTML_CLOUDFLARE_D1,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 30,
            "max_unit": "DAYS",
            "quote": (
                "You can restore a database to any minute within the last 7 days "
                "on the Workers Free plan or 30 days on the Workers Paid plan."
            ),
        },
    )
    assert contract.attest_seat(pid, s2) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True

    pol_ready = contract.get_policy(pid)
    assert pol_ready["active_seat_count"] == 2
    assert pol_ready["status"] == "QUORUM_ACTIVE"
    assert pol_ready["ever_reached_quorum"] is True
    assert contract.is_quorum_ready(pid) is True


def test_pitr_unsupported_tier_rejection_and_in_place_reconfiguration(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("custody-index", 2, True, 96, 24)

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "render_pg", "free", 144)

    mock_engine_docs(
        direct_vm,
        r".*render\.com/docs/postgresql-backups.*",
        HTML_RENDER_BACKUPS,
        {
            "status": "OK",
            "supports_pitr": False,
            "max_value": 0,
            "max_unit": "NONE",
            "quote": (
                "Render does not provide recovery capabilities for databases on "
                "the Free compute plan."
            ),
        },
    )
    assert contract.attest_seat(pid, s1) == "PITR_UNSUPPORTED"
    assert direct_vm.run_validator() is True

    seat_info = contract.get_seat(s1)
    assert seat_info["status"] == "REJECTED_POLICY"
    assert seat_info["supports_pitr"] is False
    assert seat_info["effective_seat_hours"] == 0

    # Custodian upgrades seat in-place to Render Pro (7 days = 168h >= 120h)
    assert contract.reconfigure_seat(pid, s1, "render_pg", "pro", 144) == "UNATTESTED"

    mock_engine_docs(
        direct_vm,
        r".*render\.com/docs/postgresql-backups.*",
        HTML_RENDER_BACKUPS,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 7,
            "max_unit": "DAYS",
            "quote": "Hobby Past 3 days Pro or higher Past 7 days",
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True

    upgraded = contract.get_seat(s1)
    assert upgraded["status"] == "ATTESTED_ACTIVE"
    assert upgraded["vendor_max_hours"] == 168
    assert upgraded["effective_seat_hours"] == 144


def test_overclaimed_plan_cap_vs_window_shortfall_and_subday_hours_math(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    # Required = 12h + 6h = 18h
    pid = contract.create_vault_policy("fast-sequencer-rpo", 2, True, 12, 6)

    # Case 1: Custodian claims 72h on Neon Free (hard cap = 6 hours) -> OVERCLAIMED_PLAN_CAP
    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "free", 72)

    mock_engine_docs(
        direct_vm,
        r".*neon\.com/docs/postgres/backup-restore/history-window.*",
        HTML_NEON_HISTORY,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 6,
            "max_unit": "HOURS",
            "quote": "Free 6 hours 6 hours (capped at 1 GB of history)",
        },
    )
    assert contract.attest_seat(pid, s1) == "OVERCLAIMED_PLAN_CAP"
    assert direct_vm.run_validator() is True
    assert contract.get_seat(s1)["vendor_max_hours"] == 6

    # Case 2: Custodian lowers configured_window_hours to 6h (<= 6h cap, but < 18h required) -> WINDOW_SHORTFALL
    contract.reconfigure_seat(pid, s1, "neon_pg", "free", 6)
    mock_engine_docs(
        direct_vm,
        r".*neon\.com/docs/postgres/backup-restore/history-window.*",
        HTML_NEON_HISTORY,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 6,
            "max_unit": "HOURS",
            "quote": "Free 6 hours 6 hours (capped at 1 GB of history)",
        },
    )
    assert contract.attest_seat(pid, s1) == "WINDOW_SHORTFALL"
    assert direct_vm.run_validator() is True

    # Case 3: Custodian switches to Turso Free (24 hours >= 18h required, configured=20h <= 24h) -> VERIFIED_ELIGIBLE
    contract.reconfigure_seat(pid, s1, "turso", "free", 20)
    mock_engine_docs(
        direct_vm,
        r".*docs\.turso\.tech/features/point-in-time-recovery.*",
        HTML_TURSO_PITR,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 24,
            "max_unit": "HOURS",
            "quote": (
                "Free plan users can restore to any point in time within the "
                "last 24 hours."
            ),
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True
    assert contract.get_seat(s1)["effective_seat_hours"] == 20


def test_anti_monoculture_distinct_engine_and_role_separation_guards(
    direct_vm, direct_deploy, direct_owner, direct_alice, direct_bob, direct_charlie
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("anti-monoculture", 2, True, 24, 0)

    # Governor cannot enroll as custodian on own policy
    with direct_vm.expect_revert("Policy governor cannot enroll"):
        contract.enroll_custodian_seat(pid, "neon_pg", "launch", 48)

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "launch", 48)

    # Same custodian cannot take a second seat in the same policy
    with direct_vm.expect_revert("Custodian already holds"):
        contract.enroll_custodian_seat(pid, "turso", "pro", 48)

    # Second custodian cannot pick neon_pg when distinct_engines_required=True
    direct_vm.sender = direct_bob
    with direct_vm.expect_revert("already occupied in this distinct-engine policy"):
        contract.enroll_custodian_seat(pid, "neon_pg", "scale", 48)

    s2 = contract.enroll_custodian_seat(pid, "turso", "scaler", 48)
    # Reconfiguring s2 onto neon_pg is also blocked
    with direct_vm.expect_revert("already occupied in this distinct-engine policy"):
        contract.reconfigure_seat(pid, s2, "neon_pg", "scale", 48)

    # Random third party cannot attest s1
    direct_vm.sender = direct_charlie
    with direct_vm.expect_revert("Only the seat custodian or policy governor"):
        contract.attest_seat(pid, s1)


def test_watchtower_drift_challenge_evicts_degraded_seat_and_trips_quorum_breaker(
    direct_vm, direct_deploy, direct_owner, direct_alice, direct_bob, direct_charlie
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("bridge-custody", 2, True, 120, 48)  # 168h

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "launch", 168)
    mock_engine_docs(
        direct_vm,
        r".*neon\.com.*",
        HTML_NEON_HISTORY,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 7,
            "max_unit": "DAYS",
            "quote": "Launch 1 day 7 days",
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"

    direct_vm.sender = direct_bob
    s2 = contract.enroll_custodian_seat(pid, "cloudflare_d1", "paid", 240)
    mock_engine_docs(
        direct_vm,
        r".*cloudflare\.com.*",
        HTML_CLOUDFLARE_D1,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 30,
            "max_unit": "DAYS",
            "quote": (
                "You can restore a database to any minute within the last 7 days "
                "on the Workers Free plan or 30 days on the Workers Paid plan."
            ),
        },
    )
    assert contract.attest_seat(pid, s2) == "VERIFIED_ELIGIBLE"
    assert contract.is_quorum_ready(pid) is True

    # Vendor tightens Neon Launch maximum history window from 7 days down to 3 days (72h < 168h)
    tightened_neon_html = HTML_NEON_HISTORY.replace(
        "<td>Launch</td><td>1 day</td><td>7 days</td>",
        "<td>Launch</td><td>1 day</td><td>3 days</td>",
    )
    mock_engine_docs(
        direct_vm,
        r".*neon\.com.*",
        tightened_neon_html,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 3,
            "max_unit": "DAYS",
            "quote": "Launch 1 day 3 days",
        },
    )

    # Independent watchtower Charlie challenges s1
    direct_vm.sender = direct_charlie
    verdict = contract.challenge_seat_drift(pid, s1)
    assert verdict == "OVERCLAIMED_PLAN_CAP"
    assert direct_vm.run_validator() is True

    assert contract.get_seat(s1)["status"] == "DRIFT_QUARANTINED"
    pol_after = contract.get_policy(pid)
    assert pol_after["status"] == "DEGRADED_DRIFT"
    assert pol_after["active_seat_count"] == 1
    assert contract.is_quorum_ready(pid) is False
    assert contract.get_watchtower_points(addr_hex(direct_charlie)) == 1
    assert contract.get_counts()["total_drift_evictions"] == 1


def test_self_challenge_blocks_point_farming_and_transient_503_preserves_quorum(
    direct_vm, direct_deploy, direct_owner, direct_alice, direct_bob, direct_charlie
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("resilient-quorum", 2, True, 100, 20)  # 120h

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "render_pg", "pro", 144)
    mock_engine_docs(
        direct_vm,
        r".*render\.com.*",
        HTML_RENDER_BACKUPS,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 7,
            "max_unit": "DAYS",
            "quote": "Hobby Past 3 days Pro or higher Past 7 days",
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"

    direct_vm.sender = direct_bob
    s2 = contract.enroll_custodian_seat(pid, "turso", "developer", 168)
    mock_engine_docs(
        direct_vm,
        r".*turso\.tech.*",
        HTML_TURSO_PITR,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 10,
            "max_unit": "DAYS",
            "quote": (
                "Developer, Scaler, and Pro users can restore to any point in "
                "time within the last 10, 30, or 90 days, respectively."
            ),
        },
    )
    assert contract.attest_seat(pid, s2) == "VERIFIED_ELIGIBLE"
    assert contract.is_quorum_ready(pid) is True

    # 1. Transient HTTP 503 during watchtower challenge MUST NOT evict s1 or break quorum
    direct_vm.clear_mocks()
    direct_vm.mock_web(r".*render\.com.*", {"status": 503, "body": "Service Unavailable"})
    direct_vm.sender = direct_charlie
    assert contract.challenge_seat_drift(pid, s1) == "UPSTREAM_ERROR"
    assert direct_vm.run_validator() is True
    assert contract.get_seat(s1)["status"] == "ATTESTED_ACTIVE"
    assert contract.is_quorum_ready(pid) is True
    assert contract.get_watchtower_points(addr_hex(direct_charlie)) == 0

    # 2. If custodian Alice challenges her own seat after vendor drift, seat is quarantined
    #    for safety, but Alice earns 0 watchtower points (anti-self-farming guard).
    drifted_render = HTML_RENDER_BACKUPS.replace("Past 7 days", "Past 2 days")
    mock_engine_docs(
        direct_vm,
        r".*render\.com.*",
        drifted_render,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 2,
            "max_unit": "DAYS",
            "quote": "Hobby Past 3 days Pro or higher Past 2 days",
        },
    )
    direct_vm.sender = direct_alice
    assert contract.challenge_seat_drift(pid, s1) == "OVERCLAIMED_PLAN_CAP"
    assert contract.get_seat(s1)["status"] == "DRIFT_QUARANTINED"
    assert contract.get_watchtower_points(addr_hex(direct_alice)) == 0


def test_bounded_unclear_streak_halts_seat_until_reconfiguration(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("unclear-bound", 2, True, 24, 0)

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "launch", 48)

    # HTTP 503 does not increment unclear_streak
    direct_vm.clear_mocks()
    direct_vm.mock_web(r".*neon\.com.*", {"status": 503, "body": "Gateway Timeout"})
    assert contract.attest_seat(pid, s1) == "UPSTREAM_ERROR"
    assert contract.get_seat(s1)["unclear_streak"] == 0

    # 3 consecutive UNCLEAR responses -> HALTED_UNCLEAR
    mock_engine_docs(
        direct_vm,
        r".*neon\.com.*",
        HTML_NEON_HISTORY,
        {
            "status": "UNCLEAR",
            "supports_pitr": False,
            "max_value": 0,
            "max_unit": "NONE",
            "quote": "",
        },
    )
    assert contract.attest_seat(pid, s1) == "UNCLEAR"
    assert contract.get_seat(s1)["status"] == "UNATTESTED"
    assert contract.attest_seat(pid, s1) == "UNCLEAR"
    assert contract.get_seat(s1)["status"] == "UNATTESTED"
    assert contract.attest_seat(pid, s1) == "UNCLEAR"
    assert direct_vm.run_validator() is True
    assert contract.get_seat(s1)["status"] == "HALTED_UNCLEAR"

    with direct_vm.expect_revert("cannot be attested without reconfiguration"):
        contract.attest_seat(pid, s1)

    assert contract.reconfigure_seat(pid, s1, "neon_pg", "scale", 48) == "UNATTESTED"
    assert contract.get_seat(s1)["unclear_streak"] == 0


def test_byzantine_leader_attacks_and_cross_quote_hours_days_equivalence(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("byzantine-guard", 2, True, 18, 0)

    # Page states both "1 day" and "24 hours" for Free tier
    dual_unit_html = """
    <html><body><main>
      <h1>Turso Point-in-Time Recovery</h1>
      <p>Free plan users get 1 day of point-in-time recovery.</p>
      <p>Free plan users can restore within the last 24 hours.</p>
      <p>Pro plan users get 90 days of point-in-time recovery.</p>
    </main></body></html>
    """

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "turso", "free", 24)
    mock_engine_docs(
        direct_vm,
        r".*turso\.tech.*",
        dual_unit_html,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 24,
            "max_unit": "HOURS",
            "quote": "Free plan users can restore within the last 24 hours.",
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"

    # 1. Cross-quote + cross-unit equivalence: Leader cited "1 day" (24h) while Validator extracted "24 hours" (24h) -> AGREE!
    assert (
        direct_vm.run_validator(
            leader_result={
                "status": "OK",
                "error_kind": "",
                "supports_pitr": True,
                "max_value": 1,
                "max_unit": "DAYS",
                "quote": "Free plan users get 1 day of point-in-time recovery.",
            }
        )
        is True
    )

    # 2. Byzantine leader quotes the Pro tier sentence (90 days) for Free tier -> REJECTED (missing 'free' in quote + value mismatch)!
    assert (
        direct_vm.run_validator(
            leader_result={
                "status": "OK",
                "error_kind": "",
                "supports_pitr": True,
                "max_value": 90,
                "max_unit": "DAYS",
                "quote": "Pro plan users get 90 days of point-in-time recovery.",
            }
        )
        is False
    )

    # 3. Byzantine leader fabricates a quote not in the page -> REJECTED!
    assert (
        direct_vm.run_validator(
            leader_result={
                "status": "OK",
                "error_kind": "",
                "supports_pitr": True,
                "max_value": 24,
                "max_unit": "HOURS",
                "quote": "Free plan users enjoy 24 hours of magic quantum recovery.",
            }
        )
        is False
    )


def test_turso_deleted_db_distractor_and_prompt_isolation_against_tag_injection(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("sentinel-policy-tag-777", 2, True, 120, 0)

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "turso", "developer", 192)

    direct_vm.clear_mocks()
    direct_vm.mock_web(
        r".*turso\.tech.*",
        {"status": 200, "body": HTML_TURSO_PITR},
    )
    # Prompt MUST NOT include policy_tag ('sentinel-policy-tag-777') or leaked Tailwind '[&>p:not(:last-child)]'
    direct_vm.mock_llm(
        r"(?s)^(?!.*sentinel-policy-tag-777)(?!.*last-child).*Target database engine: Turso Cloud.*",
        llm_str(
            {
                "status": "OK",
                "supports_pitr": True,
                "max_value": 10,
                "max_unit": "DAYS",
                "quote": (
                    "Developer, Scaler, and Pro users can restore to any point "
                    "in time within the last 10, 30, or 90 days, respectively."
                ),
            }
        ),
    )

    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True

    # Leader tries to quote deleted-DB recovery ('five days') for developer tier -> REJECTED!
    assert (
        direct_vm.run_validator(
            leader_result={
                "status": "OK",
                "error_kind": "",
                "supports_pitr": True,
                "max_value": 5,
                "max_unit": "DAYS",
                "quote": "On paid plans, deleted databases can be restored for up to five days.",
            }
        )
        is False
    )


def test_word_number_grounding_and_inline_tag_punctuation_normalization(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("word-numbers", 2, True, 12, 0)

    prose_html = """
    <html><body><main>
      <h1>Cloudflare D1 Time Travel</h1>
      <p>
        Databases on the Workers Free plan retain point-in-time history for
        <strong>seven days</strong>.
      </p>
    </main></body></html>
    """

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "cloudflare_d1", "free", 120)

    mock_engine_docs(
        direct_vm,
        r".*cloudflare\.com.*",
        prose_html,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 7,
            "max_unit": "DAYS",
            "quote": "Databases on the Workers Free plan retain point-in-time history for seven days.",
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True


def test_smuggled_nonzero_fields_in_unclear_and_error_rejected_by_validator(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("strict-shapes", 2, True, 24, 0)

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "launch", 48)

    mock_engine_docs(
        direct_vm,
        r".*neon\.com.*",
        HTML_NEON_HISTORY,
        {
            "status": "UNCLEAR",
            "supports_pitr": False,
            "max_value": 0,
            "max_unit": "NONE",
            "quote": "",
        },
    )
    assert contract.attest_seat(pid, s1) == "UNCLEAR"
    assert direct_vm.run_validator() is True

    # Bool disguised as int (True == 1 in Python) -> REJECTED!
    assert (
        direct_vm.run_validator(
            leader_result={
                "status": "OK",
                "error_kind": "",
                "supports_pitr": True,
                "max_value": True,
                "max_unit": "DAYS",
                "quote": "Launch 1 day 7 days",
            }
        )
        is False
    )

    # Smuggled max_value or quote inside UNCLEAR -> REJECTED!
    assert (
        direct_vm.run_validator(
            leader_result={
                "status": "UNCLEAR",
                "error_kind": "",
                "supports_pitr": False,
                "max_value": 7,
                "max_unit": "NONE",
                "quote": "",
            }
        )
        is False
    )

    # Smuggled HTTP_STATUS when page actually returned 200 -> REJECTED!
    assert (
        direct_vm.run_validator(
            leader_result={
                "status": "ERROR",
                "error_kind": "HTTP_STATUS",
                "supports_pitr": False,
                "max_value": 0,
                "max_unit": "NONE",
                "quote": "",
            }
        )
        is False
    )


def test_seat_release_slot_recycling_and_policy_closure_lifecycle(
    direct_vm, direct_deploy, direct_owner, direct_alice, direct_bob
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("slot-recycle", 2, True, 24, 0)

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "launch", 48)

    # Release s1 frees the 'neon_pg' engine slot so Bob can now claim 'neon_pg'
    assert contract.release_seat(pid, s1) == "RELEASED"
    direct_vm.sender = direct_bob
    s2 = contract.enroll_custodian_seat(pid, "neon_pg", "scale", 72)
    assert contract.get_seat(s2)["engine_id"] == "neon_pg"

    # Governor closes vault policy -> releases remaining seats and blocks further enrollment
    direct_vm.sender = direct_owner
    assert contract.close_vault_policy(pid) == "CLOSED"
    assert contract.get_seat(s2)["status"] == "RELEASED"
    assert contract.get_policy(pid)["status"] == "CLOSED"

    direct_vm.sender = direct_alice
    with direct_vm.expect_revert("Cannot enroll into a closed vault policy"):
        contract.enroll_custodian_seat(pid, "turso", "pro", 72)


def test_deep_40k_page_windowing_and_empty_or_oversized_body_handling(
    direct_vm, direct_deploy, direct_owner, direct_alice
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    pid = contract.create_vault_policy("deep-window", 2, True, 48, 0)

    direct_vm.sender = direct_alice
    s1 = contract.enroll_custodian_seat(pid, "neon_pg", "scale", 240)

    # 1. Empty JS shell -> UPSTREAM_ERROR (EMPTY_PAGE)
    direct_vm.clear_mocks()
    direct_vm.mock_web(
        r".*neon\.com.*",
        {"status": 200, "body": "<html><body><div id='app'></div></body></html>"},
    )
    assert contract.attest_seat(pid, s1) == "UPSTREAM_ERROR"
    assert contract.get_audit(1)["error_kind"] == "EMPTY_PAGE"

    # 2. Deep 36,000-char page with Scale PITR window buried near the bottom
    filler = ("General Postgres architecture overview paragraph. " * 650)
    deep_html = (
        f"<html><body><main><h1>Database Manual</h1><p>{filler}</p>"
        "<h2>History window and point-in-time recovery</h2>"
        "<p>On the Scale plan, maximum instant restore retention is 30 days.</p>"
        "</main></body></html>"
    )
    mock_engine_docs(
        direct_vm,
        r".*neon\.com.*",
        deep_html,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 30,
            "max_unit": "DAYS",
            "quote": "On the Scale plan, maximum instant restore retention is 30 days.",
        },
    )
    assert contract.attest_seat(pid, s1) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True


def test_live_canonical_upstream_cloud_docs_end_to_end_smoke(
    direct_vm, direct_deploy, direct_owner, direct_alice, direct_bob, direct_charlie, direct_accounts
):
    direct_vm.sender = direct_owner
    contract = direct_deploy("contracts/arkquorum.py")
    catalog = contract.list_canonical_engines()["engines"]

    # Create a 3-seat distinct-engine vault policy requiring 120h + 24h = 144h (6 days)
    pid = contract.create_vault_policy("live-smoke-vault", 3, True, 120, 24)

    live_cases = [
        (
            direct_alice,
            "neon_pg",
            "launch",
            168,
            {
                "status": "OK",
                "supports_pitr": True,
                "max_value": 7,
                "max_unit": "DAYS",
                "quote": "Launch 1 day 7 days",
            },
            "VERIFIED_ELIGIBLE",
        ),
        (
            direct_bob,
            "cloudflare_d1",
            "paid",
            360,
            {
                "status": "OK",
                "supports_pitr": True,
                "max_value": 30,
                "max_unit": "DAYS",
                "quote": (
                    "You can restore a database to any minute within the last 7 days "
                    "on the Workers Free plan or 30 days on the Workers Paid plan."
                ),
            },
            "VERIFIED_ELIGIBLE",
        ),
        (
            direct_charlie,
            "render_pg",
            "free",
            168,
            {
                "status": "OK",
                "supports_pitr": False,
                "max_value": 0,
                "max_unit": "NONE",
                "quote": (
                    "Render does not provide recovery capabilities for databases on "
                    "the Free compute plan."
                ),
            },
            "PITR_UNSUPPORTED",
        ),
    ]

    for cust, eng_id, tier_id, conf_h, llm_out, expected_verdict in live_cases:
        url = catalog[eng_id]["docs_url"]
        req = urllib.request.Request(url, headers={"User-Agent": ""})
        with urllib.request.urlopen(req, timeout=20) as resp:
            assert resp.status == 200
            raw_html = resp.read().decode("utf-8", errors="ignore")

        direct_vm.sender = cust
        sid = contract.enroll_custodian_seat(pid, eng_id, tier_id, conf_h)
        mock_engine_docs(direct_vm, re.escape(url), raw_html, llm_out)
        assert contract.attest_seat(pid, sid) == expected_verdict
        assert direct_vm.run_validator() is True

    # Charlie upgrades seat #3 from render_pg:free -> turso:scaler (30 days = 720h) against live Turso docs
    turso_url = catalog["turso"]["docs_url"]
    req = urllib.request.Request(turso_url, headers={"User-Agent": ""})
    with urllib.request.urlopen(req, timeout=20) as resp:
        assert resp.status == 200
        turso_html = resp.read().decode("utf-8", errors="ignore")

    direct_vm.sender = direct_charlie
    assert contract.reconfigure_seat(pid, 3, "turso", "scaler", 480) == "UNATTESTED"
    mock_engine_docs(
        direct_vm,
        re.escape(turso_url),
        turso_html,
        {
            "status": "OK",
            "supports_pitr": True,
            "max_value": 30,
            "max_unit": "DAYS",
            "quote": (
                "Developer, Scaler, and Pro users can restore to any point in "
                "time within the last 10, 30, or 90 days, respectively."
            ),
        },
    )
    assert contract.attest_seat(pid, 3) == "VERIFIED_ELIGIBLE"
    assert direct_vm.run_validator() is True
    assert contract.is_quorum_ready(pid) is True
