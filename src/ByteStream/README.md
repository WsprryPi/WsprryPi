# Byte-stream contract

This component retains the header-only `wsprrypi::byte_stream::ByteStream` contract used by the independent TLS, HTTP, and USB management adapters.

Adapters return promptly and never retain caller spans. `Progress` transfers 1 through the supplied span size; other results transfer zero bytes. A failed write may have an unknown effect. Trust, framing, deadlines, authentication, and uncertain mutation recovery belong to the consuming management adapter.

Run `make -C src/ByteStream test` for the standalone C++20 API check. The component depends only on the standard library and retains its [MIT license](LICENSE.md). WsprryPi owns this interface.
