# ArkQuorum

`ArkQuorum` is a standalone GenLayer Intelligent Contract (`GenVM v0.4.0`) that coordinates **multi-cloud Point-in-Time-Recovery (PITR) disaster-recovery quorums** across independent custodian operators, with **anti-monoculture engine diversity enforcement** and **permissionless watchtower drift challenges**.

Off-chain state archivers, rollup data-availability indexers, solver orderbooks, and RWA custody registries rely on managed cloud databases (`Cloudflare D1`, `Neon Postgres`, `Render Postgres`, `Turso Cloud`). Two operational failure modes threaten off-chain state recoverability:

1. **Single-vendor monoculture**: Every replica runs on the same managed database vendor, allowing one control-plane incident or billing/tier policy change to take down all replicas simultaneously.
2. **Unverified PITR caps and silent vendor drift**: Operators overclaim retention beyond their cloud plan's hard history ceiling (for example claiming 7-day PITR on a Free or Hobby plan capped at 0 hours, 6 hours, or 3 days), under-provision against incident detection lag (`min_clean_rpo_hours + detection_lag_hours`), or lose coverage when a vendor shrinks plan history limits.

`ArkQuorum` solves both problems without trusting caller-supplied URLs or single-model arithmetic.

---

## Live Studionet Deployment

