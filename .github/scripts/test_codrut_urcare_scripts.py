"""Teste pentru scripturile urcarii care se pazeste singura (plicul 308).

`docker`, `ssh`, `curl` si `sleep` sunt falsi, pe PATH; nimic nu atinge un server sau o baza.
Testele care cer coreutils GNU (stat -c, df -B1, sha256sum) ruleaza numai pe Linux (ca in CI).
"""

import json
import os
import platform
import re
import shutil
import stat
import subprocess
import tempfile
import textwrap
import unittest
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = REPOSITORY_ROOT / ".github/scripts"
WORKFLOW = REPOSITORY_ROOT / ".github/workflows/_deploy-vps.yml"
EXPECTATIONS = REPOSITORY_ROOT / ".github/release-expectations.env"
ON_LINUX = platform.system() == "Linux" and shutil.which("sha256sum") is not None

PG_DIGEST = "sha256:051f7b7b3abdd564d5d1bd1e8c4b9c1b6e77087d1dd22020ede611c096a272e0"
PG_REF = "postgres:17.11-bookworm@" + PG_DIGEST
PG_ID = "sha256:" + "a" * 64
IMG_24_B = "ghcr.io/trip-development/codrut-platform-backend:sha-24"
IMG_24_F = "ghcr.io/trip-development/codrut-platform-frontend:sha-24"
IMG_25_B = "ghcr.io/trip-development/codrut-platform-backend:sha-25"
IMG_25_F = "ghcr.io/trip-development/codrut-platform-frontend:sha-25"
CTRL = "\n".join(
    [
        "pg_control version number:            1700",
        "Catalog version number:               202406281",
        "Database system identifier:           7400000000000000001",
        "Database block size:                  8192",
        "WAL block size:                       8192",
        "Bytes per WAL segment:                16777216",
        "Maximum data alignment:               8",
        "Data page checksum version:           0",
        "Database cluster state:               in production",
    ]
)
MARTORI = "".join(
    f"M|{t}|{n}\n"
    for t, n in (
        ("alembic_version", "0082_situatii_persoana_doua"),
        ("company_projects", "4"),
        ("competency_scores", "10"),
        ("email_sends", "7"),
        ("practice_sessions", "3"),
        ("questionnaire_assignments", "5"),
        ("questionnaire_responses", "6"),
        ("scoring_results", "2"),
        ("users", "9"),
    )
)

FAKE_DOCKER = r'''#!/usr/bin/env python3
import json, os, sys
S = os.environ["FAKE_DOCKER_STATE"]
st = json.load(open(S))
a = sys.argv[1:]
with open(S + ".log", "a") as log:
    log.write(" ".join(a) + "\n")
def save():
    json.dump(st, open(S, "w"))
def label_ok(c, filters):
    for f in filters:
        if f.startswith("label=com.docker.compose.project=") and c.get("project") != f.split("=", 2)[2]:
            return False
        if f.startswith("label=com.docker.compose.service=") and c.get("service") != f.split("=", 2)[2]:
            return False
        if f.startswith("name=") and "^/" + c.get("name", "") + "$" != f[5:]:
            return False
    return True
cs = st.setdefault("containers", {})
if a[:1] == ["ps"]:
    filters = [a[i + 1] for i, x in enumerate(a) if x == "--filter"]
    for i, c in cs.items():
        if label_ok(c, filters):
            print(i)
    sys.exit(0)
if a[:1] == ["inspect"] or a[:2] == ["image", "inspect"]:
    img = a[0] == "image"
    rest = a[2:] if img else a[1:]
    f = None
    if rest and rest[0] in ("-f", "--format"):
        f = rest[1]; rest = rest[2:]
    target = rest[0]
    if img:
        im = st.get("images", {}).get(target)
        if im is None:
            sys.stderr.write("No such image\n"); sys.exit(1)
        if f is None: print("[]"); sys.exit(0)
        if "RepoDigests" in f: print(json.dumps(im.get("repodigests", []))); sys.exit(0)
        print(im["id"]); sys.exit(0)
    c = cs.get(target)
    if c is None:
        sys.stderr.write("No such object\n"); sys.exit(1)
    if f == "{{.Image}}": print(c.get("image_id", "")); sys.exit(0)
    if f.startswith("{{.Config.Image}}|"):
        print("%s|%s|%s|%s" % (c["config_image"], c.get("health", "fara"), c.get("started", ""), c.get("restarts", 0))); sys.exit(0)
    if f in ("{{.Config.Image}}", "{{ index .Config.Image }}"): print(c["config_image"]); sys.exit(0)
    if "StartedAt" in f: print(c.get("started", "")); sys.exit(0)
    if "RestartCount" in f: print(c.get("restarts", 0)); sys.exit(0)
    if "State.Health" in f: print(c.get("health", "fara")); sys.exit(0)
    if ".Mounts" in f:
        for t, d in c.get("mounts", []): print(t, d)
        print(); sys.exit(0)
    if "LogConfig" in f: print("json-file|10m|5"); sys.exit(0)
    print(""); sys.exit(0)
if a[:1] == ["exec"]:
    rest = a[1:]
    stdin_in = False
    while rest and rest[0].startswith("-"):
        if rest[0] == "-i": stdin_in = True; rest = rest[1:]
        elif rest[0] in ("-u", "-w"): rest = rest[2:]
        else: rest = rest[1:]
    cid, cmd = rest[0], rest[1:]
    c = cs.get(cid)
    if c is None:
        sys.stderr.write("Error response from daemon: No such container\n"); sys.exit(1)
    data = sys.stdin.read() if stdin_in else ""
    line = " ".join(cmd)
    if line.startswith("postgres --version"): print(c.get("pgversion", "")); sys.exit(0)
    if line.startswith("pg_controldata"): print(c.get("ctrl", "")); sys.exit(0)
    if "pg_dump" in line:
        sys.stdout.write("PGDMP-fals"); sys.exit(st.get("dump_rc", 0))
    if line.startswith("pg_isready"): sys.exit(0)
    if line.startswith("createdb"): sys.exit(0)
    if line.startswith("pg_restore"): sys.exit(st.get("restore_rc", 0))
    if "select version_num from alembic_version" in line and "psql" in line:
        print(st.get("alembic_now", "0082_situatii_persoana_doua")); sys.exit(0)
    if "psql" in line:
        seq = c.setdefault("psql", [])
        outp = seq.pop(0) if len(seq) > 1 else (seq[0] if seq else "")
        save(); sys.stdout.write(outp); sys.exit(0)
    sys.exit(0)
if a[:1] == ["cp"]:
    sys.exit(st.get("cp_rc", 0))
if a[:1] == ["run"]:
    name = a[a.index("--name") + 1]
    cs[name] = {"name": name, "project": "", "service": "", "image_id": "", "config_image": a[-1],
                "psql": [st.get("restore_out", "")], "logs": "PostgreSQL init process complete; ready for start up."}
    save(); print(name); sys.exit(st.get("run_rc", 0))
if a[:1] == ["rm"]:
    name = a[-1]
    if not st.get("rm_keeps"):
        cs.pop(name, None)
    save(); sys.exit(0)
if a[:1] == ["logs"]:
    c = cs.get(a[-1], {}); print(c.get("logs", "")); sys.exit(0)
if a[:1] == ["compose"]:
    if "up" in a:
        env = {}
        for ln in open(".env"):
            if "=" in ln:
                k, v = ln.rstrip("\n").split("=", 1); env[k] = v
        for i, c in cs.items():
            if c.get("service") in ("backend", "worker"):
                c["config_image"] = env.get("BACKEND_IMAGE")
            if c.get("service") == "frontend":
                c["config_image"] = env.get("FRONTEND_IMAGE")
            if c.get("service") == st.get("up_wrong"):
                c["config_image"] = "gresit"
            if c.get("service") == "db" and st.get("up_restarts_db"):
                c["started"] = "2026-12-22T19:00:00Z"
        save(); sys.exit(st.get("up_rc", 0))
    sys.exit(0)
sys.exit(0)
'''


