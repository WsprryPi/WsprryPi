#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Hardware-free build checks. Never consult host units or station settings."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import apt_status

import stage
import provision


class AptStatus(unittest.TestCase):
    def test_subscription(self):
        for name, parts in apt_status.CHANNELS.items():
            source = (f"Types: deb\nURIs: https://apt.wsprrypi.net\nSuites: trixie\n"
                      f"Components: {parts} insights-testing\nArchitectures: armhf\nSigned-By: {apt_status.KEY}\n")
            self.assertEqual(apt_status.subscription(source, "trixie", "armhf"), name)
            for bad in ("", source + "Trusted: yes", source.replace("https:", "http:"),
                        source.replace("node", "other"), source.replace("armhf", "arm64")):
                self.assertIsNone(apt_status.subscription(bad, "trixie", "armhf"))

    def test_release(self):
        with tempfile.TemporaryDirectory() as root, patch.object(apt_status, "LISTS", Path(root)), \
                patch.object(apt_status.subprocess, "run") as verify, \
                patch.object(apt_status.subprocess, "check_output", return_value=b"index") as unpack:
            prefix = apt_status.HOST + "_dists_bookworm_"
            index = Path(root)/(prefix + "node_binary-arm64_Packages.lz4")
            digest = apt_status.hashlib.sha256(b"index").hexdigest()
            (Path(root)/(prefix + "InRelease")).write_text(
                "Date: Thu, 01 Jan 1970 00:01:00 GMT\nValid-Until: Thu, 01 Jan 1970 00:02:00 GMT\n"
                f"SHA256:\n {digest} 5 node/binary-arm64/Packages\n")

            def read(now):
                return apt_status.release("bookworm", "arm64", "stable", now)

            self.assertIsNone(read(90))
            index.touch()
            self.assertEqual(read(60), (60, 120))
            self.assertTrue(verify.call_args.kwargs["check"])
            self.assertIsNone(read(59))
            self.assertIsNone(read(120))
            unpack.return_value = b"other"
            self.assertIsNone(read(90))

    def test_policy(self):
        class Cache(dict):
            broken_count = 0

            def get_changes(self):
                return list(self.values())

        cache = Cache()
        policy = Mock(CURSTATE_INSTALLED=6, SELSTATE_INSTALL=1, SELSTATE_HOLD=2)
        policy.version_compare.return_value = 1
        for name in apt_status.PACKAGES:
            pkg = cache[name] = Mock(is_installed=True, marked_upgrade=True,
                                     marked_delete=False, marked_downgrade=False)
            pkg._pkg.current_state = 6
            pkg._pkg.selected_state = 1
            pkg.installed.version = "1.0-1"
            pkg.candidate.version = "1.0-2"
            pkg.candidate.uris = ["https://apt.wsprrypi.net/pool/test.deb"]
            pkg.candidate.origins = [Mock(archive="trixie", origin="WsprryPi",
                                          component="node-testing", trusted=True, site=apt_status.HOST)]

        def check(expected):
            self.assertEqual(apt_status.assess(cache, policy, "trixie", "testing")["status"], expected)

        check("available")
        core = cache["wsprrypi-core"]
        for obj, attr, value, expected in [
                (core, "is_installed", False, "configuration"),
                (core._pkg, "selected_state", 2, "held"),
                (core.candidate, "version", "1.0-1", "blocked"),
                (core.candidate.origins[0], "trusted", False, "blocked"),
                (core.candidate.origins[0], "component", "node-development", "blocked"),
                (core, "marked_delete", True, "blocked"),
                (core, "marked_upgrade", False, "blocked"),
                (cache, "broken_count", 1, "blocked")]:
            with patch.object(obj, attr, value):
                check(expected)
        sync = Mock(is_installed=True, marked_delete=True)
        sync._pkg.current_state = 6
        sync._pkg.selected_state = 1
        chrony = Mock(is_installed=False, marked_install=True, marked_delete=False, marked_downgrade=False)
        chrony.candidate.origins = [Mock(trusted=True)]
        with patch.dict(cache, {"systemd-timesyncd": sync}):
            check("blocked")
            cache["chrony"] = chrony
            check("available")
            with patch.object(sync._pkg, "selected_state", 2):
                check("blocked")
            with patch.object(chrony, "marked_install", False):
                check("blocked")
            with patch.object(chrony.candidate.origins[0], "trusted", False):
                check("blocked")
            cache["ntpsec"] = Mock(marked_delete=True)
            check("blocked")
            del cache["systemd-timesyncd"]
            check("blocked")
        del cache["wsprrypi"]
        check("available")
        policy.version_compare.return_value = -1
        check("ahead")
        for pkg in cache.values():
            pkg.candidate.version = pkg.installed.version
        policy.version_compare.return_value = 0
        check("current")

    def test_cache(self):
        with tempfile.TemporaryDirectory() as root, patch.object(apt_status, "CACHE_ROOT", Path(root)), \
                patch.object(apt_status, "fingerprint", return_value=[]), \
                patch.object(apt_status, "inspect", return_value={"status": "current"}) as inspect:
            apt_status.query(False)
            apt_status.query(False)
            self.assertEqual(inspect.call_count, 1)
            apt_status.query(True)
            self.assertEqual(inspect.call_count, 2)


