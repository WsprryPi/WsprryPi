#!/usr/bin/env python3
"""Protected adapter: refresh on image check, retain exact code for recovery."""
import argparse
import contextlib
import hashlib
import io
import json
from pathlib import Path
import stat
import sys
import types

ROOT = Path('/usr/local/lib/wsprrypi/pico-usb')
PICOTOOL = None  # Debian staging selects the package-owned executable.
CACHE = Path('/var/cache/wsprrypi/pico-usb')
STATE = Path('/var/lib/wsprrypi/pico-usb')


def protected(path):
    for item in (path,*path.parents):
        info = item.lstat()
        if stat.S_ISLNK(info.st_mode) or info.st_uid != 0 or info.st_mode & 0o022:
            raise ValueError('Shared installer must remain root-owned and protected')


def manager(root):
    protected(root/'deployment.json')
    descriptor = json.loads((root/'deployment.json').read_bytes())
    if descriptor.get('schema') != 'wsprrypi-pico-usb-deployment/2':
        raise ValueError('Unsupported shared installer deployment')
    verified = {}
    if set(descriptor['adapter_files']) != {'entry.py','bundle.py','policy.json'}:
        raise ValueError('Incomplete shared installer adapter')
    for name,digest in descriptor['adapter_files'].items():
        path = root/name
        protected(path)
        verified[name] = path.read_bytes()
        if hashlib.sha256(verified[name]).hexdigest() != digest:
            raise ValueError('Shared installer adapter changed; reinstall the Pi package')
    module = types.ModuleType('pico_usb_bundle')
    module.__file__ = str(root/'bundle.py')
    exec(compile(verified['bundle.py'],module.__file__,'exec'),module.__dict__)
    return module,module.Store(root,module.decode(verified['policy.json']))


def invoke(manifest,payload,arguments):
    module = types.ModuleType('wsprrypico_shared_installer')
    module.__file__ = str(ROOT/'retained-usb-installer.py')
    exec(compile(payload['usb_installer.py'],module.__file__,'exec'),module.__dict__)
    if module.INSTALLER_VERSION != manifest['installer_version']:
        raise ValueError('Shared installer version differs from its receipt')
    if (any(arg.split('=', 1)[0] == '--require-control-sha256' for arg in arguments)
            and not callable(getattr(module,'admit_control_schema',None))):
        return 2,{'schema':'wsprrypico-usb-result/1','installer_version':manifest['installer_version'],
                  'installer_contract':1,'installer_source':manifest['source'],'ok':False,
                  'recovery_required':False,
                  'error':'The retained Pico installer cannot check settings compatibility. Update the shared installer and check the image again.'}
    if arguments[0] == 'recover-update' and not all(callable(getattr(module, name, None)) for name in
                                                   ('recover_update_checkpoint', 'private_migration_progress')):
        return 2,{'schema':'wsprrypico-usb-result/1','installer_version':manifest['installer_version'],
                  'installer_contract':1,'installer_source':manifest['source'],'ok':False,
                  'recovery_required':True,
                  'error':'Recover and Update needs a newer shared installer. Check the correction again.'}
    if arguments[0] == 'erase' and not callable(getattr(module,'erase_transaction',None)):
        return 2,{'schema':'wsprrypico-usb-result/1','installer_version':manifest['installer_version'],
                  'installer_contract':1,'installer_source':manifest['source'],'ok':False,'operation':'erase',
                  'recovery_required':False,
                  'error':'The retained USB installer lacks full erase. Check for an installer update before erasing.'}
    if PICOTOOL is not None:
        if any(arg.split('=', 1)[0] in ('--picotool', '--download-picotool') for arg in arguments):
            raise ValueError('The packaged USB installer uses the system picotool package')
        arguments = [*arguments, '--picotool=' + PICOTOOL]
    with contextlib.redirect_stdout(io.StringIO()) as output:
        code = module.main(arguments,schema_bytes=payload[f"release-manifest-{manifest['firmware_manifest_schema']}.schema.json"])
    result = json.loads(output.getvalue())
    if result.get('schema') != 'wsprrypico-usb-result/1' or result.get('installer_version') != manifest['installer_version']:
        raise ValueError('Incompatible shared installer result')
    result['installer_contract'] = 1  # Host result/transaction contract is independent of storage layout.
    result['installer_source'] = manifest['source']
    return code,result


