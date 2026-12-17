#!/usr/bin/env python3
"""Prepare production generation 1 for the pinned Support Inbox issuer."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from enum import Enum
import hashlib
import os
from pathlib import Path
import pwd
import subprocess
import sys

import prepare_support_bundle_intake_manifest as preparation


class ProductionPreparationError(RuntimeError):
    pass


class ProductionPreparationStatus(Enum):
    proposed = "proposed"
    committed = "committed"
    committed_sync_uncertain = "committed_sync_uncertain"


@dataclass(frozen=True)
class ProductionPreparationResult:
    status: ProductionPreparationStatus
    generation: int
    signing_key_id: str
    bundle_key_id: str
    manifest_sha256: str


@dataclass(frozen=True)
class ProductionPaths:
    openssl: Path
    private_key: Path
    signing_metadata: Path
    bundle_metadata: Path
    staging_root: Path


def production_paths() -> ProductionPaths:
    base = (Path(pwd.getpwuid(os.geteuid()).pw_dir)
            / "Library/Application Support/WsprryPi Support Intake")
    return ProductionPaths(
        Path("/opt/homebrew/opt/openssl@3/bin/openssl"),
        base / "keys/signing/wsprrypi-intake-2026-01.ed25519-private.pem",
        base / "public-staging/wsprrypi-intake-2026-01.public.json",
        base / "public-staging/wsprrypi-bundle-2026-01.public.json",
        base / "manifests",
    )


def prepare_generation_1(*, approve: bool, paths: ProductionPaths,
                         published_at: str, expires_at: str
                         ) -> ProductionPreparationResult:
    openssl = preparation.require_openssl(paths.openssl)
    private_key = preparation.require_file(paths.private_key, "private signing key", 0o400)
    signing_metadata = preparation.require_file(paths.signing_metadata, "signing metadata")
    bundle_metadata = preparation.require_file(paths.bundle_metadata, "bundle metadata")
    signing_key_id, expected_public = preparation.signing_metadata(signing_metadata)
    bundle_key_id, _ = preparation.bundle_metadata(bundle_metadata)
    code, public_der = preparation.bounded_tool_output(
        [str(openssl), "pkey", "-in", str(private_key), "-pubout", "-outform", "DER"],
        preparation.MAX_TOOL_OUTPUT_BYTES)
    if code != 0 or public_der != preparation.ED25519_SPKI_PREFIX + expected_public:
        raise ProductionPreparationError("private key does not match signing metadata")
    manifest = preparation.build_manifest(
        generation=1, published_at=published_at, expires_at=expires_at,
        status="active", minimum_client_protocol=2,
        minimum_upload_version="3.2.0", request_url=None, direct_issue_upload=True,
        release_url="https://github.com/WsprryPi/WsprryPi/releases/latest",
        user_message=None, bundle_key_id=bundle_key_id)
    digest = hashlib.sha256(manifest).hexdigest()
    if not approve:
        if paths.staging_root.exists() or paths.staging_root.is_symlink():
            staging = preparation.require_staging(paths.staging_root)
            if any(staging.iterdir()):
                raise ProductionPreparationError("manifest staging root is not empty")
        return ProductionPreparationResult(ProductionPreparationStatus.proposed, 1,
                                           signing_key_id, bundle_key_id, digest)
    staging = preparation.require_staging(paths.staging_root)
    if any(staging.iterdir()):
        raise ProductionPreparationError("manifest staging root is not empty")
    prepared = preparation.prepare(
        openssl=openssl, private_key=private_key,
        signing_metadata_path=signing_metadata, bundle_metadata_path=bundle_metadata,
        staging_directory=staging, generation=1, published_at=published_at,
        expires_at=expires_at, status="active", minimum_client_protocol=2,
        minimum_upload_version="3.2.0", request_url=None, direct_issue_upload=True,
        release_url="https://github.com/WsprryPi/WsprryPi/releases/latest",
        user_message=None)
    status = (ProductionPreparationStatus.committed
              if prepared.status is preparation.PreparationStatus.committed
              else ProductionPreparationStatus.committed_sync_uncertain)
    return ProductionPreparationResult(status, prepared.generation,
                                       prepared.signing_key_id, prepared.bundle_key_id,
                                       prepared.manifest_sha256)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--approve", action="store_true")
    parser.add_argument("--published-at", required=True)
    parser.add_argument("--expires-at", required=True)
    arguments = parser.parse_args(argv)
    try:
        result = prepare_generation_1(
            approve=arguments.approve, paths=production_paths(),
            published_at=arguments.published_at, expires_at=arguments.expires_at)
    except (OSError, subprocess.SubprocessError, preparation.PreparationError,
            ProductionPreparationError):
        print("production manifest preparation failed", file=sys.stderr)
        return 1
    print(f"status: {result.status.value}")
    print(f"generation: {result.generation}")
    print(f"signing key ID: {result.signing_key_id}")
    print(f"bundle key ID: {result.bundle_key_id}")
    print(f"manifest SHA-256: {result.manifest_sha256}")
    return 0 if result.status is not ProductionPreparationStatus.committed_sync_uncertain else 2


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