def _write_executable(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")
    path.chmod(path.stat().st_mode | stat.S_IXUSR)


def _db_container(**over):
    c = {
        "name": "codrut-platform-db-1",
        "project": "codrut-platform",
        "service": "db",
        "image_id": PG_ID,
        "config_image": PG_REF,
        "health": "healthy",
        "mounts": [["volume", "/var/lib/postgresql/data"]],
        "started": "2026-12-20T10:00:00Z",
        "restarts": 0,
        "pgversion": "postgres (PostgreSQL) 17.11 (Debian 17.11-1.pgdg120+1)",
        "ctrl": CTRL,
        "psql": [MARTORI],
    }
    c.update(over)
    return c


def _state(**over):
    st = {
        "containers": {"db1": _db_container()},
        "images": {
            PG_REF: {"id": PG_ID, "repodigests": ["postgres@" + PG_DIGEST]},
            PG_ID: {"id": PG_ID, "repodigests": ["postgres@" + PG_DIGEST]},
            IMG_24_B: {"id": "sha256:b24"},
            IMG_24_F: {"id": "sha256:f24"},
            IMG_25_B: {"id": "sha256:b25"},
            IMG_25_F: {"id": "sha256:f25"},
        },
        "restore_out": MARTORI,
    }
    st.update(over)
    return st


class _Sandbox:
    """Un dosar temporar cu `docker` fals pe PATH si un dosar de stare."""

    def __init__(self, state):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        self.work = self.root / "lucru"
        self.work.mkdir()
        self.stare = self.root / "stare"
        self.state_path = self.root / "docker.json"
        self.state_path.write_text(json.dumps(state), encoding="utf-8")
        _write_executable(self.bin / "docker", FAKE_DOCKER)
        _write_executable(self.bin / "sleep", "#!/bin/sh\nexit 0\n")
        shutil.copy(EXPECTATIONS, self.work / "release-expectations.env")

    def state(self):
        return json.loads(self.state_path.read_text(encoding="utf-8"))

    def run(self, script, *args):
        env = {
            **os.environ,
            "PATH": f"{self.bin}:{os.environ['PATH']}",
            "FAKE_DOCKER_STATE": str(self.state_path),
        }
        return subprocess.run(
            ["bash", str(SCRIPTS / script), *args],
            cwd=self.work,
            check=False,
            capture_output=True,
            text=True,
            env=env,
            timeout=60,
        )

    def close(self):
        self.tmp.cleanup()


class DbGateTests(unittest.TestCase):
    def _gate(self, state):
        box = _Sandbox(state)
        try:
            return box.run("codrut_db_gate.sh", str(box.stare))
        finally:
            box.close()

    def test_matching_database_passes(self) -> None:
        result = self._gate(_state())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("VERDICT POARTA BAZEI: TRECE", result.stdout)
        for line in result.stdout.splitlines():
            self.assertRegex(line, r"^(POARTA\|.*\|(TRECE|PICAT)|PICATE: \d+|VERDICT .*)$")

    def test_missing_digest_fails(self) -> None:
        state = _state()
        state["images"][PG_ID]["repodigests"] = ["postgres@sha256:" + "b" * 64]
        result = self._gate(state)
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|(b) RepoDigests contine amprenta asteptata|PICAT", result.stdout)

    def test_different_image_id_fails(self) -> None:
        state = _state()
        state["images"][PG_REF]["id"] = "sha256:" + "c" * 64
        result = self._gate(state)
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|(c) referinta fixata = imaginea bazei|PICAT", result.stdout)

    def test_other_postgres_version_fails(self) -> None:
        state = _state()
        state["containers"]["db1"]["pgversion"] = "postgres (PostgreSQL) 17.12 (Debian)"
        result = self._gate(state)
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|(d) versiunea Postgres asteptata|PICAT", result.stdout)

    def test_two_database_containers_fail(self) -> None:
        state = _state()
        state["containers"]["db2"] = _db_container(name="x")
        result = self._gate(state)
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|un singur container al bazei|PICAT", result.stdout)

    def test_no_database_container_fails(self) -> None:
        result = self._gate(_state(containers={}))
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|un singur container al bazei|PICAT", result.stdout)

    def test_gate_never_calls_compose(self) -> None:
        text = (SCRIPTS / "codrut_db_gate.sh").read_text(encoding="utf-8")
        self.assertNotRegex(re.sub(r"(?m)^#.*$", "", text), r"docker compose")


@unittest.skipUnless(ON_LINUX, "cere coreutils GNU (stat -c, df -B1, sha256sum)")
class BackupTests(unittest.TestCase):
    def _backup(self, state, expect_rm=True):
        box = _Sandbox(state)
        try:
            copii = box.root / "copii"
            result = box.run("codrut_backup_before_deploy.sh", str(copii), "sha-25", "--stare", str(box.stare))
            dumps = list(copii.glob("*.dump"))
            modes = [stat.S_IMODE(d.stat().st_mode) for d in dumps]
            left = [k for k in box.state()["containers"] if k.startswith("codrut-restaurare-")]
            return result, modes, left, stat.S_IMODE(copii.stat().st_mode)
        finally:
            box.close()

    def test_backup_and_restore_pass(self) -> None:
        result, modes, left, dir_mode = self._backup(_state())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("VERDICT COPIA BAZEI: TRECE", result.stdout)
        self.assertEqual(modes, [0o600])
        self.assertEqual(left, [])
        self.assertEqual(dir_mode, 0o700)
        self.assertNotIn("questionnaire", result.stdout)

    def test_dump_failure_exits_four(self) -> None:
        result, _, _, _ = self._backup(_state(dump_rc=1))
        self.assertEqual(result.returncode, 4)

    def test_counts_changing_twice_fail(self) -> None:
        state = _state()
        other = MARTORI.replace("M|users|9", "M|users|10")
        state["containers"]["db1"]["psql"] = [MARTORI, other, MARTORI, other, MARTORI]
        result, _, _, _ = self._backup(state)
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|martorii neschimbati in timpul copiei|PICAT", result.stdout)

    def test_counts_changing_once_are_retried(self) -> None:
        state = _state()
        other = MARTORI.replace("M|users|9", "M|users|10")
        state["containers"]["db1"]["psql"] = [MARTORI, other, other, other]
        state["restore_out"] = other
        result, _, _, _ = self._backup(state)
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_restored_counts_must_match(self) -> None:
        result, _, _, _ = self._backup(_state(restore_out=MARTORI.replace("M|email_sends|7", "M|email_sends|6")))
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|restaurarea = martorii de pe live (9)|PICAT", result.stdout)

    def test_restore_container_must_be_removed(self) -> None:
        result, _, left, _ = self._backup(_state(rm_keeps=True))
        self.assertEqual(result.returncode, 1)
        self.assertIn("POARTA|containerul de restaurare sters|PICAT", result.stdout)

    def test_restore_uses_no_network_no_pull_tmpfs(self) -> None:
        text = (SCRIPTS / "codrut_backup_before_deploy.sh").read_text(encoding="utf-8")
        self.assertIn("--network none --pull never --tmpfs /var/lib/postgresql/data", text)
        self.assertIn("""sh -c 'pg_dump -Fc -U "$POSTGRES_USER" -d "$POSTGRES_DB"'""", text)


def _witness(**over):
    base = {
        "ORA": "ORA|2026-12-22T19:00:00Z|x",
        "BAZA|image_id": PG_ID,
        "BAZA|config_image": "postgres:17-bookworm",
        "BAZA|repodigests": json.dumps(["postgres@" + PG_DIGEST]),
        "BAZA|ref_fixata_id": PG_ID,
        "BAZA|postgres_version": "postgres (PostgreSQL) 17.11",
        "BAZA|started_at": "2026-12-20T10:00:00Z",
        "BAZA|restart_count": "0",
        "BAZA|health": "healthy",
        "BAZA|mount": "volume /var/lib/postgresql/data",
        "JURNAL|ready": "1",
        "JURNAL|incompatible": "0",
        "JURNAL|panic": "0",
        "REDIS|image_id": "sha256:redis",
        "REDIS|started_at": "2026-11-01T00:00:00Z",
        "PS|backend": f"{IMG_24_B}|healthy|2026-12-20|0",
        "PS|worker": f"{IMG_24_B}|fara|2026-12-20|0",
        "PS|frontend": f"{IMG_24_F}|fara|2026-12-20|0",
        "ENV|env-rollback|BACKEND_IMAGE": IMG_24_B,
        "ENV|env-rollback|FRONTEND_IMAGE": IMG_24_F,
        "ENV|env|BACKEND_IMAGE": IMG_24_B,
        "ENV|env|FRONTEND_IMAGE": IMG_24_F,
        "INTOARCERE|BACKEND_IMAGE": "GASITA",
        "INTOARCERE|FRONTEND_IMAGE": "GASITA",
        "1c-a-prompt": "v3.17",
        "1c-e": "certifi=2026.11.20 anyio=4.14.2 PyJWT=2.15.0 dnspython=2.9.2 pyasn1=0.6.5 pillow=13.0.0",
        "PIL": "13.0.0",
        "acord": "eb34c357b1d40607e4ae57eb224c6b0930d8c24f061e5be03e11533e03905ba9",
        "1c-h": "next=15.5.31 sharp=0.35.5",
        "Traceback": "0",
        "cheile": "cheile se pot citi: nu",
        "MARTOR|questionnaire_responses": "6|abc",
        "MIGRAREA": "0082_situatii_persoana_doua",
        "cod 1c-a": "0",
        "cod 1c-c": "0",
        "sume": [("prompts/cody.md", "1" * 64), ("cod/core/config.py", "2" * 64), ("migratii/0082_x.py", "3" * 64),
                 ("migratii/d60b_add_error_details.py", "4" * 64)],
        "py_in_versions": "87",
        "setari": {"tts_enabled": "False", "motor2_cursa_enabled": "False", "replica_zilei_enabled": "False",
                   "push_vapid_public_key": "None", "anthropic_model": ""},
    }
    base.update(over)
    w = base
    lines = [w["ORA"]]
    for k in ("BAZA|image_id", "BAZA|config_image", "BAZA|repodigests", "BAZA|ref_fixata_id", "BAZA|postgres_version",
              "BAZA|started_at", "BAZA|restart_count", "BAZA|health", "BAZA|mount", "JURNAL|ready",
              "JURNAL|incompatible", "JURNAL|panic", "REDIS|image_id", "REDIS|started_at", "PS|backend",
              "PS|worker", "PS|frontend", "INTOARCERE|BACKEND_IMAGE", "INTOARCERE|FRONTEND_IMAGE"):
        if w.get(k) is not None:
            lines.append(f"{k}|{w[k]}")
    for row in CTRL.splitlines():
        k, v = row.split(":", 1)
        lines.append(f"CTRL|{k}|{v.strip()}")
    for s in ("backend", "worker", "frontend", "db", "redis", "traefik"):
        lines.append(f"LOG|{s}|json-file|10m|5")
    for k in ("ENV|env-rollback|BACKEND_IMAGE", "ENV|env-rollback|FRONTEND_IMAGE", "ENV|env|BACKEND_IMAGE", "ENV|env|FRONTEND_IMAGE"):
        lines.append(f"{k}={w[k]}")
    for s in ("backend", "worker"):
        lines.append(f"1b|{s}|CODRUT_VERTEX_REGION=europe-west1")
    lines.append("1c-a:")
    lines.append("1c-a|vertex gemini gemini europe-west1 0 " + w["1c-a-prompt"])
    lines.append("1c-a|prompt=" + w["1c-a-prompt"])
    lines.append("cod 1c-a: " + w["cod 1c-a"])
    lines.append("1c-b|motoare vertex")
    for name, digest in w["sume"]:
        lines.append(f"1c-c|{name}|{digest}")
    lines.append("1c-c|py_in_versions|" + w["py_in_versions"])
    lines.append("cod 1c-c: " + w["cod 1c-c"])
    for s in ("backend", "worker"):
        for k, v in w["setari"].items():
            lines.append(f"1c-d|{s}|{k}={v}")
        lines.append(f"1c-e|{s}|{w['1c-e']}")
        lines.append(f"1c-e|{s}|PIL={w['PIL']}")
        lines.append(f"1c-g|{s}|acord_amprenta={w['acord']}")
    lines.append(f"1c-h|frontend|{w['1c-h']}")
    for s in ("backend", "worker"):
        lines.append(f"1d|{s}|Traceback: {w['Traceback']}")
        lines.append(f"1d|{s}|model_cursa: 0")
        lines.append(f"1d|{s}|practice_voce: 0")
    if w["cheile"] is not None:
        lines.append(f"1d|worker|rand: {w['cheile']}")
    for m in ("questionnaire_assignments", "scoring_results", "result_publications_fara_updated_at", "email_sends",
              "company_projects_show_results", "practice_max_sessions"):
        lines.append(f"MARTOR|{m}|1|x")
    lines.append(f"MARTOR|questionnaire_responses|{w['MARTOR|questionnaire_responses']}")
    lines.append("MARTOR|competency_scores|10|y")
    lines.append("MARTOR|practice_sessions|3")
    lines.append(f"MIGRAREA|{w['MIGRAREA']}")
    return "\n".join(lines) + "\n"


def _after(**over):
    base = dict(
        **{
            "BAZA|config_image": PG_REF,
            "BAZA|started_at": "2026-12-22T19:05:00Z",
            "PS|backend": f"{IMG_25_B}|healthy|2026-12-22|0",
            "PS|worker": f"{IMG_25_B}|fara|2026-12-22|0",
            "PS|frontend": f"{IMG_25_F}|fara|2026-12-22|0",
            "ENV|env|BACKEND_IMAGE": IMG_25_B,
            "ENV|env|FRONTEND_IMAGE": IMG_25_F,
        }
    )
    base.update(over)
    return _witness(**base)


class VerifyTests(unittest.TestCase):
    def _verify(self, before, after, mode="dupa", health=((0, "200"), (300, "200")), sums=True, extra_args=(), prompt_sum="1" * 64):
        with tempfile.TemporaryDirectory() as tmp:
            st = Path(tmp)
            (st / "martori-inainte.txt").write_text(before, encoding="utf-8")
            (st / "martori-dupa.txt").write_text(after, encoding="utf-8")
            (st / "imagini-asteptate.env").write_text(f"BACKEND_IMAGE={IMG_25_B}\nFRONTEND_IMAGE={IMG_25_F}\n", encoding="utf-8")
            if sums:
                (st / "candidat-sume.txt").write_text(
                    f"candidat|prompts/cody.md|{prompt_sum}\ncandidat|cod/core/config.py|{'2' * 64}\ncandidat|migratii/0082_x.py|{'3' * 64}\n"
                    f"candidat|migratii/d60b_add_error_details.py|{'4' * 64}\n",
                    encoding="utf-8",
                )
            (st / "sanatate.txt").write_text(
                "".join(f"SANATATE|dupa-{i + 1}|{1000 + t}|{c}\n" for i, (t, c) in enumerate(health)), encoding="utf-8"
            )
            result = subprocess.run(
                ["bash", str(SCRIPTS / "codrut_verify_after_deploy.sh"), str(st), str(EXPECTATIONS), "--mod", mode, *extra_args],
                check=False, capture_output=True, text=True, timeout=60,
            )
            motiv = (st / "motivul.txt").read_text(encoding="utf-8") if (st / "motivul.txt").exists() else ""
            return result, motiv

    def assertDecision(self, result, code, decision):
        self.assertEqual(result.returncode, code, result.stdout)
        self.assertRegex(result.stdout.splitlines()[-1], rf"^DECIZIE\|{decision}\|\d+$")

    def test_all_good_passes(self) -> None:
        # include o migrare cu „error” in nume: lista de sume ramane o citire
        result, motiv = self._verify(_witness(), _after())
        self.assertDecision(result, 0, "TRECE")
        self.assertEqual(motiv, "")
        for line in result.stdout.splitlines():
            self.assertRegex(line, r"^(POARTA\|(R0|R1|J|S)\|[^|]+\|(TRECE|PICAT \[(CITIT|NECITIT)\]|SARITA \(mod \w+\))|MOTIV\|.*|DECIZIE\|.*)$")

    def test_before_before_pair_passes_and_names_skipped_gates(self) -> None:
        before = _witness()
        result, _ = self._verify(before, before, mode="inainte")
        self.assertDecision(result, 0, "TRECE")
        self.assertIn("SARITA (mod inainte)", result.stdout)

    def test_read_wrong_r1_rolls_back_with_reason(self) -> None:
        result, motiv = self._verify(_witness(), _after(setari={"tts_enabled": "True", "motor2_cursa_enabled": "False",
                                                                 "replica_zilei_enabled": "False", "push_vapid_public_key": "None",
                                                                 "anthropic_model": ""}))
        self.assertDecision(result, 20, "INTOARCERE")
        self.assertIn("1c-d backend tts_enabled", motiv)

    def test_unread_r1_is_not_a_rollback(self) -> None:
        result, motiv = self._verify(_witness(), _after(PIL="EROARE ModuleNotFoundError"))
        self.assertDecision(result, 40, "NEMASURAT")
        self.assertEqual(motiv, "")

    def test_english_error_text_is_unread(self) -> None:
        result, _ = self._verify(_witness(), _after(**{"cod 1c-a": "1", "1c-a-prompt": "Error response from daemon"}))
        self.assertDecision(result, 40, "NEMASURAT")

    def test_traceback_is_only_written(self) -> None:
        result, _ = self._verify(_witness(), _after(Traceback="3"))
        self.assertDecision(result, 0, "TRECE")
        self.assertIn("POARTA|J|1d backend Traceback = 0|PICAT [CITIT]", result.stdout)

    def test_unhealthy_backend_rolls_back(self) -> None:
        result, _ = self._verify(_witness(), _after(**{"PS|backend": f"{IMG_25_B}|unhealthy|x|0"}))
        self.assertDecision(result, 20, "INTOARCERE")

    def test_changed_people_data_stops_without_rollback(self) -> None:
        result, motiv = self._verify(_witness(), _after(**{"MARTOR|questionnaire_responses": "6|zzz", "PIL": "12.0.0"}))
        self.assertDecision(result, 30, "OPRIT_R0")
        self.assertEqual(motiv, "")
        self.assertNotIn("zzz", result.stdout)

    def test_unread_r0_with_read_r1_is_unmeasured(self) -> None:
        result, _ = self._verify(_witness(), _after(**{"MARTOR|questionnaire_responses": None, "PIL": "12.0.0"}).replace(
            "MARTOR|questionnaire_responses|None\n", ""))
        self.assertDecision(result, 40, "NEMASURAT")

    def test_empty_after_file_is_unmeasured(self) -> None:
        result, _ = self._verify(_witness(), "")
        self.assertIn(result.returncode, (30, 40))
        self.assertNotEqual(result.returncode, 20)

    def test_empty_file_sum_is_unread(self) -> None:
        empty = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        result, _ = self._verify(_witness(), _after(), prompt_sum=empty)
        self.assertDecision(result, 40, "NEMASURAT")

    def test_empty_file_in_container_is_a_reading(self) -> None:
        empty = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
        result, _ = self._verify(_witness(), _after(sume=[("prompts/cody.md", empty), ("cod/core/config.py", "2" * 64),
                                                         ("migratii/0082_x.py", "3" * 64),
                                                         ("migratii/d60b_add_error_details.py", "4" * 64)]))
        self.assertDecision(result, 20, "INTOARCERE")

    def test_missing_candidate_sums_are_unmeasured(self) -> None:
        result, _ = self._verify(_witness(), _after(), sums=False)
        self.assertDecision(result, 40, "NEMASURAT")

    def test_two_bad_health_readings_five_minutes_apart_roll_back(self) -> None:
        result, motiv = self._verify(_witness(), _after(), health=((0, "503"), (300, "503")))
        self.assertDecision(result, 20, "INTOARCERE")
        self.assertIn("sanatatea publica", motiv)

    def test_good_reading_between_cancels_the_series(self) -> None:
        result, _ = self._verify(_witness(), _after(), health=((0, "503"), (300, "200"), (600, "503")))
        self.assertDecision(result, 40, "NEMASURAT")

    def test_bad_readings_too_close_do_not_roll_back(self) -> None:
        result, _ = self._verify(_witness(), _after(), health=((0, "503"), (120, "503")))
        self.assertDecision(result, 40, "NEMASURAT")

    def test_unread_health_is_unmeasured(self) -> None:
        result, _ = self._verify(_witness(), _after(), health=((0, "000"), (300, "000")))
        self.assertDecision(result, 40, "NEMASURAT")

    def test_r0_mode_live_down(self) -> None:
        before = _witness()
        result, _ = self._verify(before, before, mode="r0", health=((0, "502"), (300, "502")))
        self.assertDecision(result, 50, "LIVE_JOS")

    def test_r0_mode_data_change(self) -> None:
        result, _ = self._verify(_witness(), _witness(**{"MARTOR|questionnaire_responses": "6|zzz"}), mode="r0")
        self.assertDecision(result, 30, "OPRIT_R0")

    def test_r0_mode_clean(self) -> None:
        result, _ = self._verify(_witness(), _witness(), mode="r0")
        self.assertDecision(result, 0, "TRECE")


class RollbackTests(unittest.TestCase):
    def _rollback(self, state=None, cutover=True, motiv="sanatatea publica\n", migrare="0082_situatii_persoana_doua",
                  rollback_env=None, readonly_env=False):
        state = state or _state()
        state["containers"].update({
            "be": {"name": "be", "project": "codrut-platform", "service": "backend", "config_image": IMG_25_B},
            "wk": {"name": "wk", "project": "codrut-platform", "service": "worker", "config_image": IMG_25_B},
            "fe": {"name": "fe", "project": "codrut-platform", "service": "frontend", "config_image": IMG_25_F},
        })
        box = _Sandbox(state)
        try:
            box.stare.mkdir()
            if cutover:
                (box.stare / "CUTOVER").write_text("x\n")
            if motiv is not None:
                (box.stare / "motivul.txt").write_text(motiv)
            (box.stare / "migrare-inainte.txt").write_text(migrare + "\n")
            (box.stare / "imagini-asteptate.env").write_text(f"BACKEND_IMAGE={IMG_25_B}\nFRONTEND_IMAGE={IMG_25_F}\n")
            (box.stare / "release.txt").write_text("sha-25\n")
            (box.work / ".env").write_text(f"SECRET=x\nBACKEND_IMAGE={IMG_25_B}\nFRONTEND_IMAGE={IMG_25_F}\n")
            (box.work / ".env.rollback").write_text(
                rollback_env if rollback_env is not None else f"SECRET=x\nBACKEND_IMAGE={IMG_24_B}\nFRONTEND_IMAGE={IMG_24_F}\n")
            result = box.run("codrut_auto_rollback.sh", str(box.stare))
            env_now = (box.work / ".env").read_text()
            log = Path(str(box.state_path) + ".log").read_text() if Path(str(box.state_path) + ".log").exists() else ""
            return result, env_now, "compose" in log and " up " in log
        finally:
            box.close()

    def test_good_rollback(self) -> None:
        result, env_now, up = self._rollback()
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("INTOARCERE|GATA|", result.stdout)
        self.assertIn(IMG_24_B, env_now)
        self.assertTrue(up)

    def test_without_cutover_nothing_happens(self) -> None:
        result, env_now, up = self._rollback(cutover=False)
        self.assertEqual(result.returncode, 13)
        self.assertIn(IMG_25_B, env_now)
        self.assertFalse(up)

    def test_without_reason_nothing_happens(self) -> None:
        for motiv in (None, "  \n"):
            result, env_now, up = self._rollback(motiv=motiv)
            self.assertEqual(result.returncode, 11)
            self.assertFalse(up)

    def test_migrated_database_is_not_rolled_back(self) -> None:
        result, _, up = self._rollback(migrare="0081_x")
        self.assertEqual(result.returncode, 3)
        self.assertFalse(up)

    def test_database_on_other_image_is_not_rolled_back(self) -> None:
        state = _state()
        state["containers"]["db1"]["config_image"] = "postgres:17-bookworm"
        result, _, up = self._rollback(state)
        self.assertEqual(result.returncode, 10)
        self.assertFalse(up)

    def test_rollback_file_with_candidate_images_is_refused(self) -> None:
        result, _, up = self._rollback(rollback_env=f"BACKEND_IMAGE={IMG_25_B}\nFRONTEND_IMAGE={IMG_25_F}\n")
        self.assertEqual(result.returncode, 14)
        self.assertFalse(up)

    def test_missing_rollback_images_are_refused(self) -> None:
        state = _state()
        del state["images"][IMG_24_F]
        result, _, up = self._rollback(state)
        self.assertEqual(result.returncode, 5)
        self.assertFalse(up)

    def test_failed_up_exits_seven(self) -> None:
        result, _, _ = self._rollback(_state(up_rc=1))
        self.assertEqual(result.returncode, 7)

    def test_restarted_database_exits_eight(self) -> None:
        result, _, _ = self._rollback(_state(up_restarts_db=True))
        self.assertEqual(result.returncode, 8)

    def test_wrong_image_after_exits_nine(self) -> None:
        result, _, _ = self._rollback(_state(up_wrong="worker"))
        self.assertEqual(result.returncode, 9)


@unittest.skipUnless(ON_LINUX, "cere coreutils GNU (sha256sum)")
class WitnessTests(unittest.TestCase):
    def test_witness_file_is_private_and_screen_is_quiet(self) -> None:
        box = _Sandbox(_state())
        try:
            (box.work / ".env").write_text(f"SECRET=nu-se-tipareste\nBACKEND_IMAGE={IMG_24_B}\n")
            result = box.run("codrut_capture_witnesses.sh", "inainte", str(box.stare))
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertRegex(result.stdout.strip(), r"^scris \S+/martori-inainte\.txt [0-9a-f]{64}$")
            out = box.stare / "martori-inainte.txt"
            self.assertEqual(stat.S_IMODE(out.stat().st_mode), 0o600)
            text = out.read_text()
            self.assertIn("BAZA|image_id|" + PG_ID, text)
            self.assertIn("ENV|env|BACKEND_IMAGE=" + IMG_24_B, text)
            self.assertNotIn("nu-se-tipareste", text)
        finally:
            box.close()


def _workflow_steps():
    text = WORKFLOW.read_text(encoding="utf-8")
    steps = {}
    for block in re.split(r"\n      - name: ", text)[1:]:
        name = block.splitlines()[0].strip()
        m = re.search(r"\n        run: \|\n((?:          .*\n|\s*\n)+)", block + "\n")
        steps[name] = (block, textwrap.dedent(m.group(1)) if m else "")
    return text, steps


class WorkflowStructureTests(unittest.TestCase):
    # Pasii se ruleaza ca pe GitHub: `bash --noprofile --norc -eo pipefail` (proba C a gasit oprirea la codul 20).
    def test_every_step_id_used_in_an_if_exists(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        ids = set(re.findall(r"\n        id: (\w+)", text))
        used = set(re.findall(r"steps\.(\w+)\.", text))
        self.assertTrue(used)
        self.assertLessEqual(used, ids)

    def test_no_public_leaks(self) -> None:
        text = WORKFLOW.read_text(encoding="utf-8")
        self.assertNotIn("upload-artifact", text)
        self.assertNotIn("set -x", text)
        self.assertNotIn("logs --tail", text)
        from_server = re.findall(r'scp -i ~/.ssh/id_rsa "\$SSH_USER@\$HETZNER_VPS_IP:[^"]*"', text)
        self.assertEqual(len(from_server), 1)
        self.assertIn("previous-images.env", from_server[0])
        for script in ("codrut_db_gate.sh", "codrut_backup_before_deploy.sh", "codrut_capture_witnesses.sh",
                       "codrut_verify_after_deploy.sh", "codrut_auto_rollback.sh"):
            body = (SCRIPTS / script).read_text(encoding="utf-8")
            self.assertNotIn("set -x", body)
            self.assertNotRegex(body, r"(?m)^[^#]*\blogs --tail")

    def test_result_line_and_timeout(self) -> None:
        text, steps = _workflow_steps()
        self.assertIn("timeout-minutes: 45", text)
        block, run = steps["Deploy result"]
        self.assertIn("if: always()", block)
        self.assertIn('{\n  echo "REZULTAT: ${REZ} — ${MOT}"', run)
        self.assertIn('[[ "$REZ" == URCAT ]]', run)

    def _run_result(self, **env):
        _, steps = _workflow_steps()
        _, run = steps["Deploy result"]
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp) / "summary.md"
            (Path(tmp) / "codrut-etapa.txt").write_text("copia-bazei\n")
            full = {**os.environ, "RUNNER_TEMP": tmp, "GITHUB_STEP_SUMMARY": str(summary),
                    "CODRUT_PUBLIC_APP_URL": "https://x.example", "DEPLOY_ENVIRONMENT": "prod",
                    "RELEASE_SHA": "abc", "FRONTEND_IMAGE": "f", "BACKEND_IMAGE": "b", **env}
            result = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", run], check=False, capture_output=True, text=True, env=full, timeout=30)
            return result, summary.read_text(encoding="utf-8").splitlines()[0]

    def test_result_mapping(self) -> None:
        cases = [
            (dict(RAMURA="nimic", DECIZIE="N_A_URCAT", PREGATIRE="failure"), 1, "REZULTAT: N_A_URCAT — pasul copia-bazei"),
            (dict(RAMURA="r0", DECIZIE="TRECE"), 1, "REZULTAT: N_A_URCAT — baza a fost repornita si verificata"),
            (dict(RAMURA="r0", DECIZIE="LIVE_JOS"), 1, "REZULTAT: LIVE_JOS"),
            (dict(RAMURA="dupa", DECIZIE="TRECE"), 0, "REZULTAT: URCAT"),
            (dict(RAMURA="dupa", DECIZIE="OPRIT_R0", MOTIV="datele"), 1, "REZULTAT: OPRIT_R0"),
            (dict(RAMURA="dupa", DECIZIE="INTOARCERE", INTOARCERE="INTORS"), 1, "REZULTAT: INTORS"),
            (dict(RAMURA="dupa", DECIZIE="INTOARCERE", INTOARCERE="INTORS_NECITIT"), 1, "REZULTAT: INTORS — sanatatea necitita"),
            (dict(RAMURA="dupa", DECIZIE="INTOARCERE", INTOARCERE="OPRIT_R0", INTOARCERE_COD="13"), 1, "REZULTAT: OPRIT_R0"),
            (dict(RAMURA="dupa", DECIZIE="INTOARCERE", INTOARCERE=""), 1, "REZULTAT: NEMASURAT"),
            (dict(RAMURA="necitit", DECIZIE="NEMASURAT"), 1, "REZULTAT: NEMASURAT"),
            (dict(RAMURA="", DECIZIE=""), 1, "REZULTAT: NEMASURAT"),
        ]
        for env, code, first in cases:
            with self.subTest(env=env):
                result, line = self._run_result(**env)
                self.assertEqual(result.returncode, code, result.stdout + result.stderr)
                self.assertTrue(line.startswith(first), line)

    def _run_step(self, name, fake_ssh, curl_codes=("200",), stare_created=True, **env):
        _, steps = _workflow_steps()
        _, run = steps[name]
        with tempfile.TemporaryDirectory() as tmp:
            t = Path(tmp)
            b = t / "bin"
            b.mkdir()
            _write_executable(b / "ssh", "#!/bin/bash\n" + fake_ssh)
            (t / "curl-codes").write_text("\n".join(curl_codes) + "\n")
            _write_executable(b / "curl", '#!/bin/bash\nf="$(dirname "$0")/../curl-codes"\nc=$(head -1 "$f"); '
                                          'tail -n +2 "$f" > "$f.n"; [ -s "$f.n" ] && mv "$f.n" "$f" || rm -f "$f.n"; printf %s "$c"\n')
            _write_executable(b / "sleep", "#!/bin/sh\necho sleep >> \"$(dirname \"$0\")/../sleeps\"\n")
            if stare_created:
                (t / "codrut-stare-creata").write_text("")
            (t / "codrut-stare-dir.txt").write_text("/opt/codrut-backups/urcare-x\n")
            out = t / "output"
            full = {**os.environ, "PATH": f"{b}:{os.environ['PATH']}", "RUNNER_TEMP": tmp, "GITHUB_OUTPUT": str(out),
                    "SSH_USER": "u", "HETZNER_VPS_IP": "h", "CODRUT_PUBLIC_APP_URL": "https://x.example", **env}
            result = subprocess.run(["bash", "--noprofile", "--norc", "-eo", "pipefail", "-c", run], check=False, capture_output=True, text=True, env=full, timeout=30)
            outputs = dict(l.split("=", 1) for l in out.read_text().splitlines() if "=" in l) if out.exists() else {}
            sleeps = (t / "sleeps").read_text().count("sleep") if (t / "sleeps").exists() else 0
            return result, outputs, sleeps

    SSH_VERIFY = textwrap.dedent("""\
        cmd="${@: -1}"
        case "$cmd" in
          *BAZA_ATINSA*) printf 'BAZA_ATINSA|%s\\nCUTOVER|%s\\n' "$SEMN_BAZA" "$SEMN_CUTOVER" ;;
          *sanatate.txt*) cat >/dev/null ;;
          *codrut_capture_witnesses*) echo scris ;;
          *codrut_verify_after_deploy*) printf '%b' "$VERIFY_OUT"; exit "$VERIFY_RC" ;;
          *motivul.txt*) echo "$MOTIVUL" ;;
        esac
        """)

    def test_verification_branches(self) -> None:
        cases = [
            (dict(SEMN_BAZA="NU", SEMN_CUTOVER="NU"), {"ramura": "nimic", "decizie": "N_A_URCAT"}),
            (dict(SEMN_BAZA="", SEMN_CUTOVER=""), {"ramura": "necitit", "decizie": "NEMASURAT"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="DECIZIE|TRECE|0\\n", VERIFY_RC="0"), {"ramura": "dupa", "decizie": "TRECE"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="MOTIV|x\\nDECIZIE|INTOARCERE|2\\n", VERIFY_RC="20", MOTIVUL="DA"),
             {"decizie": "INTOARCERE"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="DECIZIE|INTOARCERE|2\\n", VERIFY_RC="20", MOTIVUL="NU"),
             {"decizie": "NEMASURAT"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="DECIZIE|INTOARCERE|2\\n", VERIFY_RC="1", MOTIVUL="DA"),
             {"decizie": "NEMASURAT"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="", VERIFY_RC="255", MOTIVUL="DA"), {"decizie": "NEMASURAT"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="NU", VERIFY_OUT="DECIZIE|LIVE_JOS|1\\n", VERIFY_RC="50"), {"ramura": "r0", "decizie": "LIVE_JOS"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="DECIZIE|LIVE_JOS|1\\n", VERIFY_RC="50"), {"decizie": "NEMASURAT"}),
            (dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="DECIZIE|OPRIT_R0|1\\n", VERIFY_RC="30"), {"decizie": "OPRIT_R0"}),
        ]
        for env, expected in cases:
            with self.subTest(env=env):
                env = {"VERIFY_OUT": "", "VERIFY_RC": "0", "MOTIVUL": "NU", **env}
                _, outputs, _ = self._run_step("Verify after deploy", self.SSH_VERIFY, **env)
                for k, v in expected.items():
                    self.assertEqual(outputs.get(k), v, (env, outputs))

    def test_verification_without_server_state_is_nothing_changed(self) -> None:
        _, outputs, sleeps = self._run_step("Verify after deploy", self.SSH_VERIFY, stare_created=False)
        self.assertEqual(outputs, {"ramura": "nimic", "decizie": "N_A_URCAT"})
        self.assertEqual(sleeps, 0)

    def test_a_late_bad_reading_gets_a_third_reading(self) -> None:
        env = dict(SEMN_BAZA="DA", SEMN_CUTOVER="DA", VERIFY_OUT="DECIZIE|TRECE|0\\n", VERIFY_RC="0", MOTIVUL="NU")
        _, _, sleeps = self._run_step("Verify after deploy", self.SSH_VERIFY, curl_codes=("200", "503", "200"), **env)
        self.assertEqual(sleeps, 2)
        _, _, sleeps = self._run_step("Verify after deploy", self.SSH_VERIFY, curl_codes=("200", "200"), **env)
        self.assertEqual(sleeps, 1)

    def test_rollback_result_table(self) -> None:
        ssh = 'cmd="${@: -1}"\ncase "$cmd" in *codrut_auto_rollback*) printf "%b" "$RB_OUT"; exit "$RB_RC";; *) cat >/dev/null;; esac\n'
        cases = [
            ("0", "INTOARCERE|GATA|x\\n", ("200", "200"), "INTORS"),
            ("0", "INTOARCERE|GATA|x\\n", ("200", "000"), "INTORS_NECITIT"),
            ("0", "INTOARCERE|GATA|x\\n", ("200", "502"), "LIVE_JOS"),
            ("0", "fara rand de final\\n", ("200",), "LIVE_JOS"),
        ] + [(c, "", ("200",), "OPRIT_R0") for c in ("3", "4", "5", "6", "10", "11", "13", "14")] + [
            (c, "", ("200",), "LIVE_JOS") for c in ("7", "8", "9", "12")] + [("255", "", ("200",), "NEMASURAT"), ("1", "", ("200",), "NEMASURAT")]
        for rc, out, codes, expected in cases:
            with self.subTest(rc=rc, codes=codes):
                _, outputs, _ = self._run_step("Automatic rollback", ssh, curl_codes=codes, RB_OUT=out, RB_RC=rc)
                self.assertEqual(outputs.get("rezultat"), expected)


if __name__ == "__main__":
    unittest.main()
