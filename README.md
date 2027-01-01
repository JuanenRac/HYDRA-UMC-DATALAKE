<!-- =============================================================================
HYDRA-UMC-DATALAKE - Time-series data lake
Copyright (C) JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
GPL-3.0-or-later - see LICENSE
============================================================================= -->

<p align="center">
  <img src="images/HYDRA_UMC_BANNER.svg" alt="HYDRA-UMC-DATALAKE banner" width="100%">
</p>

# 🗄️ HYDRA-UMC-DATALAKE

<p align="center">🇺🇸 <b>English</b> | <a href="README_spa.md">🇪🇸 Español</a> | <a href="README_fra.md">🇫🇷 Français</a> | <a href="README_ita.md">🇮🇹 Italiano</a> | <a href="README_deu.md">🇩🇪 Deutsch</a> | <a href="README_zho.md">🇨🇳 简体中文</a> | <a href="README_jpn.md">🇯🇵 日本語</a> | <a href="README_por.md">🇵🇹 Português</a></p>

### 📊 Scalable Time-Series Storage for Industrial Robotic Data

<p align="center">
  <img src="https://img.shields.io/badge/License-GPL%203.0--or--later-blue.svg" alt="GPL 3.0 or later">
  <img src="https://img.shields.io/badge/Python-3.10%2B-3776AB.svg" alt="Python">
  <img src="https://img.shields.io/badge/Storage-SQLite3-003B57.svg" alt="Storage">
  <img src="https://img.shields.io/badge/Tests-529%20passing-2ea44f.svg" alt="Tests">
  <img src="https://img.shields.io/badge/Version-0.3.1-0f6cbd.svg" alt="Version">
  <img src="https://img.shields.io/badge/Maturity-functional-0F6CBD.svg" alt="Maturity">
</p>

---

