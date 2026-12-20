"""Private WsprryPi support intake for a terminal on a Raspberry Pi."""
import datetime
import getpass
import warnings
import hashlib
import http.client
import pwd
import stat
import json
import os
import re
import secrets
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

from support_upload import (AllowanceUnavailable, DIRECT_ORIGIN, MAX_ARCHIVE,
                            MAX_ENCRYPTED, hashes, upload_pair)


def packaged_age(work, direct=False):
    executable = Path("/usr/bin/age")
    if executable.is_file():
        return executable
    print("Fetching the distribution's age package for this run.")
    apt = pwd.getpwnam("_apt")
    if not apt.pw_uid:
        raise ValueError("Invalid download account")
    options = ["-o", "APT::Get::AllowUnauthenticated=false"]
    package = work / "age.deb"
    with tempfile.TemporaryDirectory(prefix="wsprrypi-age-", dir="/var/tmp") as tmp:
        root = Path(tmp)
        downloads = root / "downloads"
        downloads.mkdir(mode=0o700)
        os.chown(downloads, apt.pw_uid, apt.pw_gid)
        if direct:
            methods = root / "methods"
            methods.mkdir()
            (methods / "https").symlink_to("/usr/lib/apt/methods/https")
            methods.chmod(0o711)
            options.extend(["-o", f"Dir::Bin::Methods={methods}/", "-o", "Acquire::https::AllowRedirect=false"])
        root.chmod(0o711)
        command = ["apt-get", *options, "download", "age"]
        # Keep the expected digest outside the downloader's write boundary.
        info = subprocess.check_output(["apt-get", "--print-uris", *command[1:]], cwd=root, text=True)
        _, filename, size, digest = info.strip().rsplit(maxsplit=3)
        if ("\n" in info.strip() or not re.fullmatch(r"age_[^/]+\.deb", filename)
                or not re.fullmatch("SHA256:[a-f0-9]{64}", digest) or not 0 < int(size) <= 64 * 1024 * 1024):
            raise ValueError("Invalid age package metadata")
        subprocess.run(command, cwd=downloads, check=True, user=apt.pw_uid,
                       group=apt.pw_gid, extra_groups=[])
        # Snapshot before verification so a replaced file cannot reach root extraction.
        fd = os.open(downloads / filename, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise ValueError("Invalid age package")
            data = stream.read(int(size) + 1)
        if len(data) != int(size) or hashlib.sha256(data).hexdigest() != digest[7:]:
            raise ValueError("Age package changed")
        package.write_bytes(data)
    subprocess.run(["dpkg-deb", "-x", package, work / "age-package"], check=True)
    return work / "age-package/usr/bin/age"


def confirm(prompt):
    with open("/dev/tty", "w", encoding="utf-8") as output:
        print(prompt + " [y/N] ", file=output, end="", flush=True)
    with open("/dev/tty", encoding="utf-8") as tty:
        return tty.readline().strip().lower() in ("y", "yes")


def read_pin():
    with warnings.catch_warnings():
        warnings.simplefilter("error", getpass.GetPassWarning)
        pin = getpass.getpass("Private six-digit invitation PIN (empty cancels): ")
    if not re.fullmatch("[0-9]{6}", pin):
        raise AllowanceUnavailable("Cancelled or invalid PIN. Keep both files.")
    return pin


def check_policy(work):
    try:
        import policy
        with zipfile.ZipFile(sys.argv[0]) as app:
            return policy.authorize(app, work)
    except Exception:
        raise AllowanceUnavailable("Signed intake policy unavailable, disabled, or incompatible. Keep local files and contact the maintainer.") from None


USAGE = """Usage after the verified package filename:
  https://support.wsprrypi.net ISSUE_NUMBER   Eligible initial submission only
  https://support.wsprrypi.net --invitation   Private support or follow-up, even with an existing issue
Use one method. Never include a PIN on the command line. Connect over SSH and enter it only at final send."""


def main(origin, issue):
    invitation = issue == "--invitation"
    if not re.fullmatch(r"https://[a-z0-9.-]+", origin) or not (invitation or re.fullmatch(r"[1-9][0-9]{0,9}", issue)):
        raise ValueError("Expected an HTTPS Worker origin and an issue number or --invitation")
    if origin == DIRECT_ORIGIN:
        if invitation:
            print("Private submission or follow-up. No GitHub account required. Enter the maintainer-issued PIN only at final send.")
            print("Your description and contact details go in the encrypted bundle. The maintainer can associate the case with an existing issue.")
        else:
            print("Support Inbox decides whether this initial issue submission is eligible.")
            print("Have a PIN? Stop here and use --invitation without the issue number for a fresh bundle, including for follow-ups.")
    os.umask(0o077)
    os.chdir("/")
    case = "-".join("".join(secrets.choice("0123456789ABCDEFGHJKMNPQRSTVWXYZ") for _ in range(4)) for _ in range(3))
    artifact = secrets.token_hex(16)
    issue_url = None if invitation else "https://github.com/WsprryPi/WsprryPi/issues/" + issue
    out = Path(tempfile.mkdtemp(prefix="wsprrypi-support-", dir="/var/tmp"))
    print(f"Keeping private support files in {out}", flush=True)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        work = Path(tmp)
        with zipfile.ZipFile(sys.argv[0]) as app:
            direct = "support-inbox" in app.namelist()
            if direct != (origin == DIRECT_ORIGIN) or (invitation and not direct):
                raise ValueError("Wrong Support Inbox issuer")
            key = json.loads(app.read("key.json"))
            collector = work / "collector.sh"
            collector.write_bytes(app.read("collector.sh"))
        # The installed version may be unknowable after a broken installation.
        if invitation:
            context = ["--context-kind", "no_github"]
            for name, prompt in (("problem-description", "Problem description"), ("contact", "Private follow-up contact")):
                path = work / name
                path.write_text(input(prompt + " (do not include the PIN): ").strip())
                context.extend(["--" + name + "-file", str(path)])
        else:
            context = ["--github-issue", issue_url]
        subprocess.run(["bash", str(collector), "--case-id", case, *context,
                        "--project-version", "0.0.0-unknown", "--output-dir", str(out)], check=True)
        result_path, = out.glob("*.result.json")
        result = json.loads(result_path.read_bytes())
        archive = out / result["archive_filename"]
        archive_size = archive.stat().st_size
        if not 0 < archive_size <= MAX_ARCHIVE:
            raise ValueError("Archive exceeds intake size limit or is empty")
        digest, _ = hashes(archive)
        if not result["manifest_included"] or result["case_id"] != case or digest != result["sha256"]:
            raise ValueError("Archive verification failed")
        with tarfile.open(archive, "r:gz") as bundle:
            manifest = json.load(bundle.extractfile("bundle/manifest.json"))
        destination = "private invitation" if invitation else f"issue #{issue}"
        if (manifest["case_id"] != case or manifest["project_id"] != "wsprrypi"
                or manifest["support_context"]["issue_url"] != issue_url
                or manifest["support_context"]["kind"] != ("no_github" if invitation else "existing_github_issue")):
            raise ValueError("Archive context mismatch")
        print(f"Case {case} for {destination}: {archive} ({archive_size} bytes)")
        print("Includes:", ", ".join(manifest["privacy_categories"]))
        for warning in manifest["collection_warnings"]:
            print("Collection warning:", warning)
        print(f"Inspect from another SSH session with: sudo tar -tzf {archive}")
        print(f"Read a listed text file with: sudo tar -xOzf {archive} bundle/README.txt")
        print("The readable .tar.gz stays on the Pi. The receipt includes the original filename (which can contain the hostname), sizes, hashes, and any issue number.")
        if not confirm("Encrypt this reviewed archive locally?"):
            print("Cancelled. The readable archive is available locally.")
            return
        if direct:
            policy_binding = check_policy(work)
            if policy_binding[1:] != (key["key_id"], key["recipient"]):
                raise ValueError("Recipient mismatch")
        name = f"wsprrypi-support-{case}-{artifact}.tar.gz.age"
        encrypted = out / name
        subprocess.run([str(packaged_age(work, direct)), "-r", key["recipient"], "-o", str(encrypted), str(archive)], check=True)
        if hashes(archive)[0] != digest:
            raise ValueError("Archive changed after review")
        cipher_sha, cipher_dropbox = hashes(encrypted)
        receipt = out / (name + ".receipt.json")
        expected_receipt = (json.dumps(dict(
            schema_version=1, project_id="wsprrypi", case_id=case, artifact_id=artifact,
            created_at_utc=datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            archive_filename=archive.name, archive_size=archive_size, archive_sha256=digest,
            encrypted_filename=name, encrypted_size=encrypted.stat().st_size, encrypted_sha256=cipher_sha,
            bundle_encryption_key_id=key["key_id"], issue_url=issue_url,
            upload_state="encrypted_artifact_downloaded",
        )) + "\n").encode()
        receipt.write_bytes(expected_receipt)
        print(f"Saved {encrypted} and {receipt}. Keep both files.")
        if direct:
            print("Service availability does not confirm issue eligibility or PIN validity. To change methods, start a new collection.")
        if not confirm("Send the encrypted file and readable receipt to Dropbox for maintainer review?"):
            return
        pin = read_pin() if invitation else None
        if direct and check_policy(work) != policy_binding:
            raise AllowanceUnavailable("Policy changed. Keep both files.")
        while True:
            try:
                upload_pair(origin, None if invitation else issue, encrypted, receipt,
                            (cipher_sha, cipher_dropbox), expected_receipt, pin)
                break
            except (OSError, http.client.HTTPException, KeyError, ValueError, RecursionError) as error:
                if origin == DIRECT_ORIGIN:
                    raise AllowanceUnavailable("Transfer unconfirmed. Keep both files and your case ID. Ask the maintainer to check before trying again. The issue allowance or PIN may already be used.") from None
                print(f"Upload incomplete: {error}. Local files are retained.", file=sys.stderr)
                if not confirm("Request fresh links and retry the same files?"):
                    raise SystemExit(1)
    print(f"Dropbox accepted the encrypted bundle and receipt. Both content hashes matched. Maintainer review is pending. Keep case ID {case} for follow-up.")


if __name__ == "__main__":
    if sys.argv[1:] in (["-h"], ["--help"]):
        print(USAGE)
        sys.exit(0)
    if len(sys.argv) != 3 or not (sys.argv[2] == "--invitation" or re.fullmatch("[1-9][0-9]{0,9}", sys.argv[2])):
        sys.exit(USAGE)
    try:
        main(*sys.argv[1:])
    except (KeyboardInterrupt, EOFError, getpass.GetPassWarning):
        sys.exit("Interrupted. Keep local files and your case ID. If sending began, delivery is unconfirmed. Check with the maintainer before trying again.")
    except AllowanceUnavailable as exc:
        sys.exit(f"Support collection or transfer failed: {exc}")
    except (OSError, ValueError, KeyError, subprocess.CalledProcessError, http.client.HTTPException):
        sys.exit("Support collection or transfer failed. Keep local files and contact the maintainer.")
