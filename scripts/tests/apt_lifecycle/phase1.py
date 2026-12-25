"""Run only in the disposable, network-isolated Phase 1 Docker recipe."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

pkg = "rp1-gpclk-dkms"
app = "wsprrypi"
state = Path("/fixture/station")
repo = Path("/fixture/feed")
hook = Path("/fixture/guard")
old = Path("/fixture/released.deb")
legacy = Path("/usr/local/bin/wsprrypi")
receipt = Path("/var/lib/rp1-gpclk-dkms/provider-installation.json")
active = Path("/etc/apt/sources.list.d/phase1.list")

def run(*args, **kw):
    print("+", *args, flush=True)
    return subprocess.run(args, check=True, **kw)

def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def version(name):
    p = subprocess.run(["dpkg-query", "-W", "-f=${db:Status-Status} ${Version}", name], capture_output=True, text=True)
    return p.stdout if not p.returncode else "absent"

def snapshot():
    paths = [legacy, Path("/usr/bin/wsprrypi"), receipt, Path("/fixture/recovery")]
    paths.extend(sorted(Path("/lib/modules").glob("*/updates/dkms/rp1*.ko*")))
    paths.extend(sorted(Path("/var/lib/dpkg/info").glob(pkg+".*")))
    return {str(p): [p.lstat().st_mode,p.lstat().st_uid,p.lstat().st_gid,digest(p)] if p.is_file() else None for p in paths} | {k: version(k) for k in (app,pkg)}

def build(name, ver):
    root = Path("/tmp")/(name+ver)
    (root/"DEBIAN").mkdir(parents=True)
    control = f"Package: {name}\nVersion: {ver}\nArchitecture: all\nMaintainer: Fixture <fixture@example.invalid>\nDescription: disposable phase 1 ordering fixture\n"
    if name == app:
        floor = "1.1.3-1" if sys.argv[1]=="first" and ver=="2" else "1.1.2-1"
        control += f"Depends: {pkg} (>= {floor})\n"
        payload = root/"usr/bin/wsprrypi"
        payload.parent.mkdir(parents=True)
        payload.write_text(f"#!/bin/sh\necho {ver}\n")
        payload.chmod(0o755)
    (root/"DEBIAN/control").write_text(control)
    for script in ("preinst", "postinst", "prerm"):
        target = root/"DEBIAN"/script
        target.write_text(f"#!/bin/sh\necho 'FIXTURE {name} {ver} {script}' \"$@\" >&2\n")
        target.chmod(0o755)
    output = Path("/fixture")/f"{name}_{ver}_all.deb"
    run("dpkg-deb","--build",str(root),str(output))
    return output

def main(case):
    assert Path("/.dockerenv").exists() and not active.exists()
    assert os.getuid()==0 and digest(old)=="30fd5b49902bbf7aff522d21794776dfd7fa54f4fb2f6f94f3a80ccd766f1da6"
    assert case in ("first","first-keep","application","provider","combined","race")
    repo.mkdir()
    run("dpkg","-i",str(old))
    assert version(pkg)=="installed 1.1.2-1"
    # The released passive preflight refuses the presence of a managed receipt.
    receipt.parent.mkdir(parents=True,exist_ok=True)
    receipt.write_text("fixture only; presence probe\n")
    check=subprocess.run(["python3","-I","/usr/libexec/rp1-gpclk-dkms/package_preflight.py","remove"],capture_output=True,text=True)
    print("MANAGED RECEIPT",check.returncode,check.stderr.strip(),flush=True)
    assert check.returncode and str(receipt).lstrip("/") in check.stderr and receipt.is_file()
    receipt.unlink()  # Only the synthetic probe created above.
    app_release=Path("/input/wsprrypi-aarch64-trixie")
    assert digest(app_release)=="599851291ef24fa94b30fe6484a69c7229a8259e3cd53118afcd0888b22535c2"
    shutil.copyfile(app_release,legacy)
    legacy.chmod(0o755)
    Path("/fixture/recovery").write_text("synthetic recovery inputs\n")
    if case in ("application","combined","race"):
        run("dpkg","-i",str(build(app,"1")))
    incoming = []
    if case != "provider":
        incoming.append(build(app,"2"))
    if case not in ("application","first-keep","race"):
        incoming.append(build(pkg,"1.1.3-1"))
    for archive in incoming:
        shutil.copyfile(archive,repo/archive.name)
    with (repo/"Packages").open("w") as out:
        run("dpkg-scanpackages",".",cwd=repo,stdout=out)
    # Install guard and hook before enabling the project source. Default hook protocol is v1.
    shutil.copyfile("/input/guard.py",hook)
    hook.chmod(0o755)
    Path("/etc/apt/apt.conf.d/99-phase1").write_text('DPkg::Pre-Install-Pkgs { "/fixture/guard"; };\nDPkg::Options { "--debug=2"; };\n')
    state.mkdir()
    binding = dict(artifacts={p.name:digest(p) for p in incoming}, installed={n:version(n) for n in (app,pkg)}, receipt="fixture-digest", identity="fixture-pi", ownership="attributed", maintenance="idle", inhibition="held")
    grant = state/"grant"
    grant.write_text(json.dumps(binding))
    current = state/"observed"
    current.write_text(json.dumps(binding))
    assert not active.exists()
    # Offline, isolated local test source only.
    active.write_text("deb [trusted=yes] file:/fixture/feed ./\n")
    os.environ.update(DEBIAN_FRONTEND="noninteractive")
    Path("/etc/apt/apt.conf.d/98-phase1-sources").write_text('Dir::Etc::sourcelist "/etc/apt/sources.list.d/phase1.list";\nDir::Etc::sourceparts "-";\n')
    run("apt-get","update")
    cmd = ["sudo","apt","install","wsprrypi"] if case.startswith("first") else ["sudo","apt","upgrade"]
    # No prompts; the operator command stays literal.
    Path("/etc/apt/apt.conf.d/97-phase1-yes").write_text('APT::Get::Assume-Yes "true";\n')
    # While the fixture grant is absent, an unrelated local package must pass.
    grant.rename(state/"held")
    run("apt-get","install","-y",str(build("phase1-unrelated","1")))
    (state/"held").rename(grant)
    before = snapshot()
    def refuse(label):
        print("ATTEMPT",label,*cmd,flush=True)
        p = subprocess.run(cmd)
        assert p.returncode and snapshot()==before, label
        print("REFUSED preserved",label,p.returncode,flush=True)
    hook.rename(hook.with_suffix(".disabled"))
    refuse("missing helper")
    hook.with_suffix(".disabled").rename(hook)
    for field,value in (("maintenance","busy"),("maintenance","unavailable"),("identity","foreign"),("ownership","ambiguous"),("receipt","changed"),("inhibition","lost")):
        current.write_text(json.dumps(binding | {field:value}))
        refuse(field+"="+value)
    current.write_text(json.dumps(binding))
    wrong = binding | {"artifacts":{k:"0"*64 for k in binding["artifacts"]}}
    grant.write_text(json.dumps(wrong))
    current.write_text(json.dumps(wrong))
    refuse("selected archive digest")
    grant.write_text(json.dumps(binding))
    current.write_text(json.dumps(binding))
    grant.rename(state/"previous")
    refuse("missing grant")
    (state/"previous").rename(grant)
    # Abort after authorization but before dpkg. Retry with changed input.
    stop = Path("/etc/apt/apt.conf.d/99-phase1-zstop")
    stop.write_text('DPkg::Pre-Install-Pkgs { "/bin/false"; };\n')
    refuse("interrupted after guard")
    stop.unlink()
    current.write_text(json.dumps(binding | {"receipt":"changed-since-authorization"}))
    refuse("stale retry")
    binding["receipt"]="fresh-fixture-authorization"
    current.write_text(json.dumps(binding))
    grant.write_text(json.dumps(binding))
    if case=="race":
        # Simulate an independent station state change after the successful check.
        changed=state/"changed"
        changed.write_text(json.dumps(binding | {"inhibition":"lost"}))
        stop.write_text('DPkg::Pre-Install-Pkgs { "/bin/cp /fixture/station/changed /fixture/station/observed"; };\n')
    run(*cmd)
    if case=="race":
        assert json.loads(current.read_text())["inhibition"]=="lost" and version(app)=="installed 2"
        print("COUNTEREXAMPLE authorized snapshot did not exclude later state change",flush=True)
    assert version(pkg)==("installed 1.1.2-1" if case in ("application","first-keep","race") else "installed 1.1.3-1")
    assert version(app)==("absent" if case=="provider" else "installed 2")
    print("PASS",case,version(app),version(pkg),flush=True)

if __name__=="__main__":
    main(sys.argv[1])