- **Network**: GenLayer Studio (`Studionet`, Chain ID `61999`, RPC `https://studio.genlayer.com/api`)
- **Contract Address**: [`0xAAEeB2De5e610e9637E3715a9873F806a1F9ed6b`](https://explorer-studio.genlayer.com/address/0xAAEeB2De5e610e9637E3715a9873F806a1F9ed6b)
- **Governor**: `0x1C95Ba0bC5EccCe362eaEb8aD5aD5F60B9604d4f`
- **Custodian 1 (`cloudflare_d1:paid`)**: `0xb667a186714465Bc5F5D1f46bF34b98B6A0870E5`
- **Custodian 2 (`render_pg:free` -> `turso:scaler`)**: `0xc33b50d0Ef285285cB0cB8185ABBE283B0C35C81`
- **On-Chain Evidence Manifest**: [`evidence/studio_deployment.json`](evidence/studio_deployment.json)

| # | Call / Step | Sender Role | Result | Consensus | Transaction |
| --- | --- | --- | --- | --- | --- |
| 1 | Deploy `ArkQuorum` | Governor | `SUCCESS` | `MAJORITY_AGREE` | [`0x0c8fca5e...`](https://explorer-studio.genlayer.com/tx/0x0c8fca5e1d080882cef7b674b496a5832bfed622e9678ab1f0061b7ca7feb488) |
| 2 | `create_vault_policy("l2-state-archive", 2, True, 120, 48)` | Governor | `policy_id = 1` (`168h` req) | `MAJORITY_AGREE` | [`0x0d4198b6...`](https://explorer-studio.genlayer.com/tx/0x0d4198b626916ad2328346faafd14524cdc4cfe11bd33b73ef4721116539c242) |
| 3 | `enroll_custodian_seat(1, "cloudflare_d1", "paid", 360)` | Custodian 1 | `seat_id = 1` | `MAJORITY_AGREE` | [`0xaa9d9d38...`](https://explorer-studio.genlayer.com/tx/0xaa9d9d3880f3593d172b86c96c75bd7281c78015c5b30793cc974f17965ba49d) |
| 4 | `attest_seat(1, 1)` (live Cloudflare D1 docs -> `30 DAYS` = `720h`) | Custodian 1 | `"VERIFIED_ELIGIBLE"` (`1/2` seats -> `RECRUITING`) | `MAJORITY_AGREE` | [`0x03de5689...`](https://explorer-studio.genlayer.com/tx/0x03de5689f503b64093097f1b8df6eb70ee8806e46777ef9c18f657ddec346002) |
| 5 | `enroll_custodian_seat(1, "render_pg", "free", 168)` | Custodian 2 | `seat_id = 2` | `MAJORITY_AGREE` | [`0x2709c52f...`](https://explorer-studio.genlayer.com/tx/0x2709c52f8f5c77ab626fe71055290889f50a038d2f92d2f6a640509c09be589a) |
| 6 | `attest_seat(1, 2)` (live Render Postgres docs -> no Free recovery) | Custodian 2 | `"PITR_UNSUPPORTED"` (`REJECTED_POLICY`) | `MAJORITY_AGREE` | [`0x1bcf33d8...`](https://explorer-studio.genlayer.com/tx/0x1bcf33d8c7687620cd8151bfcc67f858dcf4bb055fcc980cf994d05349e91b1c) |
| 7 | `reconfigure_seat(1, 2, "turso", "scaler", 360)` | Custodian 2 | `"UNATTESTED"` | `MAJORITY_AGREE` | [`0x2f44b339...`](https://explorer-studio.genlayer.com/tx/0x2f44b339bd20d83f09a071c0634b48258a66fa758cc508f874ba069c38ab879a) |
| 8 | `attest_seat(1, 2)` (live Turso Cloud docs -> `30 DAYS` = `720h`) | Custodian 2 | `"VERIFIED_ELIGIBLE"` (`2/2` seats -> `QUORUM_ACTIVE`) | `MAJORITY_AGREE` | [`0x4487b5c8...`](https://explorer-studio.genlayer.com/tx/0x4487b5c8f654cae9ffa3076cb819f697609cec890069ccbb5807452c051fe6a3) |

---

## Why GenLayer

An EVM smart contract cannot read live cloud provider documentation to verify whether `render_pg:free` disables recovery completely, whether `neon_pg:free` caps instant restore history at `6 hours` while `launch` reaches `7 days`, or whether `turso:scaler` and `cloudflare_d1:paid` provide `30 days` of continuous PITR. Conversely, delegating full quorum eligibility to an LLM alone risks hour/day conversion mistakes, missed `min_clean_rpo_hours + detection_lag_hours` arithmetic, or prompt injection.

`ArkQuorum` separates responsibilities strictly:

- **Consensus Web Extraction (`gl.vm.run_nondet`)**: Leader and validator nodes fetch immutable official vendor documentation URLs (`CANONICAL_ENGINES`), extract `(status, supports_pitr, max_value, max_unit, quote)` for the target `(engine_id, tier_id)`, and deterministically verify that the verbatim quote appears in cleaned `<main>` page text with standalone tier, numeric, and unit/unavailability cues.
- **Deterministic Quorum & Watchtower Engine (outside `run_nondet`)**: Pure Python normalizes `HOURS` and `DAYS` into exact hours, enforces anti-monoculture distinct-engine rules, checks `configured_window_hours` against both the vendor's hard plan cap (`OVERCLAIMED_PLAN_CAP`) and `min_clean_rpo_hours + detection_lag_hours` (`WINDOW_SHORTFALL`), aggregates `ATTESTED_ACTIVE` seats into `QUORUM_ACTIVE`, and credits permissionless watchtowers (`watchtower_points`) when upstream vendor drift quarantines an active seat (`DEGRADED_DRIFT`).

---

## Security & Anti-Spoofing Architecture

1. **Zero Source-URL Spoofing (`CANONICAL_ENGINES`)**: Callers never supply URLs. Every `(engine_id, tier_id)` resolves to a hardcoded official HTTPS documentation URL (`cloudflare_d1`, `neon_pg`, `render_pg`, `turso`).
2. **Zero Caller Strings in LLM Prompts**: `policy_tag` is validated as `[a-z0-9][a-z0-9._-]{1,47}` for on-chain indexing and is never interpolated into `_build_extraction_prompt`.
3. **Three-Role Separation & Anti-Monoculture**:
   - `governor` defines the vault's recovery policy (`required_seats`, `distinct_engines_required`, `min_clean_rpo_hours`, `detection_lag_hours`) and cannot enroll as a custodian on their own policy.
   - Distinct `custodian` wallets (`2..4` seats) enroll on distinct cloud database engines when `distinct_engines_required=True`, reconfigure rejected/quarantined seats in-place, or release seats to recycle engine slots.
   - Independent `watchtower` challengers audit `ATTESTED_ACTIVE` seats via `challenge_seat_drift`; custodians cannot farm `watchtower_points` by challenging their own seats, and transient HTTP `5xx`/`429` outages never evict healthy seats.
4. **Byzantine-Leader Validator (`validator_fn`)**:
   - Rejects non-dict payloads, `bool`-as-`int` confusion (`type(v) is int`), and non-zero smuggled fields in `UNCLEAR` or `ERROR` payloads.
   - Independently re-fetches the canonical vendor URL, verifies verbatim normalized quote grounding + standalone tier keyword + numeric/word value + unit/negation cues, and requires semantic agreement on `(status, supports_pitr, vendor_max_hours)` while permitting distinct valid quotes or equivalent `1 DAY` vs `24 HOURS` representations.

---

## Canonical Cloud Engines & Tiers

| `engine_id` | Engine Name | Official Documentation URL | Allowed `tier_id`s |
| --- | --- | --- | --- |
| `cloudflare_d1` | Cloudflare D1 | `https://developers.cloudflare.com/d1/reference/time-travel/` | `free`, `paid` |
| `neon_pg` | Neon Postgres | `https://neon.com/docs/postgres/backup-restore/history-window` | `free`, `launch`, `scale` |
| `render_pg` | Render Postgres | `https://render.com/docs/postgresql-backups` | `free`, `hobby`, `pro` |
| `turso` | Turso Cloud | `https://docs.turso.tech/features/point-in-time-recovery` | `free`, `developer`, `scaler`, `pro` |

---

## Contract Methods (`16` Total: `7` Write, `9` View)

### Write Methods
- `create_vault_policy(policy_tag, required_seats, distinct_engines_required, min_clean_rpo_hours, detection_lag_hours) -> int`
- `enroll_custodian_seat(policy_id, engine_id, tier_id, configured_window_hours) -> int`
- `reconfigure_seat(policy_id, seat_id, engine_id, tier_id, configured_window_hours) -> str`
- `attest_seat(policy_id, seat_id) -> str`
- `challenge_seat_drift(policy_id, seat_id) -> str`
- `release_seat(policy_id, seat_id) -> str`
- `close_vault_policy(policy_id) -> str`

### View Methods
- `protocol_spec() -> dict`
- `list_canonical_engines() -> dict`
- `get_policy(policy_id) -> dict`
- `get_seat(seat_id) -> dict`
- `list_policy_seats(policy_id) -> list[dict]`
- `get_audit(audit_id) -> dict`
- `is_quorum_ready(policy_id) -> bool`
- `get_watchtower_points(addr) -> int`
- `get_counts() -> dict`

---

## Local Verification

```bash
pip install -r requirements.txt
genvm-lint check contracts/arkquorum.py
genvm-lint typecheck contracts/arkquorum.py
pytest -v tests/direct/test_arkquorum.py
```
