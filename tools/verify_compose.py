#!/usr/bin/env python3
# HYDRA-UMC-DATALAKE - tools/verify_compose.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
"""Static checks of docker-compose.yml, runnable without Docker or PyYAML.

A compose file that builds but starts nothing useful, or starts an open API,
passes `docker compose config` just as well as a correct one, so the things
that went wrong before are checked here:

  * every service says what to run (`command:`), because the entry point of
    these projects prints its identity and exits when invoked bare;
  * no image is floating (`latest`, or a major-only tag such as `python:3`);
  * a published port is bound to the loopback interface of the host;
  * a token the stack cannot run safely without is `${VAR:?message}`, never
    `${VAR:-default}` and never a literal;
  * a service another one waits for (`condition: service_healthy`) has a
    healthcheck, and every `depends_on` name is a service of the stack;
  * a service that listens on `0.0.0.0` inside its container does not run as
    root (`USER` in its build);
  * what each service asks for at start is given: the collector may send its
    datalake token over the plain http of the stack, the services that refuse an
    open API have their token, and who reads the datalake has its token;
  * a healthcheck does not ask a route that a token closes.

Exit status 0 and `COMPOSE_CHECK=PASS` when everything holds.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
COMPOSE = ROOT / "docker-compose.yml"


def service_blocks(text: str) -> dict[str, list[str]]:
    blocks: dict[str, list[str]] = {}
    in_services = False
    current: str | None = None
    for line in text.splitlines():
        if re.match(r"^\S", line):
            in_services = line.startswith("services:")
            current = None
            continue
        if not in_services:
            continue
        m = re.match(r"^  ([A-Za-z0-9_-]+):\s*$", line)
        if m:
            current = m.group(1)
            blocks[current] = []
        elif current is not None:
            blocks[current].append(line)
    return blocks


def start_conditions(blocks: dict[str, list[str]]) -> list[str]:
    problems: list[str] = []
    bodies = {name: "\n".join(lines) for name, lines in blocks.items()}
    collector = bodies.get("telemetry-collector", "")
    if "http://datalake:" in collector and "HYDRA_UMC_DATALAKE_TOKEN" in collector and "-datalake-allow-plaintext" not in collector:
        problems.append("telemetry-collector: refuses to send its token over http without -datalake-allow-plaintext")
    reports = bodies.get("production-reports", "")
    if reports and '"0.0.0.0"' in reports and "PRODUCTION_REPORTS_TOKEN" not in reports and "--allow-anonymous" not in reports:
        problems.append("production-reports: refuses to listen on 0.0.0.0 without a token")
    if reports and "HYDRA_UMC_DATALAKE_TOKEN" in bodies.get("datalake", "") and "HYDRA_UMC_DATALAKE_TOKEN" not in reports:
        problems.append("production-reports: the datalake token closes reading and the reports do not have it")
    for name in ("anomaly-detector", "production-reports"):
        if re.search(r"urlopen\('http://127\.0\.0\.1:\d+/stats'", bodies.get(name, "")):
            problems.append(f"{name}: the healthcheck asks /stats, which its token closes")
    return problems


def main() -> int:
    text = COMPOSE.read_text(encoding="utf-8")
    problems: list[str] = []
    blocks = service_blocks(text)
    if not blocks:
        problems.append("no services found")

    healthy_waited_for: set[str] = set()
    for name, lines in blocks.items():
        body = "\n".join(lines)
        if not re.search(r"^    command:", body, re.M):
            problems.append(f"{name}: no command: - a bare entry point prints its identity and exits")
        in_ports = False
        for line in lines:
            if re.match(r"^    ports:", line):
                in_ports = True
                continue
            if in_ports:
                item = re.match(r"^      - \"?([^\"]+)\"?\s*$", line)
                if not item:
                    in_ports = False
                    continue
                if not item.group(1).startswith("127.0.0.1:"):
                    problems.append(f"{name}: port {item.group(1)} is not bound to 127.0.0.1")
        for m in re.finditer(r"^\s+([A-Z_]*(?:TOKEN|SECRET|PASSWORD)[A-Z_]*):\s*(.*)$", body, re.M):
            value = m.group(2).strip()
            if not value.startswith("${") or ":?" not in value:
                problems.append(f"{name}: {m.group(1)} must be required with ${{VAR:?message}}, got {value!r}")
        for m in re.finditer(r"^      ([A-Za-z0-9_-]+):\s*$\n^        condition:\s*service_healthy", body, re.M):
            healthy_waited_for.add(m.group(1))
        for m in re.finditer(r"^      ([A-Za-z0-9_-]+):\s*$\n^        condition:", body, re.M):
            if m.group(1) not in blocks:
                problems.append(f"{name}: depends_on {m.group(1)}, which is not a service")
        if "0.0.0.0" in body and not re.search(r"^\s+USER\s+\S+", body, re.M):
            problems.append(f"{name}: listens on 0.0.0.0 but its build never sets a non-root USER")

    problems += start_conditions(blocks)
    for name in sorted(healthy_waited_for):
        if name in blocks and not re.search(r"^    healthcheck:", "\n".join(blocks[name]), re.M):
            problems.append(f"{name}: another service waits for it to be healthy, but it has no healthcheck")

    for image in re.findall(r"^\s*FROM\s+(\S+)", text, re.M):
        ref = image.split("@")[0]
        tag = ref.split(":", 1)[1] if ":" in ref else "latest"
        if tag == "latest" or re.fullmatch(r"\d+(-[A-Za-z].*)?", tag):
            problems.append(f"image {image} is floating - pin at least major.minor")

    if problems:
        for problem in problems:
            print(f"COMPOSE_CHECK problem: {problem}")
        print("COMPOSE_CHECK=FAIL")
        return 1
    print(f"COMPOSE_CHECK=PASS services={len(blocks)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
