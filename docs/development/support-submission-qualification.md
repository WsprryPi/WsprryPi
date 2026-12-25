# Support submission qualification

Check the web and SSH clients against the same authenticated intake policy. Use isolated fixtures, separate case identities, and synthetic archives. Verify consent before collection and again before sending where required. Reject stale, mismatched, or exhausted authorization. A completed case must never supply the next case's archive or receipt.

Exercise a GitHub issue and a one-time invitation separately. Cover unavailable intake, retry after an uncertain reply, and explicit refusal. Keep transport, encryption, and receipt validation consistent between the shared uploader and standalone package. Verify public package bytes against the digest in the [operator instructions](https://pidocs.wsprrypi.net/devel/User_Interface/Maintenance/support_bundle.html#command-line-alternative) before execution. Do not send a live bundle as part of these checks.

## Reproduction and limits

Build from a clean checkout on the intended branch. Detached builds can embed a different identity and therefore produce a different digest. Test both entry points against the reviewed hosted package and verify its signed policy. Keep the original package accessible while any manual still pins it.

The [qualification record](https://github.com/WsprryPi/WsprryPi/blob/b1e8f71b3848df6255e12973c9de4995ecc172b3/docs/development/support-submission-qualification.md) includes the exact inputs, reproducible build commands, admission matrix, digest, publication checks, and exclusions. The [producer checks](https://github.com/WsprryPi/WsprryPi/actions/runs/50640481660) and [manual checks](https://github.com/WsprryPi/WsprryPi-Docs/actions/runs/50640597119) apply to those inputs. Recheck policy, package, and manual together after changes.
