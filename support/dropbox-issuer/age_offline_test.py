"""Two-stage offline age retrieval fixture. Run only in disposable Debian containers."""
import hashlib
import http.server
import os
from pathlib import Path
import pwd
import shutil
from unittest.mock import patch
import ssl
import subprocess
import sys
import tempfile
import threading

ROOT = Path("/fixture")
HERE = Path(__file__).resolve().parent


def run(*args, **kwargs):
    return subprocess.run(args, check=True, capture_output=True, **kwargs).stdout


def prepare():
    # Only the public signing key and signed index leave this container.
    os.environ["GNUPGHOME"] = tempfile.mkdtemp()
    run("gpg", "--batch", "--passphrase", "", "--quick-gen-key", "Fixture <test@example.invalid>",
        "rsa2048", "sign", "1d")
    (ROOT / "fixture.gpg").write_bytes(run("gpg", "--export"))
    pkg = Path(tempfile.mkdtemp())
    (pkg / "DEBIAN").mkdir()
    (pkg / "usr/bin").mkdir(parents=True)
    shutil.copy(ROOT / "age", pkg / "usr/bin/age")
    arch = run("dpkg", "--print-architecture").decode().strip()
    (pkg / "DEBIAN/control").write_text(f"Package: age\nVersion: 99.0\nArchitecture: {arch}\n"
                                       "Maintainer: Fixture <test@example.invalid>\nDescription: offline age\n")
    run("dpkg-deb", "--build", pkg, "age.deb")
    index = run("dpkg-scanpackages", ".", "/dev/null")
    Path("Packages").write_bytes(index)
    date = run("date", "-Ru").decode().strip()
    Path("Release").write_text(f"Date: {date}\nSHA256:\n {hashlib.sha256(index).hexdigest()} {len(index)} Packages\n")
    run("gpg", "--batch", "--clearsign", "-o", "InRelease", "Release")