class Contract(unittest.TestCase):
    def test_i2c_live_and_offline(self):
        with patch.dict(provision.os.environ, SYSTEMD_OFFLINE='0'), \
                patch.object(Path, 'is_dir', return_value=True) as directory, \
                patch.object(provision.subprocess, 'run') as detect, \
                patch.object(provision, 'run') as load, patch.object(provision.sys, 'stderr') as errors:
            detect.return_value.returncode = 1
            provision.load_i2c_dev()
            self.assertEqual([c.args[0] for c in detect.call_args_list], [
                ['/usr/bin/systemd-detect-virt', '--quiet', '--chroot'],
                ['/usr/bin/systemd-detect-virt', '--quiet', '--container']])
            load.assert_called_once_with('/lib/systemd/systemd-modules-load', 'wsprrypi-core.conf')
            errors.write.assert_not_called()
            load.reset_mock()
            directory.return_value = False
            provision.load_i2c_dev()
            directory.return_value = True
            with patch.dict(provision.os.environ, SYSTEMD_OFFLINE='1'):
                provision.load_i2c_dev()
            detect.side_effect = [Mock(returncode=0), Mock(returncode=1), Mock(returncode=0)]
            provision.load_i2c_dev()
            provision.load_i2c_dev()
            load.assert_not_called()
            detect.side_effect = None
            for failure in (None, FileNotFoundError(), provision.subprocess.TimeoutExpired('loader', 90)):
                directory.side_effect = [True, False]
                load.side_effect = failure
                errors.reset_mock()
                provision.load_i2c_dev()
                self.assertIn('i2c-dev unavailable', str(errors.write.call_args_list))

    def test_i2c_configure_install_upgrade_and_reinstall(self):
        user = Mock(pw_uid=100, pw_shell='/usr/sbin/nologin', pw_dir='/nonexistent')
        with tempfile.TemporaryDirectory() as work, \
                patch.multiple(provision, ROOT=Path(work), LISTENERS=Path(work)/'listeners.json'), \
                patch.object(provision, 'directory'), patch.object(provision, 'check_picotool'), \
                patch.object(provision.pwd, 'getpwnam', return_value=user), \
                patch.object(provision, 'install_state'), patch.object(provision, 'check'), \
                patch.object(provision.history, 'safe'), patch.object(provision, 'store') as store, \
                patch.object(provision.state, 'admit'), patch.object(provision, 'check_live_listeners'), \
                patch.object(provision.subprocess, 'run'), patch.object(provision, 'load_i2c_dev') as load, \
                patch.object(provision.state, 'read_listeners', return_value={'role':'pi'}) as listeners:
            provision.configure(first=True)
            store.assert_called_once_with(Path(work)/'hardware-setup.json', b'{"phase":"pending"}\n', 0o600)
            (Path(work)/'application-state').mkdir()
            store.reset_mock()
            provision.configure()
            (Path(work)/'hardware-setup.json').write_text('{"phase":"complete"}')
            provision.configure()
            provision.configure()
            listeners.return_value = {'role':'controller'}
            with self.assertRaisesRegex(ValueError, 'controller state'):
                provision.configure()
            self.assertEqual(load.call_count, 4)
            store.assert_not_called()

    def test_optional_rp1_boot_order(self):
        # Both station profiles use the core unit. Web changes only ExecStart.
        with tempfile.TemporaryDirectory() as work:
            stage.unit(Path(work), "generic", "wsprrypi", "-J --no-web", "test")
            unit = Path(work)/stage.UNITS/"wsprrypi.service"
            for path in (Path("systemd/generic.service"), unit):
                with self.subTest(path=path):
                    section = path.read_text().split("[Unit]")[1].split("[Service]")[0]
                    relations = [line.partition("=")[0] for line in section.splitlines()
                                 if "rp1-gpclk-boot.service" in line.partition("=")[2].split()]
                    self.assertEqual(relations, ["After"])

    def test_legacy_ini(self):
        data = provision.legacy_ini("""[Control]
Transmit=True
[Common]
Call Sign=AA0NT;old
Frequency=40m
TX Power=23
Grid Square=EM18
Transmit Pin=20
[Extended]
PPM=-1.25
Self Cal=False
Offset=True
Power Level=5
Use LED=True
LED Pin=17
[Server]
Socket Port=33123
Web Port=33124
Shutdown Button=19
Use Shutdown=True
""", public=True)
        self.assertEqual(provision.legacy_ini(data.decode()), data)
        for field in ('Mode = WSPR','Transmit = False','Enable on Boot = Never','Call Sign = AA0NT',
                      'Frequency = 40m','TX Power = 23','Grid Square = EM18','Transmit Pin = 20',
                      'PPM = -1.25','Use NTP = False','Use Random Offset = True','Power Level = 5',
                      'Use LED = True','LED Pin = 17','Socket Port = 33123','Web Port = 33124',
                      'Shutdown Button = 19','Use Shutdown = True'):
            self.assertIn(field, data.decode().splitlines())
        current = '[Operation]\nMode=QRSS\nTransmit=True\nEnable on Boot=Always\n[CW]\nFade In Ms=11'
        self.assertIn(b'Mode = QRSS', provision.legacy_ini(current))
        self.assertNotIn(b'Always', provision.legacy_ini(current))
        with self.assertRaises(ValueError):
            provision.legacy_ini(current, public=True)

        for text in ('[operation]\nMode=QRSS', '[Operation]\nmode=QRSS'):
            with self.assertRaisesRegex(ValueError, 'Noncanonical'):
                provision.legacy_ini(text)

    def test_private_support_storage_install_and_upgrade(self):
        with tempfile.TemporaryDirectory() as work:
            root = Path(work) / 'station'
            bundles = root / 'support-bundles'
            original = Path.lstat
            uid = gid = 0

            def metadata(path):
                return Mock(st_mode=original(path).st_mode, st_uid=uid if path == bundles else 0,
                            st_gid=gid if path == bundles else 0)

            # Stop before account or service operations. Use real files and simulated ownership.
            with patch.multiple(provision, ROOT=root, CONFIG=Path(work)/'etc', LISTENERS=root/'listeners.json'), \
                    patch.object(provision, 'check_picotool'), patch.object(Path, 'lstat', metadata), \
                    patch.object(provision.pwd, 'getpwnam', side_effect=StopIteration):
                with self.assertRaises(StopIteration):
                    provision.configure(True)
                self.assertEqual(bundles.stat().st_mode & 0o7777, 0o700)
                (root / 'application-state').mkdir()
                bundles.rmdir()
                with self.assertRaises(StopIteration):
                    provision.configure()
                (bundles / 'keep').touch()
                with self.assertRaises(StopIteration):
                    provision.configure()
                self.assertTrue((bundles / 'keep').exists())
                for uid, gid, mode in [(1, 0, 0o700), (0, 1, 0o700), (0, 0, 0o755), (0, 0, 0o770)]:
                    bundles.chmod(mode)
                    with self.assertRaises(ValueError):
                        provision.configure()
                bundles.rename(root / 'real')
                bundles.symlink_to(root / 'real')
                with self.assertRaises(ValueError):
                    provision.configure()

    def test_missing_established_database_never_imports_or_seeds(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.multiple(provision, ROOT=root, LISTENERS=root/'listeners.json'), \
                    patch.object(provision, 'check_picotool') as check, patch.object(provision.state, 'admit') as admit:
                for first in (False, True):
                    if first:
                        provision.LISTENERS.touch()
                    with self.assertRaisesRegex(ValueError, 'Missing established SQLite'):
                        provision.configure(first)
                check.assert_not_called()
                admit.assert_not_called()

    def test_legacy_cleanup_boundaries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            info = root/'var/lib/dpkg/info'
            info.mkdir(parents=True)
            (info/'wsprrypi-core.list').touch()
            source = root/'usr/local/etc/wspr.ini'
            source.parent.mkdir(parents=True)
            source.write_text('[Control]\nTransmit=True')
            source.chmod(0o666)
            nested = root/'var/www/html/wspr/shared'
            nested.mkdir(parents=True)
            mounts = root/'mountinfo'
            with patch.object(provision.history, 'safe'), patch.object(provision.state, 'admit') as admit, \
                    patch.object(provision, 'MOUNTS', mounts):
                with patch.object(provision, 'store', side_effect=OSError('disk full')):
                    mounts.write_text('')
                    with self.assertRaisesRegex(OSError, 'disk full'):
                        provision.install_state(root, root/'database')
                self.assertEqual(source.stat().st_mode & 0o777, 0o666)
                mounts.write_text(f'1 0 8:1 / {nested} rw - ext4 /dev/root rw\n')
                with self.assertRaisesRegex(ValueError, 'Mounted'):
                    provision.install_state(root, root/'database')
                self.assertTrue(nested.is_dir())
                admit.assert_not_called()
                mounts.write_text(f'1 0 8:1 / {nested.parent}-other rw - ext4 /dev/root rw\n')
                with patch.object(provision, 'store') as store:
                    provision.install_state(root, root/'database')
                self.assertTrue(store.call_args.kwargs['public'])
                self.assertFalse(nested.exists())
                admit.assert_called_once()

    def test_direct_conversion(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            def put(path, data=''):
                path = root/path
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(data)
                return path
            db = root/'database'
            ownership = put('var/lib/dpkg/info/wsprrypi-core.list','/usr/bin/wsprrypi\n')
            old = put('usr/local/etc/wspr.ini', '[Control]\nTransmit=True')
            new = put('usr/local/etc/wsprrypi.ini','[Operation]\nTransmit=True')
            unit = put('etc/systemd/system/shutdown_watch.service','ExecStart=/usr/bin/python3 /usr/local/bin/shutdown_watch.py')
            web = put('var/www/html/wspr/site')
            shared = put('var/www/html/index.html','other site')
            with patch.object(provision, 'run') as run, patch.object(provision.state, 'admit') as admit, \
                    patch.object(provision.history, 'safe'), patch.object(provision, 'store') as store:
                ownership.write_text('/var/www/html/wspr/site\n')
                with self.assertRaisesRegex(ValueError,'Package-owned'):
                    provision.install_state(root,db)
                run.assert_not_called()
                ownership.write_text('/usr/bin/wsprrypi\n')
                db.mkdir()
                admit.side_effect = ValueError('damaged state')
                with self.assertRaisesRegex(ValueError,'damaged state'):
                    provision.install_state(root,db)
                run.assert_called_once_with('systemctl','disable','--now',unit.name)
                store.assert_not_called()
                self.assertTrue(unit.exists() and web.exists() and new.exists())
                db.rmdir()
                new.unlink()
                new.symlink_to(shared)
                with self.assertRaisesRegex(ValueError,'Unsafe legacy INI'):
                    provision.install_state(root,db)
                new.unlink()
                new.write_text('[Operation]\nTransmit=True')
                admit.side_effect = None
                provision.install_state(root,db)
                self.assertEqual(admit.call_args.args[2],new)
                self.assertTrue(admit.call_args.kwargs['convert'])
                self.assertFalse(unit.exists() or web.exists())
                self.assertEqual(shared.read_text(),'other site')
                self.assertTrue(old.exists())

    def test_browser_origin_is_preserved_only_for_station_endpoints(self):
        import re
        block, include = stage.APACHE_CONFIG.strip().split('</LocationMatch>\n')
        self.assertEqual(include, 'Include /etc/wsprrypi/apache-proxy.conf')
        first, *directives = block.strip().splitlines()
        pattern = re.fullmatch(r'<LocationMatch "([^"]+)">', first).group(1)
        self.assertEqual([line.strip() for line in directives],
                         ['ProxyPreserveHost On', 'ProxyAddHeaders Off', 'SetEnv no-gzip 1'])
        for path in ('socket', 'config', 'version', 'api/control/v1/host/config', 'api/recovery'):
            self.assertRegex('/wsprrypi/'+path, pattern)
        for path in ('/socket', '/other/wsprrypi/api', '/wsprrypi/socket-other', '/wsprrypi/api2'):
            self.assertNotRegex(path, pattern)

    def test_stock_home_requires_default_site_and_unmodified_index(self):
        import hashlib
        with tempfile.TemporaryDirectory() as directory, patch.object(provision.subprocess, 'check_output') as dump:
            root = Path(directory).resolve()
            def put(name, data):
                path = root/name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                return path
            site = put('etc/apache2/sites-available/000-default.conf', b'stock')
            enabled = root/'etc/apache2/sites-enabled'
            enabled.mkdir()
            link = enabled/site.name
            link.symlink_to(site)
            index = put('var/www/html/index.html', b'It works!')
            reference = put('usr/share/apache2/default-site/index.html', index.read_bytes())
            hosts = b'VirtualHost configuration:\n*:80   pi.local (/etc/apache2/sites-enabled/000-default.conf:1)\n'
            with patch.object(provision, 'DEFAULT_SITE_SHA256', hashlib.sha256(site.read_bytes()).hexdigest()):
                dump.return_value = hosts
                self.assertTrue(provision.stock_home(root))
                for file in (index, site):
                    original = file.read_bytes()
                    file.write_bytes(original + b' custom')
                    self.assertFalse(provision.stock_home(root))
                    file.write_bytes(original)
                for extra in (enabled/'custom.conf', index.parent/'index.php', index.parent/'.htaccess'):
                    extra.touch()
                    self.assertFalse(provision.stock_home(root))
                    extra.unlink()
                dump.return_value = hosts + b'*:443   other (/etc/apache2/conf-enabled/other.conf:1)\n'
                self.assertFalse(provision.stock_home(root))
                dump.return_value = hosts
                index.unlink()
                self.assertFalse(provision.stock_home(root))
                index.symlink_to(reference)
                self.assertFalse(provision.stock_home(root))
                index.unlink()
                index.write_bytes(reference.read_bytes())
                link.unlink()
                self.assertFalse(provision.stock_home(root))
                link.symlink_to(link.name)
                self.assertFalse(provision.stock_home(root))

    def test_redirect_is_scoped_to_the_stock_directory_and_exact_root(self):
        self.assertNotIn('Redirect', stage.APACHE_CONFIG)
        self.assertEqual(stage.ROOT_REDIRECT.splitlines(), [
            '<Directory /var/www/html>',
            '    RedirectMatch 301 ^/$ /wsprrypi/',
            '</Directory>',
        ])

    def test_home_redirect_lifecycle(self):
        settings = dict(web_port=31415, socket_port=31416)
        with tempfile.TemporaryDirectory() as directory, patch.object(provision, 'check'), \
                patch.object(provision, 'run') as run, patch.object(provision, 'CONFIG', Path(directory)), \
                patch.object(provision.history, 'safe'), patch.object(provision, 'LISTENERS', Path(directory)), \
                patch.object(provision, 'stock_home', return_value=True) as stock, \
                patch.object(provision.state, 'read_listeners', return_value=settings):
            path = Path(directory)/'apache-proxy.conf'
            base = provision.proxy(settings).encode()
            managed = base + provision.ROOT_INCLUDE
            def fail(*args):
                if args[-1] == 'configtest':
                    self.assertEqual(path.read_bytes(), managed)
                    raise RuntimeError('bad config')
            run.side_effect = fail
            with self.assertRaisesRegex(RuntimeError, 'bad config'):
                provision.web()
            self.assertEqual(path.read_bytes(), base)
            run.side_effect = None
            path.unlink()
            for _ in range(2):
                provision.web()
                self.assertEqual(path.read_bytes(), managed)
            stock.return_value = False
            provision.web()
            self.assertEqual(path.read_bytes(), base)
            stock.return_value = True
            provision.web()
            path.write_bytes(managed + b'# local')
            provision.unweb()
            self.assertEqual(path.read_bytes(), managed + b'# local')
            path.write_bytes(managed)
            provision.unweb()
            self.assertFalse(path.exists())

    @patch.object(provision, 'stock_home', return_value=False)
    def test_proxy_only_replaces_exact_legacy_output(self, _stock):
        settings = dict(web_port=31415, socket_port=31416)
        with tempfile.TemporaryDirectory() as directory, patch.object(provision, 'check'), \
                patch.object(provision, 'run'), patch.object(provision, 'CONFIG', Path(directory)), \
                patch.object(provision.history, 'safe'), \
                patch.object(provision.state, 'read_listeners', return_value=settings):
            target = Path(directory)/'apache-proxy.conf'
            current = provision.proxy(settings)
            anchor = 'ProxyPass /wsprrypi/api/control/v1 '
            legacy = current.replace(anchor,
                'ProxyPass /wsprrypi/api/rp1-gpclk-route http://127.0.0.1:31415/api/rp1-gpclk-route\n'
                'ProxyPassReverse /wsprrypi/api/rp1-gpclk-route http://127.0.0.1:31415/api/rp1-gpclk-route\n'+anchor)
            for modified in (legacy+'# local\n', current+'# local\n', legacy.replace('31415','31417')):
                target.write_text(modified)
                with self.assertRaisesRegex(ValueError, 'review existing'):
                    provision.web()
                self.assertEqual(target.read_text(), modified)
            target.write_text(legacy)
            provision.web()
            self.assertEqual(target.read_text(), current)

    def test_retained_daemon_checks_live_listener_settings(self):
        live = {'schema':'advanced-settings/1', 'role':'pi', 'settings':{
            'Operation.Web Port':{'saved':31415}, 'Operation.Socket Port':{'saved':31416}}}
        with (patch.object(provision.state, 'read_listeners', return_value=dict(web_port=31415, socket_port=31416)),
              patch.object(provision.subprocess, 'check_output', side_effect=lambda *a, **k:json.dumps(live))):
            provision.check_live_listeners()
            live['settings']['Operation.Web Port']['saved'] = 31417
            with self.assertRaises(ValueError):
                provision.check_live_listeners()

    def test_hardware_completion_only_runs_for_pending_request(self):
        for phase in (None, 'complete'):
            with patch.object(provision, 'hardware_record', return_value=phase), \
                    patch.object(provision, 'store') as write, \
                    patch.object(provision.subprocess, 'check_output') as probe:
                provision.hardware()
                write.assert_not_called()
                probe.assert_not_called()

    def test_hardware_interruption_and_retry(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            boot = root/'boot/firmware/config.txt'
            audio = root/'etc/modprobe.d/alsa-blacklist.conf'
            record = root/'hardware-setup.json'
            notice = root/'run/reboot-required.pkgs'
            model = root/'proc/device-tree/model'
            for path in (boot, audio, notice, model):
                path.parent.mkdir(parents=True)
            boot.write_bytes(b'# administrator settings\n')
            notice.write_bytes(b'prior')
            model.write_bytes(b'Raspberry Pi 4 Model B Rev 1.1\0')
            record.write_bytes(b'{"phase":"pending"}')
            record.chmod(0o600)
            audio.symlink_to(boot)
            def save(path, data, mode):
                self.assertIn(root, path.parents)
                path.write_bytes(data)
                path.chmod(mode)
            def safe(path, directory=False):
                if path.is_symlink():
                    raise ValueError('foreign link')
            with patch.object(provision, 'ROOT', root), \
                    patch.object(provision, 'Path', side_effect=lambda name: root/name.lstrip('/')), \
                    patch.object(provision.history, 'safe', side_effect=safe), \
                    patch.object(provision.subprocess, 'check_output', return_value='inactive'), \
                    patch.object(provision, 'store', side_effect=save):
                with self.assertRaisesRegex(ValueError, 'foreign link'):
                    provision.hardware()
                self.assertEqual(provision.hardware_record(), 'pending')
                audio.unlink()
                provision.hardware()
                self.assertEqual(provision.hardware_record(), 'complete')
                self.assertEqual(boot.read_text().count('dtparam=i2c_arm=on'), 1)
                self.assertEqual(notice.read_text().splitlines(), ['prior','wsprrypi-core'])
                audio.write_text('# local override')
                provision.hardware()
                self.assertEqual(audio.read_text(), '# local override')

    def test_shared_diagnostic_uploader_in_core(self):
        with tempfile.TemporaryDirectory() as work:
            core = Path(work)
            library = core / stage.LIB.relative_to(stage.CORE)
            with patch.multiple(stage, CORE=core, LIB=library):
                stage.stage_helpers()
            collector = library / 'collect-support-bundle.sh'
            self.assertEqual(collector.stat().st_mode & 0o7777, 0o755)
            self.assertIn('/usr/bin/wsprrypi', collector.read_text())
            self.assertNotIn('/usr/local/bin/wsprrypi', collector.read_text())
            uploader = core / 'usr/lib/wsprrypi/support_upload.py'
            self.assertFalse(uploader.is_symlink())
            self.assertEqual(uploader.stat().st_mode & 0o7777, 0o644)
            self.assertEqual(uploader.read_bytes(), Path('scripts/support_upload.py').read_bytes())
            self.assertEqual(list(core.rglob('support_upload.py')), [uploader])

    def test_packaged_picotool(self):
        with tempfile.TemporaryDirectory() as work, patch.object(stage, 'CORE', Path(work)), \
                patch.object(stage, 'LIB', Path(work)/'usr/lib/wsprrypi'):
            stage.stage_helpers()
            path = stage.LIB/'pico-usb/entry.py'
            policy = path.with_name('policy.json')
            policy.write_text('{"development_manifest":"retired"}')
            stage.stage_helpers()
            self.assertEqual(set(json.loads(policy.read_bytes())), {'schema', 'channel', 'contract'})
            spec = importlib.util.spec_from_file_location('usb_entry', path)
            entry = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(entry)
            manifest = dict(installer_version='test', firmware_manifest_schema='1', source='fixture')
            payload = {'release-manifest-1.schema.json': b'{}', 'usb_installer.py': b"""
import json
INSTALLER_VERSION = 'test'
def main(args, schema_bytes):
    print(json.dumps(dict(schema='wsprrypico-usb-result/1', installer_version='test', args=args)))
    return 0
"""}
            for op in ('discover', 'upgrade', 'recover'):
                code, result = entry.invoke(manifest, payload, [op])
                self.assertEqual(code, 0)
                self.assertEqual(result['args'], [op, '--picotool=/usr/bin/picotool'])
            for option in ('--picotool=/tmp/other', '--picotool', '--download-picotool'):
                with self.assertRaisesRegex(ValueError, 'system picotool'):
                    entry.invoke(manifest, payload, ['discover', option])

    def test_station(self):
        with tempfile.TemporaryDirectory() as work, patch.object(stage, 'CORE', Path(work).resolve()), patch.object(stage, 'LIB', Path(work).resolve()/'usr/lib/wsprrypi'):
            stage.stage_helpers()
            for file in stage.LIB.rglob('*.py'):
                compile(file.read_bytes(), str(file), 'exec')
            path = stage.LIB/'history_install.py'
            spec = importlib.util.spec_from_file_location('adapter', path)
            adapter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(adapter)
            self.assertEqual(adapter.FRAGMENT, Path('/usr/lib/systemd/system/wsprrypi.service'))
            self.assertFalse((stage.LIB/'history-station.json').exists())
            self.assertEqual(path.read_bytes(), Path('scripts/history_install.py').read_bytes())
            self.assertEqual(adapter.STATION_PYTHON, Path('/opt/wsprry-history/bin/python'))
            command = '/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state'
            with self.assertRaises(ValueError):
                adapter.arguments(command.replace('/usr/', '/usr/local/'))
            for program, expected in (('/usr/bin/wsprrypi', True), ('/usr/local/bin/wsprrypi', None)):
                argv = [program, '-J', adapter.FLAG]
                with patch.object(adapter, 'loaded_arguments', return_value=argv), patch.object(adapter, 'output', return_value='555'), \
                        patch.object(Path, 'read_bytes', return_value=('\0'.join(argv)+'\0').encode()):
                    self.assertEqual(adapter.producer_state(), (expected, expected))
            web = Path(work).resolve()/'50-web.conf'
            web.write_text('[Service]\nExecStart=\nExecStart='+command+'\n')
            with patch.object(adapter, 'safe'):
                self.assertEqual(adapter.select_command(command+' --no-web', [web], None)[0], command)
                foreign = Path(work).resolve()/'90-foreign.conf'
                foreign.write_bytes(web.read_bytes())
                with self.assertRaises(ValueError):
                    adapter.select_command(command, [foreign], None)
            with patch.object(adapter, 'safe'), patch.object(adapter, 'package_presence', return_value='installed'), \
                    patch.object(adapter, 'DROP', Path(work).resolve()/'60-history-observation.conf'), \
                    patch.object(adapter, 'RECORD', Path(work).resolve()/'receipt'):
                adapter.DROP.write_text('[Service]\nExecStart=\nExecStart='+command+' '+adapter.FLAG+'\n')
                adapter.RECORD.write_text(json.dumps({'drop': adapter.DROP.read_text()}))
                adapter.check_packaged_observation()
                for changed in ('foreign', command.replace('/usr/', '/usr/local/')):
                    adapter.DROP.write_text(changed)
                    with self.assertRaises(ValueError):
                        adapter.check_packaged_observation()
                    self.assertEqual(adapter.DROP.read_text(), changed)
                with patch.object(adapter, 'STATE', Path(work)), patch.object(adapter, 'SETUP_LOCK', Path(work)/'lock'), patch.object(adapter, 'station_command') as control:
                    (adapter.STATE/'station-install.json').touch()
                    with self.assertRaisesRegex(ValueError, 'unrecognized observation override'):
                        adapter.setup('disable', 'a'*32)
                    control.assert_called_once_with('disable')
                    self.assertEqual(adapter.DROP.read_text(), changed)
                    with patch.object(adapter, 'package_presence', return_value='unknown'), self.assertRaisesRegex(ValueError, 'verify Insights'):
                        adapter.setup('disable', 'a'*32)
                    control.assert_called_once_with('disable')
                old = '[Service]\nExecStart=\nExecStart='+command.replace('/usr/bin/', '/usr/local/bin/')+' '+adapter.FLAG+'\n'
                adapter.DROP.write_text(old)
                adapter.RECORD.write_text(json.dumps({'drop': old}))
                with patch.multiple(adapter, FRAGMENT=web, STATE=Path(work)), patch.object(adapter, 'output', return_value=''), \
                        patch.object(adapter, 'check_producer_support'), patch.object(adapter, 'check_station_contract'):
                    (adapter.STATE/'forwarding.enabled').touch()
                    adapter.check_packaged_observation(convert=True)
                    self.assertIn('ExecStart='+command+' '+adapter.FLAG, adapter.DROP.read_text())
                    adapter.check_packaged_observation()
            self.assertFalse(any((Path(work).resolve()/'usr/local').glob('**/*')))

    def test_web_boundary(self):
        core, web, meta = Path('debian/control').read_text().split('\n\n')[1:]
        self.assertIn('chrony', [d.strip() for d in core.split('Depends:')[1].split('Suggests:')[0].split(',')])
        self.assertNotIn('time-daemon', core)
        self.assertIn('Suggests: rp1-gpclk-dkms', core)
        self.assertNotIn('rp1-gpclk-dkms (', core)
        for text in ('php', 'apache2', 'wsprrypi-web', 'grafana', 'postgresql'):
            self.assertNotIn(text, core)
        for pkg in (web, meta):
            self.assertIn('wsprrypi-core (= ${binary:Version})', pkg)
        self.assertIn('wsprrypi-web (= ${binary:Version})', meta)


if __name__ == '__main__':
    unittest.main()
