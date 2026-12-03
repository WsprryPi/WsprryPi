# Browser management contract

The single current prerelease `Wsprry-Control/1` contract remains major 1. Its current schema, generated validators, producer descriptors, and all consumers evolve together. There are no historical control views or version ranges. Independent transport, storage, and retained internal execution formats keep their own identities.

Capabilities advertise native `execution` and `message_limits`. `/api/control/v1/jobs`, descendants, and aliases return the ordinary unsupported-route response before body parsing or mutation for supported HTTP methods. Unsupported methods remain parser-level refusals. Authenticated `/status`, configuration/resources, native scheduling, and `/schedules/stop` remain available through the current management registry.

Validate closed document shape before field access, exact descriptor/returned-schema agreement, current limits, full identity/boot/profile generation, authorization, and revision before writes. Missing/extra fields, wrong types, unsupported carriers/versions, malformed documents, and changed bindings refuse without mutation. Preserve redaction, partial saved progress, complete apply semantics, per-target drafts, one explicit write, and accepted-write readback. Do not infer delivery or inactive output from disconnect.