def run(arguments,distribution,store,cache=CACHE,state=STATE):
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('operation',choices=('plan','upgrade','recover','recover-update','discover','erase'))
    parser.add_argument('--output',type=Path)
    parser.add_argument('--bundle',type=Path)
    parser.add_argument('--local-bundle',type=Path)
    parser.add_argument('--transaction',type=Path)
    parser.add_argument('--state-dir',type=Path,default=state)
    args,_ = parser.parse_known_args(arguments)
    if args.state_dir != state:
        raise ValueError('The Pi adapter uses its protected private state directory')
    state.mkdir(parents=True,exist_ok=True,mode=0o700)
    if args.operation != 'recover':
        cache.mkdir(parents=True,exist_ok=True,mode=0o700)
    with distribution.lock(store.root,owner=store.owner):
        pending = 0 if args.operation == 'recover' else store.prune(cache,state,retain_history=args.operation in ('erase','recover-update'))
        update = None
        if args.operation == 'recover':
            if args.transaction is None:
                raise ValueError('Recovery requires its retained transaction')
            original = args.transaction.absolute()
            link = original.parent.parent / ('.successor-' + original.parent.name + '.json')
            if link.exists() or link.is_symlink():
                raise ValueError('Use the linked correction transaction to continue recovery')
            manifest,payload = store.recovery(original,state)
        else:
            if args.operation == 'plan':
                if args.output is None or args.output.parent != cache:
                    raise ValueError('Image checks require a protected firmware cache destination')
                selected = store.refresh()
                identity,update = selected['identity'],selected['update']
                store.bind(args.output.name,identity)
            elif args.operation in ('upgrade','recover-update','erase'):
                if args.operation == 'recover-update':
                    if not args.transaction:
                        raise ValueError('Recover and Update requires the original private transaction')
                    # Validate original ownership, but execute the independently
                    # checked correction with its own frozen installer.
                    store.recovery(args.transaction.absolute(),state)
                    if args.local_bundle is not None:
                        if args.bundle is not None:
                            raise ValueError('Select only one checked correction')
                        args.bundle = args.local_bundle
                if args.operation in ('upgrade','recover-update'):
                    if args.bundle is None or args.bundle.parent != cache:
                        raise ValueError('Installation requires its checked firmware bundle')
                    identity = store.planned(args.bundle.name)
                else:
                    # Erase needs no firmware plan or download. Freeze the active
                    # verified installer so interrupted erases recover offline.
                    try:
                        selected = store.refresh()
                    except Exception as error:
                        # Bootstrap cannot touch USB. Let the host reconnect and
                        # release its preliminary hold instead of demanding recovery.
                        return 2,{'schema':'wsprrypico-usb-result/1','installer_contract':1,
                                  'installer_version':'adapter','ok':False,'operation':'erase',
                                  'error':str(error),**getattr(error,'details',{}),'recovery_required':False}
                    identity,update = selected['identity'],selected['update']
                if pending >= 8:
                    raise ValueError('Eight unresolved firmware transactions retained; finish recovery before another update')
                bucket = store.snapshot(state,identity)
                arguments = list(arguments)
                if '--state-dir' in arguments:
                    arguments[arguments.index('--state-dir')+1] = str(bucket)
                else:
                    arguments += ['--state-dir',str(bucket)]
            else:
                current = store.active()
                distribution.require(current is not None,
                                     'Pico USB installer is not cached; download and check an image first')
                identity = current['identity']
            manifest,payload = store.load(identity)
        try:
            code,result = invoke(manifest,payload,arguments)
            if update:
                result['installer_update'] = update
            return code,result
        finally:
            if args.operation != 'recover':
                store.prune(cache,state,retain_history=args.operation in ('erase','recover-update'))


def main():
    root = Path(__file__).resolve().parent
    distribution,store = manager(root)
    code,result = run(sys.argv[1:],distribution,store)
    print(json.dumps(result,sort_keys=True))
    return code


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print(json.dumps({'schema':'wsprrypico-usb-result/1','installer_contract':1,
                          'installer_version':'adapter','ok':False,'error':str(error),
                          'recovery_required':len(sys.argv)>1 and sys.argv[1] in ('upgrade','recover','recover-update','erase'),
                          **getattr(error,'details',{})}))
        sys.exit(2)