def test():
    import package_offline_test
    sys.path.insert(0, str(HERE.parents[1] / "scripts"))
    import client
    installed = Path("/usr/bin/age")
    if installed.exists():
        installed.rename("/tmp/original-age")
    shutil.copy(ROOT / "age-keygen", "/usr/bin/age-keygen")
    tmp = Path(tempfile.mkdtemp())
    tmp.chmod(0o755)
    os.chdir(tmp)
    run("openssl", "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-subj", "/CN=localhost",
        "-addext", "subjectAltName=IP:127.0.0.1", "-keyout", "key", "-out", "cert")
    apt = pwd.getpwnam("_apt")
    requests = []
    observed = []

    def download_users():
        users = {}
        for path in Path("/proc").glob("[0-9]*/status"):
            try:
                fields = dict(line.split(":", 1) for line in path.read_text().splitlines())
            except FileNotFoundError:
                continue
            name = fields["Name"].strip()
            if name in ("apt-get", "https", "http"):
                users[name] = int(fields["Uid"].split()[1])
        return users

    mode = "ok"

    class Repo(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def do_GET(self):
            name = self.path.split("/")[-1]
            if name not in ("Packages", "Release", "InRelease", "age.deb"):
                return self.send_error(404)
            data = (ROOT / name).read_bytes()
            if name == "age.deb":
                requests.append(self.path)
                observed.append(download_users())
                if mode == "redirect":
                    self.send_response(302)
                    self.send_header("Content-Length", "0")
                    self.send_header("Location", "/alternate/age.deb")
                    self.end_headers()
                    return
                if mode == "down":
                    self.send_response(503)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                if mode == "tamper":
                    data = b"x" + data[1:]
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):
            pass

    server = http.server.HTTPServer(("127.0.0.1", 0), Repo)
    tls = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    tls.load_cert_chain("cert", "key")
    server.socket = tls.wrap_socket(server.socket, server_side=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    source = tmp / "test.list"
    source.write_text(f"deb [signed-by=/fixture/fixture.gpg] https://127.0.0.1:{server.server_port}/ ./\n")
    config = Path("/etc/apt/apt.conf.d/99-disposable-age")
    options = (f'Dir::Etc::sourcelist "{source}";\nDir::Etc::sourceparts "-";\n'
               'Acquire::Retries "0";\nAcquire::https::Proxy "DIRECT";\n')
    config.write_text(options + f'Acquire::https::CaInfo "{tmp}/cert";\n')
    try:
        run("apt-get", "-o", "APT::Update::Error-Mode=any", "update")
    except subprocess.CalledProcessError as exc:
        print(exc.stdout, exc.stderr)
        raise
    for mode in ("ok", "tamper", "redirect", "down", "untrusted"):
        requests.clear()
        if mode == "untrusted":
            config.write_text(options)
        with tempfile.TemporaryDirectory() as work:
            try:
                binary = client.packaged_age(Path(work), True)
            except subprocess.CalledProcessError:
                assert mode != "ok" and not (Path(work) / "age-package").exists()
            else:
                assert mode == "ok" and binary.read_bytes() == (ROOT / "age").read_bytes()
                run(binary, "--version")
            assert len(requests) == (0 if mode == "untrusted" else 1), requests
            assert not installed.exists()
            print(mode, "PASS")
    config.write_text(options + f'Acquire::https::CaInfo "{tmp}/cert";\n')
    mode = "ok"
    requests.clear()
    # Simulate a downloader modifying the verified package before extraction.
    mode = "ok"
    original_run = subprocess.run
    for attack in ("replace", "symlink"):
        def replace(args, **kwargs):
            result = original_run(args, **kwargs)
            if args[0] == "apt-get" and "--print-uris" not in args:
                deb, = kwargs["cwd"].glob("*.deb")
                if attack == "replace":
                    deb.write_bytes(b"x" * deb.stat().st_size)
                else:
                    deb.unlink()
                    deb.symlink_to(ROOT / "age.deb")
            return result

        with tempfile.TemporaryDirectory() as work, patch.object(subprocess, "run", replace):
            try:
                client.packaged_age(Path(work), True)
            except (ValueError, OSError):
                assert not (Path(work) / "age.deb").exists()
            else:
                raise AssertionError("Downloader substitution accepted")
    assert len(requests) == 2
    requests.clear()
    print("post-download replacement and symlink refused PASS")
    original = source.read_text()
    for invalid in (original.replace("signed-by=", "trusted=no signed-by="),
                    original.replace("https://", "http://")):
        source.write_text(invalid)
        with tempfile.TemporaryDirectory() as work:
            try:
                client.packaged_age(Path(work), True)
            except subprocess.CalledProcessError:
                assert not requests and not list(Path(work).glob("*.deb"))
            else:
                raise AssertionError("Unsafe package accepted")
    source.write_text(original)
    print("untrusted source and HTTP refused PASS")
    def interrupted(commands):
        nonlocal mode
        mode = "down"
        before = set(Path("/var/tmp").glob("wsprrypi-support-*"))
        package_offline_test.command_test(commands[1], True, age_failure=True)
        directory, = set(Path("/var/tmp").glob("wsprrypi-support-*")) - before
        assert len(list(directory.glob("*.tar.gz"))) == 1
        assert not list(directory.glob("*.age")) and not list(directory.glob("*.receipt.json"))
        assert len(requests) == 1
        requests.clear()
        mode = "ok"
        print("failed download retained archive before send consent and PIN PASS")

    package_offline_test.main(interrupted)
    # The incompatible issuer case also encrypts before the protocol rejection.
    assert len(requests) == 9 and not installed.exists(), requests
    assert all(row.get("apt-get") == apt.pw_uid and row.get("https", row.get("http")) == apt.pw_uid
               for row in observed), observed
    directories = list(Path("/var/tmp").glob("wsprrypi-support-*"))
    assert len(directories) == 10
    for directory in directories:
        assert directory.stat().st_mode & 0o777 == 0o700
        assert directory.stat().st_uid == 0
        run("sh", "-c", 'test ! -r "$1" && test ! -w "$1" && test ! -x "$1"', "probe", directory,
            user=apt.pw_uid, group=apt.pw_gid, extra_groups=[], cwd="/")
    assert not list(Path("/var/tmp").glob("wsprrypi-age-*"))
    print("APT and HTTPS helper UID, private diagnostics and cleanup PASS")
    server.shutdown()
    server.server_close()
    print("nine temporary HTTPS downloads, no installed age PASS")


if __name__ == "__main__":
    if not Path("/.dockerenv").exists() or any(int(p.read_text(), 16) & 1
            for p in Path("/sys/class/net").glob("*/flags") if p.parent.name != "lo"):
        sys.exit("Requires disposable Docker with --network none")
    os.chdir(ROOT)
    if sys.argv[1:] == ["prepare"]:
        prepare()
    else:
        test()