> **Safety and security status:** this ecosystem is not a certified safety system. There is no hardware E-STOP path, no firmware-enforced limits or interlocks; motion commands have moved real machines only on a 3D printer and a pick and place machine (not on a CNC or a laser), and no stop here is a safety function; firmware images are checked with CRC-32 and an Ed25519 signature, and a release build refuses the published development keys (the URTC bootloaders behind the relay no longer take a shared key: the main board verifies an Ed25519 record against a table of public keys, and an expansion board installs an image only when the main board has confirmed that exact image to it); TLS and mutual TLS are optional and off by default; no custom board has been populated or tested yet. Read the [security baseline](https://github.com/JuanenRac/HYDRA-UMC-DOCS/blob/main/docs/SECURITY_BASELINE.md) and the [threat model](https://github.com/JuanenRac/HYDRA-UMC-DOCS/blob/main/docs/THREAT_MODEL.md) before relying on any statement here for the safety of a person.

---

## 📋 At a glance

| | |
|---|---|
| Version | `0.3.1` |
| Maturity | Functional |
| Tests | 529 (`python -m pytest -q tests`) |
| Stack | Python / sqlite3 / http.server (ThreadingHTTPServer) / pytest |
| Target | The Raspberry Pi CM5 of a HYDRA-UMC cell |
| On real hardware | Not applicable: nothing here runs on hardware |

**Jump to:** [Overview](#-overview) · [Architecture](#-architecture) · [Features](#-features) · [Security & Safety](#-security--safety) · [Interfaces](#-interfaces) · [Configuration](#-configuration) · [Quick start](#-quick-start) · [Testing](#-testing) · [Troubleshooting](#-troubleshooting) · [Repository Structure](#-repository-structure) · [Related Projects](#-related-projects)

## 🚦 Project status

Each line is one part of this repository and the light says how far it is today. It is written from what the repository can show (tests, builds, runs), not from what is planned.

🟢 Done and verified · 🟡 Works, with known limits · 🟠 Partly done or not verified yet · 🔴 Not done or not working · ⚪ Not applicable

| Area | State | What it means here |
|---|---|---|
| Software | 🟡 | Works for its main purpose; the honesty check of this README lists what is still missing |
| Tests | 🟢 | 529 automated tests, run on every change |
| Real hardware | ⚪ | Not applicable: nothing here runs on hardware |
| Interface and protocols | 🟡 | The routes or messages it offers are documented and tested with a client; not every client has used them yet |
| Integration | 🟡 | It runs together with the other services on the CM5 test bench and its messages follow the shared contracts of the SDK |
| Security | 🟡 | Access control, input limits or signatures are implemented and tested on a computer; nobody outside the project has reviewed them |
| Deployment | 🟡 | Installed as a service on the CM5 test bench with its installer and unit; restarted on every update |
| Operation | 🟡 | Exposes /metrics in the Prometheus text format with a health summary; it is not wired to a monitoring dashboard yet |
| Updates | 🟡 | Updated through HYDRA-UMC-UPDATER (signed trains, backups and rollback tested on a computer) |
| Data and storage | 🟡 | The store, its downsampling and its retention are tested on a computer and run on the CM5 test bench; not under a sustained load |
| Documentation | 🟢 | README in eight languages, checked against the manifest on every change |

## 🎯 Overview

**HYDRA-UMC-DATALAKE** is the current time-series store for the factory. It provides a real SQLite-backed repository for normalized telemetry generated by the ecosystem, including motor currents, joint angles, sensor readings, and AI inference logs.

It is the software foundation for analytics, predictive maintenance and production reporting. Its current SQLite implementation is tested locally; an external InfluxDB/TimescaleDB deployment remains a future infrastructure decision, not a feature claimed as already running.

## 🧩 Role in HYDRA-UMC

**HYDRA-UMC-DATALAKE** is where the telemetry of the ecosystem is kept: the collector writes into it and the anomaly detector, the production reports and the dashboards read from it. It has no robot logic of its own and never commands a machine.

> **Platform:** where this README says CM5, it means the pilot bench that runs today; the target platform of HYDRA-UMC is an NVIDIA Jetson Orin NX 16 GB, a design that has not been built or tested.

## 🏛️ Architecture

<p align="center">
  <img src="images/architecture.svg" alt="HYDRA-UMC-DATALAKE architecture" width="100%">
</p>

<details>
<summary>Text version of the diagram (Mermaid)</summary>

```mermaid
flowchart LR
    NODES["HydraNodes & URTCs"] --> COLL["TELEMETRY-COLLECTOR"]
    COLL --> LAKE["HYDRA-UMC-DATALAKE"]
    LAKE --> ANALY["ANOMALY-DETECTOR (AI)"]
    LAKE --> REP["PRODUCTION-REPORTS"]
    LAKE --> DASH["STUDIO / SUITE Dashboards"]
```

</details>

**Why it is built this way**

* **Why this is the integration parent, not a peer, of its 3 children.** HYDRA-UMC-TELEMETRY-COLLECTOR, HYDRA-UMC-ANOMALY-DETECTOR and HYDRA-UMC-PRODUCTION-REPORTS all read/write the SAME underlying time-series store - owning that store in one place (this repo) avoids 3 independent, potentially-diverging schema decisions.
* **Why sqlite3 today, not InfluxDB/TimescaleDB yet.** An external database remains a possible long-term deployment choice, but standing one up is real infrastructure work (a service to deploy and operate), not something to claim or add unasked. `src/hydra_umc_datalake/store.py`'s `TimeSeriesStore` is a genuinely real, ACID, queryable time-series store today (Python's stdlib `sqlite3`) - not a placeholder - and is kept behind its own class so a future backend can replace it without rewriting the HTTP contract.
* **Why one narrow "long" table (source/kind/field/timestamp/value), not one column per telemetry field.** HYDRA-UMC-TELEMETRY-COLLECTOR's own `Sample.Fields` is open-ended (any field name, any source can report new ones) - a narrow schema accepts any of them without a migration, at the real cost of one row per field per sample rather than one row per sample.
* **Why `aggregate()` does real SQL time-bucketing, not just raw `query()`.** A dashboard or report asking "average motor temp per minute over the last week" over millions of raw rows needs real downsampling done by the database, not fetched raw and averaged in application code - `aggregate()`'s bucket boundaries are deterministic (aligned to the query's own `start`), so the same query against the same data always draws the same bucket lines.
* **How this fits the rest of the ecosystem.** The integration parent of the Data & Analytics family. HYDRA-UMC-TELEMETRY-COLLECTOR writes into it what producers push to the collector (nothing in the ecosystem pushes data yet, so a real deployment's store starts empty), and HYDRA-UMC-ANOMALY-DETECTOR and HYDRA-UMC-PRODUCTION-REPORTS read back from its stored telemetry.
* **Why schema versioning uses SQLite's own `PRAGMA user_version`, not a hand-rolled table.** SQLite already provides exactly this real mechanism (an integer in the file header) - a parallel bookkeeping table would just be a second, potentially-diverging source of truth for the same fact.
* **Why retention is opt-in per `(kind, field)`, not a global default.** A store with dozens of real telemetry series shouldn't have one operator's retention assumption silently apply to every series - `apply_retention()` only ever touches a series that was explicitly given a policy via `set_retention_policy()`/`POST /retention`.
* **Why retry identity is `(source, kind, field, timestamp)`.** The normalized telemetry contract has no sequence/event identifier, so a repeated exact point is treated as an uncertain network retry and is coalesced with deterministic last-write-wins behavior. This stops duplicate rows from distorting counts and aggregates without silently running a destructive cleanup across historical data. When the producer sends a `sequence` (the telemetry collector does), it is part of the identity, `(source, kind, field, timestamp, sequence)`: two different readings of the same millisecond are two points, and only a retry of the same sequence replaces itself.
* **Why `/stats/range` is a new endpoint instead of extending `/stats`.** `/stats`'s existing `{"sampleCount": <int>}` shape is already real and tested - adding fields to it would be a real, breaking change for no reason when a second, additive endpoint costs nothing.

## 🖼️ Screenshots

Captured on a test bench with made-up sample data and no real installation behind them.

<p align="center">
  <img src="images/screenshots/api.png" alt="Local HTTP API" width="100%">
</p>

<p align="center"><em>Samples are stored, read back and grouped by minute through the local HTTP API.</em></p>

## ✨ Features

* 🗄️ **SQLite-backed Storage:** Real, ACID, on-disk time-series storage using Python's stdlib `sqlite3`. *(implemented)*
* 📊 **Unified Data Schema:** Normalized long-form telemetry (`source/kind/field/timestamp/value`) for HYDRA-UMC and URTC sources. *(implemented)*
* 🔍 **Deterministic Queries:** Raw results are ordered by timestamp and stable tie-breakers; bounded reads reject non-positive limits. *(implemented)*
* 🔁 **Idempotent Retry Handling:** Re-delivering one `(source, kind, field, timestamp)` point replaces its value (last write wins), avoiding duplicate retry inflation. *(implemented)*
* 🧬 **Reversible Schema Migrations:** Real, tested `migrate_up()`/`migrate_down()` tracked via SQLite's own `PRAGMA user_version` - never edit a released migration, add a new one. *(implemented)*
* 🕐 **Explicit UTC Timestamps:** `GET /stats/range` reports real oldest/newest data as both raw ms and explicit UTC ISO 8601 strings. *(implemented)*
* 🗑️ **Validated Retention:** Per-series, opt-in retention windows (`GET`/`POST /retention`, `POST /retention/apply`) - a non-positive window is rejected outright. *(implemented)*
* 🛟 **Safe under a wrong clock and recoverable:** age is never measured further than a day past the newest data, a clock that is behind asks the sender to try again, reads do not hold up the ingest, and `backup` / `restore` check the copy. *(implemented)*
* 🔐 **Access control and bounded reads:** optional bearer tokens per role (`ingest`, `admin` for the retention routes that delete history, `read`); a non-loopback bind is refused without the first two. A query is bounded (`limit` at most 200000, an aggregate at most 100000 buckets), a timestamp in seconds or from the future is refused, and the history of a series without a retention policy of its own can be kept by a default policy. *(implemented)*
* 📚 **Pages, batches, catalogue and backup:** a long history is read page by page (`cursor`, announced in the `X-Next-Cursor` header), a window `[start, before)` does not count its boundary point twice, `POST /ingest/batch` stores many samples in one transaction, `GET /series` lists what is stored, and `hydra-umc-datalake backup` writes a consistent copy and keeps the newest ones. *(implemented)*
* 🧱 **Tier plan, production events and daily Parquet (all optional, off by default):** `--downsample-plan` keeps the rollups of every kind in one file (raw time, a wide and a narrow width such as 1 hour and 1 minute, and how long each lives) and `--downsample-auto-interval-seconds` applies it on a timer as a dry run until `--downsample-delete` is given; `POST /production-events` stores the finished cycles of the job dispatcher as `production_event` samples for the production reports; `--enable-parquet-export` writes one Parquet file per closed UTC day (data only, never overwritten, never deleting) with the optional `pyarrow`. *(implemented, not run on the CM5)*
* 🧮 **Edit the tier plan over HTTP (optional, off by default):** `--downsample-admin` adds `GET` and `PUT /downsample/plan` for the admin role: the plan is checked strictly (shape, widths and retentions that fit together, kinds that exist), saved atomically, audited, and answered with the effects it would have, counted without running anything. A request can never delete: a plan that asks for it is only obeyed when the operator started the service with `--downsample-allow-delete`, and it needs an explicit confirmation.
* 🪪 **The identity of HYDRA-UMC-SERVER, off by default:** `--identity-key-file FILE` (or `HYDRA_UMC_DATALAKE_IDENTITY_KEY_FILE=FILE`) makes the service accept the signed token that the server issues at login, next to its own token: a viewer may read but not change, and a request with no credential is refused even on loopback. Without the switch nothing changes.

## 🔒 Security & Safety

| Threat | Defence | Where |
|---|---|---|
| Anonymous writes | Three token roles (`ingest`, `admin`, `read`) compared in constant time (`hmac.compare_digest`), at least 16 characters; a role without a token is open only on a loopback address, and a non-loopback address without tokens needs `--allow-anonymous` | `api.py`, `main.py` |
| A huge body, a huge batch, a slow client | A body over 1 MiB gets `413`, a batch holds at most 1000 samples (`--max-batch-samples`) and a request is read for at most 15 seconds | `api.py` |
| A full disk and absurd time stamps | Writes stop with an honest `507` below 64 MiB free (never a `500`); a time stamp before 100 000 000 000 ms or more than 5 minutes in the future is refused (`--max-future-skew-seconds`, `0` turns that off) | `api.py` |
| A query that eats the memory | At most 200 000 rows per query, 100 000 buckets per aggregation and 100 000 series | `store.py` |

**What it never does:** it never commands a robot, and ingestion and analysis live in other repositories.

## 🔌 Interfaces

A plain JSON/HTTP surface (the standard library's `http.server`, no framework) on `127.0.0.1:8095` by default. The full reference is `docs/API.md`.

| Topic or route | What it carries |
|---|---|
| `POST /ingest`, `POST /ingest/batch` | write one sample or a batch (role `ingest`) |
| `GET /query`, `/aggregate`, `/series`, `/stats`, `/stats/range` | read samples, aggregates, the list of series and statistics (role `read`) |
| `POST /production-events` | optional, off by default: store the finished cycles of the job dispatcher as `production_event` samples (role `ingest`) |
| `GET /history` | one series for a historian client: either order, a page cursor and, with `bounds=1`, the values just outside the window (role `read`) |
| `GET /windows`, `GET /rollups`, `GET/POST /downsample`, `POST /downsample/apply` | optional, off by default: statistics and percentiles per time window, and downsampling (raw points for a while, rollups after; a dry run unless told otherwise); `order=desc` aligns the windows to the late end for reads that run backwards (roles `read` and `admin`) |
| `GET /retention`, `POST /retention`, `POST /retention/apply` | read, set and apply the retention policy (role `admin`) |
| `GET /health` | is the service alive; closed (`404`) unless opened with `--health-open` or `HYDRA_UMC_DATALAKE_HEALTH_OPEN=1` |

## ⚙️ Configuration

| Variable | Default | What it sets |
|---|---|---|
| `--db` | `datalake.sqlite3` | the SQLite file (`:memory:` is not durable) |
| `--addr`, `--port` | `127.0.0.1`, `8095` | where to listen |
| `--token`, `HYDRA_UMC_DATALAKE_TOKEN` | no token | one token for every role, at least 16 characters |
| `HYDRA_UMC_DATALAKE_INGEST_TOKEN`, `_ADMIN_TOKEN`, `_READ_TOKEN` | unset | replace the shared token for one role |
| `--allow-anonymous` | no | required for a non-loopback address without tokens |
| `--default-retention-days`, `--max-future-skew-seconds`, `--max-batch-samples` | `0`, `300`, `1000` | default retention (`0` = none), future skew in seconds (`0` = off), samples per batch |
| `--max-request-body-bytes`, `--request-timeout-seconds` | `1048576`, `15` | largest request body in bytes (a larger one gets `413`), seconds a silent connection is kept while a request is read |
| `--enable-window-stats`, `--max-window-points` | off, `1000000` | turns on `GET /windows` (count, min, max, avg, sum, percentiles); most points loaded to compute percentiles |
| `--enable-downsampling`, `--downsample-delete`, `--max-downsample-buckets` | off, off, `10000` | turns on the downsampling routes; makes a request without `dryRun` delete (otherwise every run is a dry run); most buckets rolled up per run |
| `--enable-fine-rollups`, `--max-fine-per-coarse` | off, `1440` | lets a downsampling policy carry `fineBucketMs`, a second, narrower rollup level written beside the coarse one (needs downsampling; also `HYDRA_UMC_DATALAKE_FINE_ROLLUPS=true` and `HYDRA_UMC_DATALAKE_MAX_FINE_PER_COARSE` in the environment file); most fine buckets per coarse bucket |

The container stack (`docker-compose.yml`) names its tokens differently (for example `DATALAKE_TOKEN`); inside the container they become the variable above.

## 🚀 Quick start

Requires Python 3.10 or newer; the code uses only the standard library.

```bash
bash run.sh        # Linux, macOS (run.bat on Windows)
python -m hydra_umc_datalake.main --db datalake.sqlite3 --token "$(openssl rand -hex 16)"
curl http://127.0.0.1:8095/stats
```

Copy the database with the `backup` command, for example `hydra-umc-datalake backup --dest /backups --keep 7` (`--keep 0` keeps every copy).

## 🧪 Testing

529 automated tests run with `python -m pytest -q tests`; `python tools/build_test.py` only compiles every module. They use a real SQLite file and a real local HTTP server, no hardware and no outside network.

| Test file | Tests | What it covers |
|---|---|---|
| `test_store.py`, `test_migrations.py`, `test_sequence_identity.py`, `test_pages_batch_backup.py` | - | the store, the schema migrations, sequences, pages, batches and backups |
| `test_api.py`, `test_access_and_limits.py`, `test_history.py` | - | the routes over real HTTP, the token roles and every limit |

The CI runs `HYDRA_UMC_CI=1 python tools/ci_validate.py`, which checks the manifest, the documents, the eight READMEs and the pictures.

## 🏗️ Build & Release

Requires Python >= 3.10. A real, queryable time-series store with an HTTP
API, not just a skeleton that imports.

```bash
# Linux/macOS
./build.sh
./run.sh --port 8095

# Windows
build.bat
run.bat --port 8095
```

`build` creates/activates a local `.venv`, installs the package (editable,
with dev extras) into it, verifies the import, and runs the real test
suite (`pytest`). `run` starts the HTTP API and forwards any flags to it
(`--addr`, `--port`, `--db`).

```bash
# Ingest one sample (same normalized shape as HYDRA-UMC-TELEMETRY-COLLECTOR's own Sample)
curl -X POST localhost:8095/ingest \
  -d '{"sourceId":"robot-1","kind":"motor_temp","timestamp":1700000000000,"fields":{"value":42.5}}'

# Query it back
curl "localhost:8095/query?sourceId=robot-1"

# Downsample to 1-minute buckets over a real time range
curl "localhost:8095/aggregate?kind=motor_temp&field=value&bucketMs=60000&start=0&end=1800000000000&agg=avg"

curl localhost:8095/stats
```

```bash
python -m pytest tests/ -v   # store.py (insert/query/aggregate, including
                              # hand-checkable bucketing math) and api.py
                              # (real HTTP round-trips against a genuine
                              # ThreadingHTTPServer on an ephemeral port)
```

To bring up this project together with its three children (Telemetry-Collector, Anomaly-Detector, Production-Reports) checked out as sibling directories:

```bash
TELEMETRY_COLLECTOR_TOKEN='a-secret-of-16-or-more-characters' \
DATALAKE_TOKEN='another-secret-of-16-or-more-characters' \
ANOMALY_TOKEN='a-third-secret-of-16-or-more-characters' docker compose up --build
```

The compose file starts the four services for real (each one with an explicit command), publishes every port on `127.0.0.1` only, and refuses to start without `TELEMETRY_COLLECTOR_TOKEN`, `DATALAKE_TOKEN` or `ANOMALY_TOKEN` (secrets of at least 16 characters: the collector's ingest routes, the datalake's writing and administration routes and the detector's routes then require them). The data lives in named volumes, so `docker compose down` keeps it. `python tools/verify_compose.py` checks the file's structure without Docker.

## 🩺 Troubleshooting

| You see | Because | Do |
|---|---|---|
| `401` / `403` | The token is missing, too short or of the wrong role | Send the token of the right role (`ingest` writes, `read` reads, `admin` does everything) |
| `413` | The body is over 1 MiB | Send smaller batches (`--max-batch-samples`) |
| `507` | Less than 64 MiB of disk is free | Free space or apply the retention policy (`POST /retention/apply`) |
| a time stamp is refused | It is before 100 000 000 000 ms or more than 5 minutes ahead of the clock | Fix the clock of the sender or raise `--max-future-skew-seconds` |

## 📂 Repository Structure

<p align="center">
  <img src="images/repository-structure.svg" alt="Repository structure of HYDRA-UMC-DATALAKE" width="100%">
</p>

<details>
<summary>Text version of the tree</summary>

```text
HYDRA-UMC-DATALAKE/
├── src/hydra_umc_datalake/
│   ├── store.py                                 the on-disk SQLite time-series store
│   ├── windows.py                               window statistics: percentiles and the statistics a request may ask for
│   ├── api.py                                   the JSON/HTTP surface, roles, limits
│   └── main.py                                  entry point and `backup` command
├── tests/                                       529 tests, including migrations and limits
├── docs/                                        the API reference and the operations guide
├── systemd/                                     units and timers
├── tools/                                       build and test runner, version bump, CI validator, README and picture generators and checks
├── images/                                      README banner and screenshots
├── .github/                                     CI workflow and issue templates
├── pyproject.toml                               package metadata and dependencies
├── hydra-umc.project.json                       manifest: version, maturity, family
├── CHANGELOG.md                                 what changed in each version
├── build.sh build.bat                           build scripts (they never change the version)
├── build-test.sh build-test.bat                 build scripts (they never change the version)
├── test.sh test.bat                             run the tests
├── bump_version.py / bump_manifest_version.py   explicit version bump
├── docker-compose.yml                           container stack
├── run.sh run.bat                               start the service
└── SECURITY.md SUPPORT.md CONTRIBUTING.md CODE_OF_CONDUCT.md LICENSE LICENSE.md
```

</details>

## 🗺️ Roadmap & Known limits

**Known limits today**

* **Phase 1:** Datalake high-throughput ingestion and indexing for historical analysis.
* **Phase 2:** Telemetry collector edge-compression and secure transmission protocols.
* **Phase 3:** Anomaly detection using unsupervised learning and motor vibration analysis.
* **Phase 4:** Integration with Grafana for advanced real-time visualization and production report automation.

## 🌍 Languages

This README and the documents of the repository exist in eight languages: English, Spanish, German, French, Italian, Japanese, Chinese and Portuguese (Portugal). They are written together and checked in the CI so that the eight files have the same sections and the same links. This repository has no screen or message catalogue of its own, so there are no interface strings to translate.

## 🔗 Related Projects

This project is part of the HYDRA-UMC robotics ecosystem by the same author (JuanenRac / Electro Hobby 3D). Worth knowing about, since a request might actually be about one of these rather than this repository.

**Child Projects** — each one writes to or reads from this data lake's own store
- **[HYDRA-UMC-TELEMETRY-COLLECTOR](https://github.com/JuanenRac/HYDRA-UMC-TELEMETRY-COLLECTOR)** — real CAN/WebSocket ingestion pipeline into DATALAKE, with sequence deduplication.
- **[HYDRA-UMC-ANOMALY-DETECTOR](https://github.com/JuanenRac/HYDRA-UMC-ANOMALY-DETECTOR)** — real FFT + statistical baseline anomaly detector with drift monitoring.
- **[HYDRA-UMC-PRODUCTION-REPORTS](https://github.com/JuanenRac/HYDRA-UMC-PRODUCTION-REPORTS)** — real OEE/availability calculation over DATALAKE history, with reproducible CSV export.

**Directly Related**
- **[HYDRA-UMC-SERVER](https://github.com/JuanenRac/HYDRA-UMC-SERVER)** — the real headless backend (REST/WebSocket) every control client actually talks to; the source of the logs/telemetry this project ingests.
- **[HYDRA-UMC-DASHBOARD-AI](https://github.com/JuanenRac/HYDRA-UMC-DASHBOARD-AI)** — Smart Summaries and Anomaly Highlighting panels over DATALAKE/ANOMALY-DETECTOR, with an honest statistical fallback; computes its Smart Summaries directly from this data lake's own query/aggregate history.

**Also Part of the Ecosystem**

*Core Hardware & Platform*
- **[HYDRA-UMC](https://github.com/JuanenRac/HYDRA-UMC)** — the robot-arm motherboard design: NVIDIA Jetson Orin NX host + dual-core STM32H757 (the CM5 stays as the pilot bench), meant to orchestrate up to 8 tool arms over CAN-OTA/SPI-OTA (firmware at an early stage; no populated board yet).
- **[HYDRA-UMC-OS](https://github.com/JuanenRac/HYDRA-UMC-OS)** — reproducible Raspberry Pi OS product layer for the CM5: read-only agent, validated config/profiles, WiFi first-contact provisioning.
- **[HYDRA-UMC-SDK](https://github.com/JuanenRac/HYDRA-UMC-SDK)** — the shared JSON-Schema contract and software job-gate boundary every bridge validates its commands against (not a certified safety function).
- **[HYDRA-UMC-CONNECTOR-HUB](https://github.com/JuanenRac/HYDRA-UMC-CONNECTOR-HUB)** — declarative adapter-manifest registry and validator for external-machine connectors; extends the SDK's own contract idea to external machines without replacing the industrial-gateway projects.

*Core Backend & Clients*
- **[HYDRA-UMC-STUDIO](https://github.com/JuanenRac/HYDRA-UMC-STUDIO)** — web control dashboard with real-time multi-robot 3D visualization.
- **[HYDRA-UMC-SUITE](https://github.com/JuanenRac/HYDRA-UMC-SUITE)** — desktop (PySide6) swarm command center for multiple servers at once, packaged as a standalone executable.
- **[HYDRA-UMC-ANDROID-CONTROL](https://github.com/JuanenRac/HYDRA-UMC-ANDROID-CONTROL)** — native Android control app with biometric login and a paired Wear OS companion.
- **[HYDRA-UMC-IOS-CONTROL](https://github.com/JuanenRac/HYDRA-UMC-IOS-CONTROL)** — iOS/iPadOS control app (SwiftUI) with real-time WebSocket sync.
- **[HYDRA-UMC-DSI](https://github.com/JuanenRac/HYDRA-UMC-DSI)** — native touch UI for the onboard 7" DSI touchscreen, embedded on the CM5 itself.
- **[HYDRA-UMC-EDITOR-URDF](https://github.com/JuanenRac/HYDRA-UMC-EDITOR-URDF)** — desktop graphical URDF creator/editor that pushes finished models into STUDIO's own catalog.
- **[HYDRA-UMC-EDITOR-STL](https://github.com/JuanenRac/HYDRA-UMC-EDITOR-STL)** — desktop STL model editor, transforming/replacing/removing/adding real parts in the same model catalog HYDRA-UMC-EDITOR-URDF also edits.
- **[HYDRA-UMC-BRIDGE-AMR](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-AMR)** — coordination boundary for AGV/AMR fleets via a VDA 5050 MQTT publisher (tested against an emulated fleet only).
- **[HYDRA-UMC-BRIDGE-CNC](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-CNC)** — high-level CNC-cell coordinator with GRBL status/control-byte access (tested against an emulator only).
- **[HYDRA-UMC-BRIDGE-DROIDS](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-DROIDS)** — coordination boundary for legged/humanoid droids, with a Boston Dynamics Spot command sender (tested against an emulator only).
- **[HYDRA-UMC-BRIDGE-LASER](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-LASER)** — laser-cell coordinator reading 3 key/enclosure/interlock GPIO signals (tested against a fake chip only; it cannot arm or fire a laser).
- **[HYDRA-UMC-BRIDGE-OPENPNP](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-OPENPNP)** — safe high-level board-flow coordinator for OpenPnP pick-and-place.
- **[HYDRA-UMC-BRIDGE-PRINTER3D](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-PRINTER3D)** — safe coordination boundary for Moonraker/Klipper 3D printers, with real gated job commands.
- **[HYDRA-UMC-BRIDGE-ROS2](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-ROS2)** — coordinator with a lazily imported rclpy ROS 2 transport (not yet run against a ROS 2 installation).
- **[HYDRA-UMC-BRIDGE-UAV](https://github.com/JuanenRac/HYDRA-UMC-BRIDGE-UAV)** — coordination boundary for camera-equipped UAVs, with a MAVLink command sender (tested against an emulator only).

*URTC Tool Platform*
- **[URTC](https://github.com/JuanenRac/URTC)** — firmware for the physical Universal Robot Tool Controller PCB, 25+ tool profiles over CAN bus.
- **[URTC-FLASHER](https://github.com/JuanenRac/URTC-FLASHER)** — desktop GUI flashing tool for URTC boards, CAN-OTA plus full-chip SWD/JTAG.
- **[URTC-TESTER](https://github.com/JuanenRac/URTC-TESTER)** — desktop live CAN-bus diagnostic tool for URTC boards, one panel per tool profile.
- **[URTC-WEB-STUDIO](https://github.com/JuanenRac/URTC-WEB-STUDIO)** — browser-based alternative to URTC-TESTER via the Web Serial API, no local install needed.
- **[URTC-GATEWAY](https://github.com/JuanenRac/URTC-GATEWAY)** — gateway in front of the URTC CAN bus: an allowed list of identifiers, a rate limit and a session key; software tested on a computer, not yet on a real bus.

*Vision AI Node (Hailo-8)*
- **[HYDRA-UMC-VISION-NODE](https://github.com/JuanenRac/HYDRA-UMC-VISION-NODE)** — integration hub for the Hailo-8 vision pipeline, with a real per-stage hardware-readiness check.
- **[HYDRA-UMC-DETECTION-HEF](https://github.com/JuanenRac/HYDRA-UMC-DETECTION-HEF)** — real compiled-model registry with Hailo-architecture/checksum safe-load verification.
- **[HYDRA-UMC-VISION-STREAMER](https://github.com/JuanenRac/HYDRA-UMC-VISION-STREAMER)** — real GStreamer pipeline + MediaMTX config generator with a real HailoRT integration boundary.
- **[HYDRA-UMC-VISUAL-SERVOING-API](https://github.com/JuanenRac/HYDRA-UMC-VISUAL-SERVOING-API)** — Position-Based Visual Servoing correction law with authorisation gated on the zone state; no camera pose estimation yet.
- **[HYDRA-UMC-SAFETY-ZONES](https://github.com/JuanenRac/HYDRA-UMC-SAFETY-ZONES)** — v0 zone-breach, calibration-freshness and E-STOP-request logic that takes object positions from a file; no detector feeds it and no physical E-STOP is wired to it yet.

*Cognitive AI Node (Hailo-10)*
- **[HYDRA-UMC-COGNITIVE-NODE](https://github.com/JuanenRac/HYDRA-UMC-COGNITIVE-NODE)** — integration hub for the Hailo-10 cognitive pipeline (LLM/VLA/voice orchestration).
- **[HYDRA-UMC-VLA-ENGINE](https://github.com/JuanenRac/HYDRA-UMC-VLA-ENGINE)** — real action-token encoding/decoding and trajectory generation for a Vision-Language-Action model.
- **[HYDRA-UMC-VOICE-UI](https://github.com/JuanenRac/HYDRA-UMC-VOICE-UI)** — real voice front-end (VAD + intent parser) with a bounded, confirmation-gated Watch relay.
- **[HYDRA-UMC-SEMANTIC-PLANNER](https://github.com/JuanenRac/HYDRA-UMC-SEMANTIC-PLANNER)** — real rule-based task decomposition and semantic error recovery over MCU error codes.
- **[HYDRA-UMC-DOCS-QA](https://github.com/JuanenRac/HYDRA-UMC-DOCS-QA)** — real stdlib-only TF-IDF document search over this ecosystem's own Markdown docs.
- **[HYDRA-UMC-LOCAL-TECHNICIAN](https://github.com/JuanenRac/HYDRA-UMC-LOCAL-TECHNICIAN)** — local, policy-gated AI maintenance technician for the ecosystem itself - observes, diagnoses and proposes fixes; the two highest risk levels are deliberately not implemented yet.

*Orchestration & Swarm*
- **[HYDRA-UMC-ORCHESTRATOR](https://github.com/JuanenRac/HYDRA-UMC-ORCHESTRATOR)** — integration hub with a real gRPC/Protobuf health-report contract and mission state machine.
- **[HYDRA-UMC-JOB-DISPATCHER](https://github.com/JuanenRac/HYDRA-UMC-JOB-DISPATCHER)** — real priority-based job queue with deduplication, over a real HTTP API.
- **[HYDRA-UMC-NODE-HEALING](https://github.com/JuanenRac/HYDRA-UMC-NODE-HEALING)** — real gRPC-based fleet health watchdog with retry/backoff and identity-mismatch detection.
- **[HYDRA-UMC-PATH-PLANNER-3D](https://github.com/JuanenRac/HYDRA-UMC-PATH-PLANNER-3D)** — real RRT-based 3D path planner with real obstacle/workspace collision validation.
- **[HYDRA-UMC-SWARM-SYNC](https://github.com/JuanenRac/HYDRA-UMC-SWARM-SYNC)** — real CRDT LWW-Element-Map state sync, property-tested for multi-cell convergence.

*Digital Twin & Simulation*
- **[HYDRA-UMC-TWIN](https://github.com/JuanenRac/HYDRA-UMC-TWIN)** — integration hub for the digital-twin engine, with a real version-compatibility sync contract.
- **[HYDRA-UMC-HIL-BRIDGE](https://github.com/JuanenRac/HYDRA-UMC-HIL-BRIDGE)** — hardware-in-the-loop router with a software collision interlock between simulation and real hardware (tested without real hardware).
- **[HYDRA-UMC-PHYSICS-REPLICA](https://github.com/JuanenRac/HYDRA-UMC-PHYSICS-REPLICA)** — real forward kinematics and joint-limit validation over a real URDF subset.
- **[HYDRA-UMC-SYNTHETIC-DATA-GEN](https://github.com/JuanenRac/HYDRA-UMC-SYNTHETIC-DATA-GEN)** — real procedural 2D scene generator with YOLO/COCO annotation export.

*Industrial Gateway*
- **[HYDRA-UMC-GATEWAY-INDUSTRIAL](https://github.com/JuanenRac/HYDRA-UMC-GATEWAY-INDUSTRIAL)** — integration hub relaying to industrial protocols, with a real command allowlist/backpressure layer.
- **[HYDRA-UMC-OPCUA-SERVER](https://github.com/JuanenRac/HYDRA-UMC-OPCUA-SERVER)** — real OPC-UA address space, verified with a real binary-protocol client session.
- **[HYDRA-UMC-MQTT-BROKER](https://github.com/JuanenRac/HYDRA-UMC-MQTT-BROKER)** — real MQTT broker with optional per-client authentication and topic ACLs.
- **[HYDRA-UMC-MTCONNECT-ADAPTER](https://github.com/JuanenRac/HYDRA-UMC-MTCONNECT-ADAPTER)** — real MTConnect `/probe` and `/current` XML endpoints with degraded-mode output.

*Complementary Tools & Ecosystem Operations*
- **[HYDRA-UMC-TOOL-CLI](https://github.com/JuanenRac/HYDRA-UMC-TOOL-CLI)** — fleet CLI with a real, stable exit-code contract, a genuine live client of HYDRA-UMC-SERVER's own API.
- **[HYDRA-UMC-WATCH](https://github.com/JuanenRac/HYDRA-UMC-WATCH)** — WearOS companion app with haptic alert patterns and a paired-phone voice relay (not yet run on a physical watch).
- **[URTC-SMART-RACK](https://github.com/JuanenRac/URTC-SMART-RACK)** — firmware for a board-mounting rack with real tool-ID decoding and Smart Idle pre-heating logic.
- **[URTC-VISION-TOOL](https://github.com/JuanenRac/URTC-VISION-TOOL)** — firmware plus a real Python vision companion for a thermal/RGB inspection tool head.
- **[HYDRA-UMC-UPDATER](https://github.com/JuanenRac/HYDRA-UMC-UPDATER)** — administrative desktop tool that discovers, clones and updates every repo in this ecosystem.
- **[HYDRA-UMC-OS-REBUILDER](https://github.com/JuanenRac/HYDRA-UMC-OS-REBUILDER)** — Windows/Linux desktop tool that builds a ready-to-flash CM5 image pre-loaded with the ecosystem's most current versions, with Raspberry-Pi-Imager-style first-boot Wi-Fi/user/SSH configuration.
- **[HYDRA-UMC-OPS-AGENT](https://github.com/JuanenRac/HYDRA-UMC-OPS-AGENT)** — maintenance-incident coordinator: a low-privilege edge role collects a sanitized inventory/health snapshot, a control-plane role renders it read-only and asks an AI provider to suggest a diagnosis - never applies a patch or deploys anything.
- **[HYDRA-UMC-DEV-SERVER](https://github.com/JuanenRac/HYDRA-UMC-DEV-SERVER)** — reproducible development host (Raspberry Pi 5 / CM5) that stores the ecosystem's source and runs bounded build/test tasks under a durable queue; a dedicated dev role, explicitly not an operational CM5.

## 📚 Documentation

Where to read more:

* [docs/OPERATIONS.md](docs/OPERATIONS.md) - how to run the optional window statistics and downsampling, with their limits, and the example systemd timer (a dry run by default)
* [docs/API.md](docs/API.md) - every route, its role, its limits and its errors
* [Security baseline of the ecosystem](https://github.com/JuanenRac/HYDRA-UMC-DOCS/blob/main/docs/SECURITY_BASELINE.md)
* [Threat model of the ecosystem](https://github.com/JuanenRac/HYDRA-UMC-DOCS/blob/main/docs/THREAT_MODEL.md)
* [Changelog of this repository](CHANGELOG.md)
* [License of this repository](LICENSE.md)

## 🤝 Contributing & Community

* Before a pull request run `HYDRA_UMC_CI=1 py -3 tools/ci_validate.py` (or `HYDRA_UMC_CI=1 python3 tools/ci_validate.py`): it must print `CI_VALIDATION=PASS`. Do not run `build.sh` or `build.bat` for this check; building is not a check.
* The eight READMEs are written from one source in HYDRA-UMC-DOCS; do not edit them by hand. Change the source and write them again with `tools/make_readmes.py`.
* Do not state in a README what has not run: say "simulated" or "not tried on hardware" where that is the truth.
* See [CONTRIBUTING.md](CONTRIBUTING.md), the [code of conduct](CODE_OF_CONDUCT.md), [SECURITY.md](SECURITY.md) and [SUPPORT.md](SUPPORT.md).

## 👤 AUTHOR

**JuanenRac (Electro Hobby 3D)** · electrohobby3d@gmail.com

## 📜 LICENSE

GPL-3.0-or-later - [LICENSE](LICENSE).
