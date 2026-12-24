#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline tests for the application client; provider mechanics live upstream."""
import copy
import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'scripts'))
import rp1_gpclk_dkms_install as client


def identity(version='12.34.56-rc.2+developer'):
    requirements=json.loads((ROOT/'config/rp1-provider-requirements.json').read_text())
    return {'schemaVersion':1,'contract':'rp1-gpclk-provider-identity-v1',
            'repository':client.REPOSITORY,'module':'rp1-gpclk-dkms',
            'productVersion':version,'debianVersion':'12.34.56~rc.2+developer-1',
            'interfaces':requirements['interfaces'],'capabilities':requirements['capabilities'],
            'uapiSha256':requirements['uapiSha256'],
            'compatibilityIdentities':{route:'v'+version+'-rp1-'+route for route in ['gpio4','gpio20']}}


class RetirementTests(unittest.TestCase):
    def setUp(self):
        stack = contextlib.ExitStack()
        self.addCleanup(stack.close)
        root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        for name, value in [('STATION',root), ('APT_ROOT',root), ('PROVIDER_RECORD',root/'owner'),
                            ('RECONCILE_LOCK',root/'lock'), ('ACTIVE_FACADE',root/'facade')]:
            stack.enter_context(patch.object(client, name, value))
        self.root = root
        self.ticket = root/'apt-handoff.json'
        self.journal = root/'rp1-apt-retirement.json'
        self.intent = dict(state='/plan', digest='a'*64)
        self.attempt = dict(digest='a'*64, archiveSha256='b'*64,
                            nonce='63d21ef1-0bcf-4ba2-873d-b2455f39c354')
        self.complete = dict(phase='complete', state='/plan', plan='a'*64,
                             successor=dict(client='WsprryPi/WsprryPi',manifest=dict(package=dict(sha256='b'*64))))
        client.atomic_json(self.ticket, self.complete)
        for key in client.HANDOFF_NAMES:
            value = 'selection' if key == 'handback' else self.intent if key.startswith('package') else self.attempt
            client.atomic_json(root/f'rp1-apt-{key}.json', value)
        self.settings = root/'hardware-setup.json'
        self.settings.write_text('unchanged')

    def test_resume_only_matching_records_after_interruption(self):
        original = client.retirement_snapshot()
        self.ticket.unlink()
        (self.root/'rp1-apt-attempt.json').unlink()
        self.assertEqual(client.retirement_snapshot(), original)
        client.finish_retirement(original)
        self.assertFalse(list(self.root.glob('rp1-apt-*')))
        self.assertEqual(self.settings.read_text(), 'unchanged')
        self.assertIsNone(client.retirement_snapshot())

    def test_incomplete_or_untrusted_records_stop_before_removal(self):
        for name in ['transaction.json','rp1-apt-takeover.json','handback','rp1-apt-unknown.json']:
            path = self.root/name
            path.touch()
            with self.assertRaises(client.ContractError):
                client.retirement_snapshot()
            path.unlink()
        path = self.root/'rp1-apt-seen.json'
        path.unlink()
        with self.assertRaises(client.ContractError):
            client.retirement_snapshot()
        path.symlink_to(self.settings)
        with self.assertRaises(client.ContractError):
            client.retirement_snapshot()
        path.unlink()
        client.atomic_json(path, dict(self.attempt, digest='c'*64))
        with self.assertRaises(client.ContractError):
            client.retirement_snapshot()
        self.assertFalse(self.journal.exists())

    def test_prior_client_orphan_requires_absent_owner(self):
        self.ticket.unlink()
        client.PROVIDER_RECORD.touch()
        with self.assertRaises(client.ContractError):
            client.retirement_snapshot()
        client.PROVIDER_RECORD.unlink()
        self.assertIsNotNone(client.retirement_snapshot(persist=False))
        self.assertFalse(self.journal.exists())

    def test_old_orphan_cleanup_still_requires_verified_absence(self):
        self.ticket.unlink()
        args = client.parser().parse_args(['remove','--remove','true'])
        with patch.object(client,'bootstrap',return_value=(Path('/verified/provider.py'),'devel')), \
             patch.object(client,'retirement_guard',contextlib.nullcontext), \
             patch.object(client,'invoke') as invoke:
            status = {'retirementPending':False}
            plan = {'planSha256':'a'*64}
            invoke.side_effect = [status, plan, {'postconditions':dict(providerAbsent=1,transmissionAuthorized=0)}]
            with self.assertRaisesRegex(client.ContractError,'prove absence'):
                client.execute_client(args)
            self.assertTrue((self.root/'rp1-apt-handback.json').exists())
            invoke.side_effect = [status, plan, {'postconditions':dict(providerAbsent=True,transmissionAuthorized=False)}]
            client.execute_client(args)
        self.assertFalse(list(self.root.glob('rp1-apt-*')))

    def test_ticket_binding_and_changed_evidence(self):
        client.atomic_json(self.ticket, dict(phase='complete', state='/other', plan='a'*64))
        with self.assertRaises(client.ContractError):
            client.retirement_snapshot()
        client.atomic_json(self.ticket, self.complete)
        snapshot = client.retirement_snapshot()
        with self.assertRaises(client.ContractError):
            client.finish_retirement(snapshot)
        self.ticket.unlink()
        client.atomic_json(self.root/'rp1-apt-applied.json', dict(self.attempt, archiveSha256='d'*64))
        with self.assertRaises(client.ContractError):
            client.finish_retirement(snapshot)
        self.assertTrue(self.journal.exists())
        self.assertTrue((self.root/'rp1-apt-attempt.json').exists())

    def test_opt_out_and_invalid_ticket_preserve_records(self):
        args = client.parser().parse_args(['remove','--remove','false'])
        with patch.object(client,'invoke') as invoke:
            client.execute_client(args)
            invoke.assert_not_called()
        for invalid in [dict(self.complete,phase='releasing'),dict(self.complete,plan='e'*64)]:
            client.atomic_json(self.ticket, invalid)
            with self.assertRaises(client.ContractError):
                client.retirement_snapshot()
        self.assertFalse(self.journal.exists())
        self.assertTrue((self.root/'rp1-apt-handback.json').exists())

    def test_failed_removal_and_retry_through_public_client(self):
        args = client.parser().parse_args(['remove','--remove','true'])
        client.ACTIVE_FACADE.touch()
        with patch.object(client,'retained_facade',return_value=Path('/verified/provider.py')), \
             patch.object(client,'bootstrap',return_value=(Path('/verified/provider.py'),'devel')), \
             patch.object(client,'retirement_guard',contextlib.nullcontext), \
             patch.object(client,'invoke') as invoke:
            status = {'retirementPending':False}
            plan = {'planSha256':'a'*64}
            invoke.side_effect = [status, plan, {}]
            with self.assertRaisesRegex(client.ContractError,'prove absence'):
                client.execute_client(args)
            self.assertTrue((self.root/'rp1-apt-handback.json').exists())
            self.ticket.unlink()
            client.ACTIVE_FACADE.unlink()
            invoke.side_effect = [status, plan, {'postconditions':dict(providerAbsent=True,transmissionAuthorized=False)}]
            client.execute_client(args)
            self.assertFalse(list(self.root.glob('rp1-apt-*')))


