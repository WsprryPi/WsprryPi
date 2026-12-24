#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""Hardware-free build checks. Never consult host units or station settings."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import stage
import provision


class Contract(unittest.TestCase):
    def test_browser_origin_is_preserved_only_for_station_endpoints(self):
        import re
        block, include = stage.APACHE_CONFIG.strip().split('</LocationMatch>\n')
        self.assertEqual(include, 'Include /etc/wsprrypi/apache-proxy.conf')
        first, *directives = block.strip().splitlines()
        pattern = re.fullmatch(r'<LocationMatch "([^"]+)">', first).group(1)
        self.assertEqual([line.strip() for line in directives],
                         ['ProxyPreserveHost On', 'ProxyAddHeaders Off'])
        for path in ('socket', 'config', 'version', 'api/control/v1/host/config', 'api/recovery'):
            self.assertRegex('/wsprrypi/'+path, pattern)
        for path in ('/socket', '/other/wsprrypi/api', '/wsprrypi/socket-other', '/wsprrypi/api2'):
            self.assertNotRegex(path, pattern)

    def test_retained_daemon_checks_live_listener_settings(self):
        live = {'schema':'advanced-settings/1', 'role':'pi', 'settings':{
            'Operation.Web Port':{'saved':31415}, 'Operation.Socket Port':{'saved':31416}}}
        with (patch.object(provision.state, 'read_listeners', return_value=dict(web_port=31415, socket_port=31416)),
              patch.object(provision.subprocess, 'check_output', side_effect=lambda *a, **k:json.dumps(live))):
            provision.check_live_listeners()
            live['settings']['Operation.Web Port']['saved'] = 31417
            with self.assertRaises(ValueError):
                provision.check_live_listeners()

    def test_armhf_daemon_start_budget(self):
        for arch, bits, budget in (('armhf', 32, 330), ('arm64', 64, 90)):
            with self.subTest(arch=arch), patch.object(provision.sys, 'maxsize', 2**(bits-1)-1), \
                    patch.object(provision, 'check'), patch.object(provision, 'hardware'), \
                    patch.object(provision, 'permitted', return_value=True), \
                    patch.object(provision, 'active', return_value=True), \
                    patch.object(provision.subprocess, 'check_output', return_value='loaded'), \
                    patch.object(provision.subprocess, 'run') as run, \
                    tempfile.TemporaryDirectory() as temp, patch.object(provision, 'UNITS', Path(temp)):
                dropin = stage.hardware_unit(arch)
                self.assertIn('provision.py boot', dropin)
                if arch == 'armhf':
                    self.assertIn('TimeoutStartSec=300', dropin.splitlines())
                    self.assertGreater(budget, 300)
                else:
                    self.assertNotIn('TimeoutStartSec', dropin)
                provision.start()
                self.assertEqual([c.kwargs['timeout'] for c in run.call_args_list],
                                 [90, 90, 90, 90, budget])

    def test_fresh_handback_after_dpkg(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(provision, 'UNITS', Path(temp)), \
                patch.object(provision, 'hardware'), patch.object(provision, 'ready'), \
                patch.object(provision, 'permitted', return_value=True), patch.object(provision, 'active', return_value=True), \
                patch.object(provision, 'check'), patch.object(provision, 'run') as run, \
                patch.object(provision.subprocess, 'check_output', return_value='loaded'):
            for web in (False, True):
                units = ['wsprrypi-maintenance.service', 'wsprrypi.service']
                if web:
                    (Path(temp)/provision.WEB).touch()
                    units.append(provision.WEB)
                run.reset_mock()
                provision.start()
                expected = [('/usr/bin/systemctl', 'daemon-reload')]
                for unit in units:
                    expected.extend([('/usr/bin/systemctl', 'enable', unit),
                                     ('/usr/bin/deb-systemd-invoke', 'start', unit)])
                if web:
                    expected.append(('/usr/bin/deb-systemd-invoke', 'reload', 'apache2.service'))
                self.assertEqual([c.args for c in run.call_args_list], expected)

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

    def test_service_denial_covers_indirect_start(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(provision, 'UNITS', Path(temp)), \
                patch.object(provision, 'check'), patch.object(provision, 'hardware'), \
                patch.object(provision, 'store') as store, patch.object(provision, 'run') as run, \
                patch.object(provision, 'active', return_value=True), patch.object(provision, 'ready'), \
                patch.object(provision.subprocess, 'check_output', return_value='loaded'), \
                patch.object(provision, 'permitted') as permitted:
            (Path(temp)/provision.WEB).touch()
            permitted.side_effect = lambda unit, *args: unit != 'wsprrypi-maintenance.service'
            provision.start()
            self.assertEqual(store.call_args.args[0].name, 'maintenance-inactive')
            run.reset_mock()
            permitted.side_effect = lambda unit, *args: unit != 'wsprrypi.service'
            provision.start()
            self.assertEqual([call.args[-1] for call in run.call_args_list if 'start' in call.args],
                             ['wsprrypi-maintenance.service'])

    def test_shared_diagnostic_uploader_in_core(self):
        with tempfile.TemporaryDirectory() as work:
            core = Path(work)
            library = core / stage.LIB.relative_to(stage.CORE)
            with patch.multiple(stage, CORE=core, LIB=library):
                stage.stage_helpers()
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
            stage.rp1_qualification.evidence_assets(stage.LIB/'rp1-qualification',
                json.loads((stage.LIB/'rp1-qualification-lock.json').read_bytes()))
            path = stage.LIB/'history_install.py'
            spec = importlib.util.spec_from_file_location('adapter', path)
            adapter = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(adapter)
            self.assertEqual(adapter.FRAGMENT, Path('/usr/lib/systemd/system/wsprrypi.service'))
            self.assertEqual(adapter.POLICY, stage.LIB.resolve()/'history-station.json')
            self.assertTrue(adapter.POLICY.is_file())
            self.assertEqual(adapter.STATION_PYTHON, Path('/opt/wsprry-history/bin/python'))
            command = '/usr/bin/wsprrypi -J --state-directory /var/lib/wsprrypi/application-state'
            with self.assertRaises(ValueError):
                adapter.arguments(command.replace('/usr/', '/usr/local/'))
            for program, expected in (('/usr/bin/wsprrypi', True), ('/usr/local/bin/wsprrypi', None)):
                argv = [program, '-J', adapter.FLAG]
                with patch.object(adapter, 'loaded_arguments', return_value=argv), patch.object(adapter, 'output', return_value='555'), \
                        patch.object(Path, 'read_bytes', return_value=('\0'.join(argv)+'\0').encode()):
                    self.assertEqual(adapter.producer_state(), (expected, expected))
            with self.assertRaises(ValueError):
                adapter.install('on', command)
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
            self.assertFalse(any((Path(work).resolve()/'usr/local').glob('**/*')))

    def test_web_boundary(self):
        core, web, meta = Path('debian/control').read_text().split('\n\n')[1:]
        self.assertIn('rp1-gpclk-dkms (>= 2.0.1-1), rp1-gpclk-dkms (<< 3~)', core)
        for text in ('php', 'apache2', 'wsprrypi-web', 'grafana', 'postgresql'):
            self.assertNotIn(text, core)
        for pkg in (web, meta):
            self.assertIn('wsprrypi-core (= ${binary:Version})', pkg)
        self.assertIn('wsprrypi-web (= ${binary:Version})', meta)


if __name__ == '__main__':
    unittest.main()
