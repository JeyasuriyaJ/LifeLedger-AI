"""Run HTTP or browser checks against a fresh loopback PostgreSQL cluster."""
import argparse
import base64
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pg-bin", type=Path, help="PostgreSQL 17 bin directory (default: PATH)")
    parser.add_argument("--documents", action="store_true", help="enable the private worker and local object store")
    parser.add_argument("tests", nargs="*", default=["acceptance.LedgerWorkflows"])
    args = parser.parse_args()
    # Migration tests need their own historical schema. Restore drills also
    # replace their disposable database, so never mix them with ledger tests.
    groups = {}
    for test in args.tests:
        module = test.partition(".")[0]
        group = module if module in {"migration_acceptance", "recovery_acceptance"} else "current"
        groups.setdefault(group, []).append(test)
    if len(groups) > 1:
        failed = False
        for group, tests in groups.items():
            print(f"Starting isolated {group} database", flush=True)
            cmd = [sys.executable, str(Path(__file__).resolve())]
            if args.pg_bin:
                cmd.extend(["--pg-bin", str(args.pg_bin)])
            if args.documents and group != "migration_acceptance":
                cmd.append("--documents")
            if subprocess.run(cmd + tests).returncode:
                failed = True
        return int(failed)
    scripts = Path(__file__).resolve().parent
    initdb = str(args.pg_bin / "initdb") if args.pg_bin else shutil.which("initdb")
    if not initdb:
        parser.error("PostgreSQL initdb was not found. Supply --pg-bin.")
    pg_ctl = str(Path(initdb).with_name("pg_ctl"))
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = str(sock.getsockname()[1])
        with socket.socket() as api_socket:
            api_socket.bind(("127.0.0.1", 0))
            api_port = str(api_socket.getsockname()[1])
    user = "ledger_fixture"
    password = secrets.token_urlsafe(32)
    env = dict(os.environ, DATABASE_USER=user, DATABASE_PASSWORD=password, PGUSER=user, PGPASSWORD=password,
               PGHOST="127.0.0.1", PGPORT=port, PGDATABASE="postgres", TEST_DISPOSABLE_CLUSTER="1",
               TEST_DATABASE_URL=f"jdbc:postgresql://127.0.0.1:{port}/postgres",
               TEST_API_PORT=os.environ.get("TEST_API_PORT",api_port),
               JWT_SECRET=base64.b64encode(secrets.token_bytes(32)).decode(),
               TEST_WITH_DOCUMENTS="1" if args.documents else "0", REMINDER_LEAD_DAYS="2",
               REMINDER_GENERATION_INTERVAL_MS="300", PYTHONPATH=str(scripts))
    env["PATH"] = str(Path(initdb).parent) + os.pathsep + env["PATH"]
    # Keep re-starts within a test on the same build even if Maven packages another JAR.
    jar = Path(env.get("TEST_BACKEND_JAR", scripts.parent / "backend/target/lifeledger-0.1.0.jar"))
    if not jar.is_file():
        parser.error("Build the backend JAR before running acceptance tests.")
    with tempfile.TemporaryDirectory(prefix="lifeledger-check-") as folder:
        temp = Path(folder)
        data = temp / "db"
        env["TEST_BACKEND_JAR"] = str(temp / "fixture.jar")
        shutil.copyfile(jar, env["TEST_BACKEND_JAR"])
        pwfile = temp / "initial-password"
        pwfile.write_text(password, encoding="ascii")
        subprocess.run([initdb, "-D", data, "-U", user, "--auth=scram-sha-256",
                        "--locale=C", "-E", "UTF8", f"--pwfile={pwfile}"], check=True, stdout=subprocess.DEVNULL)
        pwfile.unlink()
        subprocess.run([pg_ctl, "-D", data, "-l", temp / "postgres.log", "-o", f"-p {port} -h 127.0.0.1",
                        "-w", "start"], check=True)
        try:
            return subprocess.run([sys.executable, "-m", "unittest", "-v", *args.tests],
                                  cwd=scripts.parent, env=env).returncode
        finally:
            subprocess.run([pg_ctl, "-D", data, "-m", "fast", "-w", "stop"], check=True)


if __name__ == "__main__":
    sys.exit(main())