class Tests(unittest.TestCase):
    def test_api_redirect_stops_before_a_second_request(self):
        from email.message import Message
        from urllib.request import BaseHandler, addinfourl

        calls=[]
        class Redirect(BaseHandler):
            handler_order=100

            def https_open(self, request):
                calls.append(request.full_url)
                headers=Message()
                headers['Location']='https://example.invalid/retired'
                response=addinfourl(io.BytesIO(b'{}'),headers,request.full_url,302)
                response.msg='Moved'
                return response

        url='https://api.github.com/repos/'+client.REPOSITORY
        build=client.urllib.request.build_opener
        with patch.object(client.urllib.request,'build_opener',side_effect=lambda *handlers: build(Redirect(),*handlers)), \
             self.assertRaisesRegex(client.ContractError,'redirected'):
            client.fetch_json(url)
        self.assertEqual(calls,[url])

    def test_old_checkout_cannot_be_aliased_to_the_current_provider(self):
        with tempfile.TemporaryDirectory() as raw:
            path=Path(raw)
            subprocess.run(['git','init','-q',raw],check=True)
            old='https://github.com/WsprryPi/RP1-GPIO-CLK-DKMS.git'
            client.run_git(path,'remote','add','origin',old)
            client.run_git(path,'config','url.'+client.REPOSITORY_URL+'.insteadOf',old)
            self.assertEqual(client.run_git(path,'remote','get-url','origin'),client.REPOSITORY_URL)
            with self.assertRaisesRegex(client.ContractError,'authority'):
                client.validate_origin(path)

    def test_git_rewrite_stops_before_clone(self):
        for alternate in ('https://github.com/WsprryPi/RP1-GPIO-CLK-DKMS.git','file:///unused'):
            config={'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'url.'+alternate+'.insteadOf',
                    'GIT_CONFIG_VALUE_0':client.REPOSITORY_URL,'GIT_ALLOW_PROTOCOL':'file'}
            with self.subTest(alternate=alternate), patch.dict(os.environ,config), tempfile.TemporaryDirectory() as raw:
                with self.assertRaisesRegex(client.ContractError,'authority'):
                    client.bootstrap(Path(raw),'devel','development')
                self.assertFalse((Path(raw)/'provider-source').exists())

    def test_enclosing_repository_cannot_hide_transport_rewrite(self):
        url=client.REPOSITORY_URL
        config={'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'url.file:///unused.insteadOf',
                'GIT_CONFIG_VALUE_0':url[:-4],'GIT_ALLOW_PROTOCOL':'file'}
        with patch.dict(os.environ,config), tempfile.TemporaryDirectory() as raw:
            path=Path(raw).resolve()
            subprocess.run(['git','init','-q',str(path)],check=True)
            client.run_git(path,'config','url.'+url+'.insteadOf',url)
            before=Path.cwd()
            try:
                os.chdir(path)
                self.assertEqual(client.run_git(path,'ls-remote','--get-url',url),url)
                with self.assertRaisesRegex(client.ContractError,'authority'):
                    client.bootstrap(path,'devel','development')
            finally:
                os.chdir(before)

    def test_published_installer_and_ci_default(self):
        self.assertEqual(client.default_release(), ('v2.0.6', '71ea451fcae9047b3bd14296b907166232f0e37d'))

    def test_auto_rejects_substituted_sources_under_pinned_tag_before_execution(self):
        release = dict(tag_name='v2.0.6', draft=False, prerelease=False, published_at='2026-12-23',
                       assets=[{'name': name} for name in ('SHA256SUMS', 'rp1-gpclk-dkms-installation-manifest-v1.json')])
        authority = dict(id=client.REPOSITORY_ID, full_name=client.REPOSITORY)
        for fixture in ('17012b0f530ae19b316456257f9fa881c066bab5',  # Phase 2A fixture
                        '9a7b24f6ca141ac64235aec26c406480995558d6',
                        '39ee92fa4cbac10c5bfe265e050d597848a1b725'):  # Previous release
            for policy in ('development', 'production'):
                with self.subTest(policy=policy, source=fixture), tempfile.TemporaryDirectory() as tmp, \
                     patch.object(client, 'fetch_json', side_effect=[authority, release]), \
                     patch.object(client.subprocess, 'run'), \
                     patch.object(client, 'run_git', side_effect=[client.REPOSITORY_URL, fixture]), \
                     patch.object(client, 'invoke') as invoke:
                    with self.assertRaisesRegex(client.ContractError, 'provider release commit differs'):
                        client.bootstrap(Path(tmp), 'auto', policy)
                    invoke.assert_not_called()

    @patch.object(client,'DEFAULT_RELEASE_TAG','v2.0.0')
    @patch.object(client,'DEFAULT_RELEASE_COMMIT','a'*40)
    def test_pinned_default_and_explicit_release_selection_for_both_application_channels(self):
        def release(tag, **extra):
            return {'tag_name':tag,'draft':False,'prerelease':'-' in tag,'published_at':'2026-11-06T00:00:00Z',
                    'assets':[{'name':name} for name in ['SHA256SUMS','rp1-gpclk-dkms-installation-manifest-v1.json']],**extra}
        releases=[release('v0.9.0'),release('v1.0.0-rc.1'),release('v1.0.0-rc.10'),
                  release('v1.0.0-rc.2'),release('v1.0.0'),release('v1.0.1'),release('v1.1.2'),release('v2.0.0-rc.10'),release('v9.0.0',draft=True),release('ci-devel'),release('v2.0.0-rc.01')]
        for selector,policy in [('auto','development'),('auto','production'),('release','explicit-source'),('release:v2.0.0-rc.1','explicit-source'),('release:2.0.0-rc.1','explicit-source')]:
            expected='v2.0.0-rc.10' if selector=='release' else 'v2.0.0' if selector=='auto' else 'v2.0.0-rc.1'
            response=releases if selector=='release' else release(expected)
            with tempfile.TemporaryDirectory() as raw,patch.object(client,'validate_source',return_value=expected[1:]), \
                 patch.object(client,'fetch_json',side_effect=[{'id':client.REPOSITORY_ID,'full_name':client.REPOSITORY},response]), \
                 patch.object(client.subprocess,'run') as run,patch.object(client,'run_git',side_effect=[client.REPOSITORY_URL,'a'*40]), \
                 patch.object(client,'invoke',return_value={'providerIdentity':identity(expected[1:])}):
                state=Path(raw);source=state/'provider-source';(source/'scripts').mkdir(parents=True)
                (source/'scripts/provider_lifecycle.py').touch()
                _,selected=client.bootstrap(state,selector,policy)
                self.assertEqual(selected,'release:'+expected)
                if selector!='release':
                    self.assertTrue(client.fetch_json.call_args.args[0].endswith('/releases/tags/'+expected))
                self.assertIn('http.followRedirects=false',run.call_args_list[0].args[0])
                self.assertEqual(run.call_args_list[-1].args[0][-1],'refs/tags/'+expected)
        self.assertGreater(client.release_precedence('v1.0.0'),client.release_precedence('v1.0.0-rc.10'))
        self.assertEqual(client.release_precedence('v1.0.0+build'),client.release_precedence('v1.0.0'))

    @patch.object(client,'DEFAULT_RELEASE_TAG',None)
    def test_unpinned_and_historical_sources_stop_before_network(self):
        with patch.object(client,'fetch_json') as fetch, patch.object(client,'invoke') as invoke:
            for selector in ('auto','release:v1.1.2','release:1.0.0','release:v0.9.0'):
                with self.assertRaises(client.ContractError):client.bootstrap(ROOT,selector,'production')
            fetch.assert_not_called()
            invoke.assert_not_called()

    @patch.object(client,'DEFAULT_RELEASE_TAG','v2.0.1')
    @patch.object(client,'DEFAULT_RELEASE_COMMIT','a'*40)
    def test_default_release_failures_do_not_clone_or_fall_back(self):
        good={'tag_name':'v2.0.1','draft':False,'prerelease':False,
              'published_at':'2026-11-25T19:05:40Z',
              'assets':[{'name':name} for name in
                        ['SHA256SUMS','rp1-gpclk-dkms-installation-manifest-v1.json']]}
        cases=[{**good,'draft':True},{**good,'published_at':None},
               {**good,'assets':[]},{**good,'tag_name':'v1.0.0-rc.2'},
               {**good,'tag_name':'v2.0.0'},{}]
        for policy in ['development','production']:
            for response in cases:
                with self.subTest(policy=policy,response=response),tempfile.TemporaryDirectory() as raw, \
                     patch.object(client,'fetch_json',side_effect=[{'id':client.REPOSITORY_ID,'full_name':client.REPOSITORY},response]) as fetch, \
                     patch.object(client.subprocess,'run') as run:
                    with self.assertRaises(client.ContractError):client.bootstrap(Path(raw),'auto',policy)
                    fetch.assert_called_with('https://api.github.com/repos/'+client.REPOSITORY+'/releases/tags/v2.0.1')
                    run.assert_not_called()
            with tempfile.TemporaryDirectory() as raw, \
                 patch.object(client,'fetch_json',side_effect=OSError('release unavailable')) as fetch, \
                 patch.object(client.subprocess,'run') as run:
                with self.assertRaises(OSError):client.bootstrap(Path(raw),'auto',policy)
                self.assertEqual(fetch.call_count,1)
                run.assert_not_called()

    def test_obsolete_authorities_and_application_receipt_cannot_be_adopted(self):
        for repository in ('WsprryPi/RP1-DKMS', 'WsprryPi/RP1-GPIOCLK-DKMS', 'WsprryPi/RP1-GPIO-CLK-DKMS'):
            value = identity(); value['repository'] = repository
            with self.assertRaises(client.ContractError): client.validate_consumer_provider({'identity': value})
            with self.assertRaises(client.ContractError): client.canonical_origin('https://github.com/'+repository+'.git')
        with tempfile.TemporaryDirectory() as raw:
            root = Path(raw); receipt = root/'unrecognized.json'
            receipt.write_bytes(b'foreign receipt')
            args = client.parser().parse_args(['prepare', '--state-dir', str(root), '--install', 'true',
                                              '--source', 'devel', '--wsprry-source', 'devel'])
            with patch.object(client, 'UNRECOGNIZED_RECORD', receipt), patch.object(client, 'bootstrap') as bootstrap:
                with self.assertRaises(client.ContractError): client.prepare_client(args)
                bootstrap.assert_not_called()
            self.assertEqual(receipt.read_bytes(), b'foreign receipt')

    def test_invalid_release_prefix_is_refused_before_fetch(self):
        with tempfile.TemporaryDirectory() as raw,patch.object(client,'fetch_json') as fetch:
            with self.assertRaises(client.ContractError):
                client.bootstrap(Path(raw),'release:vv1.0.0-rc.1','explicit-source')
            fetch.assert_not_called()

    def test_debug_runner_preserves_literal_arguments_and_failure_details(self):
        stdout=io.StringIO();stderr=io.StringIO()
        with contextlib.redirect_stdout(stdout),contextlib.redirect_stderr(stderr):
            runner=client.Runner(True)
            result=runner.run([sys.executable,'-c','import sys; print(sys.argv[1])','literal $(no-command)'])
            self.assertEqual(result.stdout,'literal $(no-command)\n')
            with self.assertRaisesRegex(client.ContractError,'expected failure'):
                runner.run([sys.executable,'-c','import sys; sys.exit("expected failure")'])
        self.assertIn('[RP1 DEBUG] command',stderr.getvalue())
        self.assertIn('expected failure',stderr.getvalue())

    def test_requirements_do_not_pin_the_product(self):
        for version in ['2.0.0','2.0.0+changed','2.0.0-rc.1','123.45.6']:
            client.validate_consumer_provider({'identity':identity(version)})

    def test_incompatible_interfaces_digests_capabilities_fail(self):
        for field in ['interfaces','uapiSha256','capabilities','repository','contract','schemaVersion']:
            changed=identity();changed[field]={} if field in ['interfaces','uapiSha256'] else [] if field=='capabilities' else 'wrong'
            with self.subTest(field=field),self.assertRaises(client.ContractError):
                client.validate_consumer_provider({'identity':changed})
        with self.assertRaises(client.ContractError):client.validate_consumer_provider({'version':'0.0.1'})

    def test_malformed_versions_and_contradictory_routes_fail(self):
        for version in ['1.1.2','0.0.1','', '01.2.3', '1.2', '1.2.3-01', '1.2.3+', '1.2.3 '+ 'x'*60]:
            with self.subTest(version=version),self.assertRaises(client.ContractError):
                client.validate_consumer_provider({'identity':identity(version)})
        value=identity();value['compatibilityIdentities']['gpio4']='wrong'
        with self.assertRaises(client.ContractError):client.validate_consumer_provider({'identity':value})

    def test_duplicate_and_oversized_json_fail(self):
        for raw in ['{"status":"ok","status":"error"}','x'*(client.MAX_API_BYTES+1)]:
            with self.assertRaises(client.ContractError):client.strict_json(raw)

    def test_provider_exit_and_operation_cannot_be_hidden(self):
        good={'schemaVersion':1,'contract':client.PUBLIC_CONTRACT,'operation':'apply','status':'ok'}
        for code,value in [(1,good),(0,{**good,'operation':'remove'}),(0,{**good,'status':'error'}),
                           (0,{**good,'schemaVersion':True})]:
            process=subprocess.CompletedProcess([],code,json.dumps(value))
            with patch.object(client.subprocess,'run',return_value=process),self.assertRaises(client.ContractError):
                client.invoke(Path('/verified/provider.py'),'apply')

    def test_client_calls_public_plan_then_effect_and_checks_absence(self):
        calls=[]
        def invoke(path,operation,*args):
            calls.append((operation,args))
            if operation=='status':return {'retirementPending':False}
            if operation=='removal-plan':return {'planSha256':'a'*64}
            return {'postconditions':{'providerAbsent':True,'transmissionAuthorized':False}}
        args=client.parser().parse_args(['remove'])
        with patch.object(client.ACTIVE_FACADE.__class__,'exists',return_value=True), \
             patch.object(client,'retained_facade',return_value=Path('/verified/provider.py')), \
             patch.object(client,'bootstrap',return_value=(Path('/verified/maintained.py'),'devel')), \
             patch.object(client,'invoke',side_effect=invoke):
            client.execute_client(args)
        self.assertEqual([x[0] for x in calls],['status','removal-plan','remove'])
        self.assertIn('a'*64,calls[-1][1])

    def test_old_authenticated_facade_upgrades_removal_tooling(self):
        args=client.parser().parse_args(['remove'])
        with patch.object(Path,'exists',return_value=True), \
             patch.object(client,'retained_facade',return_value=Path('/old/provider.py')), \
             patch.object(client,'bootstrap',return_value=(Path('/maintained/provider.py'),'devel')) as bootstrap, \
             patch.object(client,'invoke',side_effect=[{}, {'retirementPending':False},
                {'planSha256':'a'*64},{'postconditions':{'providerAbsent':True,'transmissionAuthorized':False}}]) as invoke:
            client.execute_client(args)
            bootstrap.assert_called_once()
            self.assertEqual(invoke.call_args.args[0],Path('/maintained/provider.py'))

    def test_removal_result_file_is_written_only_after_verified_absence(self):
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw).resolve();root.chmod(0o700)
            marker=root/'active.json';marker.write_text('{}')
            output=root/'result.json'
            args=client.parser().parse_args(['remove','--result-file',str(output)])
            with patch.object(client,'ACTIVE_FACADE',marker),patch.object(client,'retained_facade',return_value=root/'provider.py'),patch.object(client,'bootstrap',return_value=(root/'maintained.py','devel')):
                for absent in [False,True]:
                    with patch.object(client,'invoke',side_effect=[{'retirementPending':False}, {'planSha256':'a'*64},{'postconditions':{'providerAbsent':absent,'transmissionAuthorized':False}}]):
                        if not absent:
                            with self.assertRaises(client.ContractError):client.execute_client(args)
                            self.assertFalse(output.exists())
                        else:client.execute_client(args)
            self.assertEqual(json.loads(output.read_text()),{'schemaVersion':1,'contract':'wsprrypi-rp1-provider-removal-v1','outcome':'absent'})

    def test_retirement_excludes_restart_worker_and_releases_on_error(self):
        import runtime_reconcile as worker
        self.assertEqual(client.RECONCILE_LOCK, worker.LOCK)
        real_stat = os.fstat
        def root_stat(fd):
            fields = list(real_stat(fd))
            fields[4] = 0
            return os.stat_result(fields)
        with tempfile.TemporaryDirectory() as tmp, contextlib.ExitStack() as stack:
            lock = Path(tmp)/'lock'
            stack.enter_context(patch.object(client, 'RECONCILE_LOCK', lock))
            stack.enter_context(patch.object(worker, 'LOCK', lock))
            stack.enter_context(patch.object(os, 'fstat', side_effect=root_stat))
            stack.enter_context(patch.object(client, 'ACTIVE_FACADE', Path(tmp)))
            stack.enter_context(patch.object(client, 'retained_facade', return_value=Path(tmp)/'facade'))
            args = client.parser().parse_args(['prepare-runtime-removal'])
            def effect(entry, command, *args):
                if command == 'removal-plan':
                    return {'planSha256':'b'*64}
                self.assertEqual(command, 'prepare-runtime-removal')
                with self.assertRaises(worker.ReconciliationBusy), worker.Linux().lock():
                    self.fail('restart entered during retirement')
                raise client.ContractError('failed retirement')
            stack.enter_context(patch.object(client, 'invoke', side_effect=effect))
            with self.assertRaisesRegex(client.ContractError, 'failed retirement'):
                client._execute_client(args)
            with worker.Linux().lock():
                with self.assertRaisesRegex(client.ContractError, 'busy'):
                    client._execute_client(args)
            lock.chmod(0o644)
            with self.assertRaisesRegex(client.ContractError, 'unsafe'):
                client._execute_client(args)

    def test_absent_provider_preparation_and_repeat_removal_are_noops(self):
        for command in ['prepare-runtime-removal','remove']:
            args=client.parser().parse_args([command])
            with patch.object(Path,'exists',return_value=False),patch.object(client,'bootstrap',return_value=(Path('/verified/provider.py'),'devel')),patch.object(client,'invoke',return_value={'retirementPending':False}) as invoke:
                client.execute_client(args);self.assertEqual(invoke.call_args.args[1],'status')
        args=client.parser().parse_args(['remove','--remove','true'])
        with patch.object(Path,'exists',return_value=False),patch.object(client,'bootstrap',return_value=(Path('/verified/provider.py'),'devel')),patch.object(client,'invoke',return_value={'retirementPending':False}),self.assertRaises(client.ContractError):client.execute_client(args)

    def test_out_of_band_plan_change_stops_before_effect(self):
        with tempfile.TemporaryDirectory() as raw:
            state=Path(raw).resolve()
            (state/'client.json').write_text(json.dumps({'skip':False,'entrypoint':str(state/'provider-source/scripts/provider_lifecycle.py'),'planSha256':'a'*64}))
            args=client.parser().parse_args(['apply','--state-dir',str(state)])
            with patch.object(client,'validate_source'), patch.object(client,'invoke',return_value={'planSha256':'b'*64}) as invoke:
                with self.assertRaisesRegex(client.ContractError,'outside the acknowledged'):client.execute_client(args)
                self.assertEqual(invoke.call_count,1)

    def test_refuses_contradictory_removal_postconditions(self):
        args=client.parser().parse_args(['remove'])
        with patch.object(client.ACTIVE_FACADE.__class__,'exists',return_value=True), \
             patch.object(client,'retained_facade',return_value=Path('/verified/provider.py')), \
             patch.object(client,'bootstrap',return_value=(Path('/verified/maintained.py'),'devel')), \
             patch.object(client,'invoke',side_effect=[{'retirementPending':False}, {'planSha256':'a'*64},{'postconditions':{'providerAbsent':False,'transmissionAuthorized':False}}]), \
             self.assertRaises(client.ContractError):client.execute_client(args)

    def test_app_policy_selects_channel_without_hardware_or_provider_internals(self):
        self.assertEqual(client.source_policy('devel'),'development')
        self.assertEqual(client.source_policy('main'),'production')
        for value in ['HEAD','unknown','detached']:
            with self.assertRaises(client.ContractError):client.source_policy(value)
        source=(ROOT/'scripts/rp1_gpclk_dkms_install.py').read_text()
        for forbidden in ['runtime_source_identity','CONSUMER_PROVIDER_VERSION','def apply_development','def retain_provider_migration','ast.literal_eval']:
            self.assertNotIn(forbidden,source)

    def test_canonical_repository_accepts_https_and_ssh_without_other_authorities(self):
        for prefix in ['https://github.com/','ssh://git@github.com/','git@github.com:']:
            for suffix in ['', '.git', '.git/']:
                self.assertEqual(client.canonical_origin(prefix+client.REPOSITORY+suffix),client.REPOSITORY_URL)
        for value in ['https://attacker.example/'+client.REPOSITORY,'git@github.com:foreign/RP1-GPCLK-DKMS.git',
                      'https://github.com/'+client.REPOSITORY+'.git?redirect=evil','http://github.com/'+client.REPOSITORY]:
            with self.assertRaises(client.ContractError):client.canonical_origin(value)

    def test_selected_provider_ignores_enclosing_worktree(self):
        provider=Path(os.environ.get('RP1_DKMS_SOURCE',ROOT.parent/'RP1-GPCLK-DKMS')).resolve()
        enclosing=str(ROOT/'unrelated.git')
        with patch.dict(os.environ, GIT_DIR=enclosing, GIT_WORK_TREE=str(ROOT), GIT_ALLOW_PROTOCOL='file'):
            self.assertEqual(client.run_git(provider,'rev-parse','--show-toplevel'),str(provider))
            self.assertEqual(client.provider_git_environment()['GIT_ALLOW_PROTOCOL'],'file')

    def test_historical_lineages_cannot_execute_selected_helpers(self):
        provider=Path(os.environ.get('RP1_DKMS_SOURCE',ROOT.parent/'RP1-GPCLK-DKMS'))
        with tempfile.TemporaryDirectory() as raw, patch.object(client,'invoke') as invoke:
            root=Path(raw).resolve()
            source=root/'source'
            subprocess.run(['git','clone','--quiet','--no-local',str(provider),str(source)],check=True)
            client.run_git(source,'remote','set-url','origin',client.REPOSITORY_URL)
            for index,revision in enumerate(('8c16d3c237cb1267cbedafb5da2bb74132ca5de0',
                                              'cc53e2024ccf186ff158b296817f6dad7f30bf76',client.INTEGRATION_BASE)):
                client.run_git(source,'checkout','--quiet','--detach',revision)
                with self.subTest(revision=revision),self.assertRaises(client.ContractError):
                    client.bootstrap(root/str(index),'checkout:'+str(source),'explicit-source')
            invoke.assert_not_called()

    def test_historical_source_rejected_for_every_remote_selector(self):
        release={'tag_name':'v2.0.0','draft':False,'published_at':'fixture',
                 'assets':[{'name':name} for name in ('SHA256SUMS','rp1-gpclk-dkms-installation-manifest-v1.json')]}
        authority={'id':client.REPOSITORY_ID,'full_name':client.REPOSITORY}
        for selector in ('auto','release','release:v2.0.0','devel','commit:'+client.INTEGRATION_BASE):
            with self.subTest(selector=selector), patch.object(client,'invoke') as invoke, \
                 patch.object(client,'DEFAULT_RELEASE_TAG','v2.0.0'), \
                 patch.object(client,'DEFAULT_RELEASE_COMMIT',client.INTEGRATION_BASE), \
                 patch.object(client,'fetch_json',side_effect=[authority,[release] if selector=='release' else release]), \
                 patch.object(client.subprocess,'run'), \
                 patch.object(client,'run_git',side_effect=[client.REPOSITORY_URL,client.INTEGRATION_BASE,client.REPOSITORY_URL,client.REPOSITORY_URL]):
                with self.assertRaisesRegex(client.ContractError,'historical'):
                    client.bootstrap(ROOT,selector,'explicit-source')
                invoke.assert_not_called()

    def test_post_import_source_contract_before_execution(self):
        provider=Path(os.environ.get('RP1_DKMS_SOURCE',ROOT.parent/'RP1-GPCLK-DKMS'))
        contract=json.loads((provider/'release/wsprrypi-consumer-contract.json').read_bytes())
        header=(provider/'include/rp1_gpclk/version.h').read_text()
        commit='a'*40
        def git(path,command,*args):
            if args==('--show-toplevel',):return str(path)
            if command=='cat-file':return header if args[-1].endswith('.h') else json.dumps(contract)
            return {'rev-parse':commit,'config':client.REPOSITORY_URL,'remote':client.REPOSITORY_URL,'ls-files':'H file',
                    'status':'','merge-base':''}[command]
        with patch.object(client,'run_git',side_effect=git):
            self.assertEqual(client.validate_source(provider,commit),client.header_product(header))
            for field in ('providerRepository','providerRepositoryId','runtimeBinding','runtimeUpdate','runtimeReadiness'):
                with patch.dict(contract,{field:'wrong'}),self.assertRaises(client.ContractError):
                    client.validate_source(provider,commit)

    def test_clean_ssh_origin_checkout_respects_import_boundary_offline(self):
        provider=Path(os.environ.get('RP1_DKMS_SOURCE',ROOT.parent/'RP1-GPCLK-DKMS'))
        with tempfile.TemporaryDirectory() as raw:
            root=Path(raw).resolve();root.chmod(0o700);source=root/'source';state=root/'state';state.mkdir(mode=0o700)
            subprocess.run(['git','clone','--no-local','--quiet',str(provider),str(source)],check=True)
            subprocess.run(['git','-C',str(source),'remote','set-url','origin','git@github.com:'+client.REPOSITORY+'.git'],check=True)
            if client.run_git(source,'rev-parse','HEAD')==client.INTEGRATION_BASE:
                with patch.object(client,'invoke') as invoke, self.assertRaises(client.ContractError):
                    client.bootstrap(state,'checkout:'+str(source),'explicit-source')
                invoke.assert_not_called()
                return
            entrypoint,selected=client.bootstrap(state,'checkout:'+str(source),'explicit-source')
            self.assertTrue(entrypoint.is_file());self.assertEqual(selected,'checkout:'+str(state/'provider-source'))
            self.assertEqual(client.run_git(source,'remote','get-url','origin'),'git@github.com:'+client.REPOSITORY+'.git')

    def test_real_provider_public_identity_satisfies_compiled_consumer(self):
        provider=Path(os.environ.get('RP1_DKMS_SOURCE',ROOT.parent/'RP1-GPCLK-DKMS'))
        p=subprocess.run([sys.executable,str(provider/'scripts/provider_lifecycle.py'),'identity'],capture_output=True,text=True,check=True)
        value=client.strict_json(p.stdout)
        self.assertEqual(value['contract'],client.PUBLIC_CONTRACT)
        client.validate_consumer_provider({'identity':value['providerIdentity']})
        # The portable adapter adds only host typedef/include guards.
        adapted=(ROOT/'src/WSPR-Transmitter/src/rp1_gpclk_uapi.h').read_text()
        canonical=(provider/'include/uapi/linux/rp1_gpclk.h').read_text()
        portable='''#ifdef __linux__
#include <linux/ioctl.h>
#include <linux/types.h>
#else
#include <stdint.h>
#include <sys/ioctl.h>
typedef uint16_t __u16;
typedef uint32_t __u32;
typedef uint64_t __aligned_u64;
#endif'''
        self.assertEqual(adapted.replace(portable,'#include <linux/ioctl.h>\n#include <linux/types.h>'),canonical)


if __name__=='__main__':unittest.main(verbosity=2)
