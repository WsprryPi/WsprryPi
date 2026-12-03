// SPDX-License-Identifier: MIT
#include "device_management/tls.hpp"
#include "device_connection_json.hpp"
#include <openssl/pem.h>
#include <algorithm>
#include <chrono>
#include <cstdlib>
#include <condition_variable>
#include <iostream>
#include <filesystem>
#include <mutex>
#include <thread>
#include <sys/stat.h>
using namespace wsprrypi;
#define CHECK(x) do { if (!(x)) throw std::runtime_error(#x); } while (false)
struct Resolver : TlsResolver {
  std::optional<std::vector<std::string>> result;
  unsigned calls{}, cancellations{};
  std::string last_host;
  bool begin(const std::string &host, unsigned) override { last_host = host; ++calls; return true; }
  auto poll() -> std::optional<std::vector<std::string>> override { return result; }
  void cancel() noexcept override { ++cancellations; }
};
int main(int argc, char **argv) {
  if (argc != 2) return 2;
  try {
    const std::string dir = argv[1];
    TlsSelection selection{"pico-test.local", {}, dir + "/ca.crt", dir + "/client.crt", dir + "/client.key", 18444};
    auto credentials = std::make_shared<TlsCredentials>(selection);
    CHECK(credentials->matches(TlsCredentials(selection)));
    // Local credential loading must reject malformed and non-RFC5280 dates,
    // even when a general ASN.1 time parser accepts their wider syntax.
    const auto reject_date = [&](bool start, int type, const std::string &value) {
      std::unique_ptr<BIO, decltype(&BIO_free)> input(
          BIO_new_file(selection.certificate_file.c_str(), "r"), BIO_free);
      CHECK(input);
      std::unique_ptr<X509, decltype(&X509_free)> certificate(
          PEM_read_bio_X509(input.get(), nullptr, nullptr, nullptr), X509_free);
      CHECK(certificate);
      std::unique_ptr<ASN1_TIME, decltype(&ASN1_TIME_free)> date(
          ASN1_STRING_type_new(type), ASN1_TIME_free);
      CHECK(date);
#if OPENSSL_VERSION_NUMBER >= 0x40100000L
      CHECK(ASN1_STRING_set1_data(date.get(),
          reinterpret_cast<const unsigned char *>(value.data()), value.size()) == 1);
#else
      CHECK(ASN1_STRING_set(date.get(), value.data(), value.size()) == 1);
#endif
      CHECK((start ? X509_set1_notBefore : X509_set1_notAfter)(certificate.get(), date.get()) == 1);
      CHECK(i2d_re_X509_tbs(certificate.get(), nullptr) > 0);
      auto invalid = selection; invalid.certificate_file = dir + "/invalid-time.crt";
      {
        std::unique_ptr<BIO, decltype(&BIO_free)> output(
            BIO_new_file(invalid.certificate_file.c_str(), "w"), BIO_free);
        CHECK(output && PEM_write_bio_X509(output.get(), certificate.get()) == 1);
      }
      bool rejected = false;
      try { (void)TlsCredentials(invalid); }
      catch (const std::runtime_error &e) {
        rejected = std::string(e.what()).find("invalid or outside its validity period") != std::string::npos;
      }
      std::filesystem::remove(invalid.certificate_file);
      if (!rejected) throw std::runtime_error("Certificate date was not rejected: " + value);
    };
    for (const bool start : {false, true}) {
      reject_date(start, V_ASN1_UTCTIME, "not-a-time");
      reject_date(start, V_ASN1_UTCTIME, "201301000000Z");
      reject_date(start, V_ASN1_UTCTIME, start ? "2001010000Z" : "4901010000Z");
      reject_date(start, V_ASN1_UTCTIME, start ? "200101000000+0000" : "490101000000+0000");
      reject_date(start, V_ASN1_GENERALIZEDTIME, start ? "20200101000000.1Z" : "20900101000000.1Z");
      reject_date(start, V_ASN1_UTCTIME,
          std::string(start ? "200101000000Z" : "490101000000Z") + '\0');
      reject_date(start, V_ASN1_GENERALIZEDTIME,
          std::string(start ? "20200101000000Z" : "20900101000000Z") + '\0');
    }
    auto alternate = selection; alternate.certificate_file = dir + "/other.crt"; alternate.key_file = dir + "/other.key";
    CHECK(!credentials->matches(TlsCredentials(alternate)));
    auto rotated = selection;
    rotated.certificate_file = dir + "/rotation.crt";
    rotated.key_file = dir + "/rotation.key";
    std::filesystem::copy_file(selection.certificate_file, rotated.certificate_file, std::filesystem::copy_options::overwrite_existing);
    std::filesystem::copy_file(selection.key_file, rotated.key_file, std::filesystem::copy_options::overwrite_existing);
    auto original = TlsCredentials(rotated);
    CHECK(original.matches(TlsCredentials(rotated)));
    std::filesystem::copy_file(alternate.certificate_file, rotated.certificate_file, std::filesystem::copy_options::overwrite_existing);
    std::filesystem::copy_file(alternate.key_file, rotated.key_file, std::filesystem::copy_options::overwrite_existing);
    CHECK(!original.matches(TlsCredentials(rotated)));
    std::filesystem::remove(rotated.certificate_file); std::filesystem::remove(rotated.key_file);
    std::uint64_t now{};
    auto resolver = std::make_unique<Resolver>(); auto *fake = resolver.get();
    TlsStream stream([&] { return now; }, TlsStream::Access::LoopbackTest, std::move(resolver));
    CHECK(!stream.begin_open(selection,credentials,"unsupported/1") && fake->calls==0);
    CHECK(stream.begin_open(selection, credentials));
    now += TlsStream::resolve_timeout_ms; stream.poll_open();
    CHECK(!stream.opening() && stream.observation().state == "failed");
    CHECK(stream.begin_open(selection, credentials)); stream.cancel(); stream.poll_open();
    CHECK(!stream.opening() && stream.observation().diagnostic.find("cancelled") != std::string::npos);
    fake->result = std::vector<std::string>{};
    CHECK(stream.begin_open(selection, credentials)); stream.poll_open(); CHECK(!stream.opening());
    fake->result = std::vector<std::string>{"192.0.2.1"};
    CHECK(stream.begin_open(selection, credentials)); stream.poll_open();
    CHECK(stream.observation().diagnostic.find("loopback") != std::string::npos);
    for (const std::string address : {"127.0.0.1", "127.0.0.2"}) {
      fake->result = std::vector<std::string>{address};
      CHECK(stream.begin_open(selection, credentials)); stream.poll_open();
      CHECK(stream.observation().address == address);
      CHECK(stream.observation().authenticated_identity.empty());
      stream.close();
    }
    CHECK(fake->calls == 6);
    auto spelled = selection; spelled.host = "PiCo-Test.LoCaL.";
    CHECK(stream.begin_open(spelled, credentials));
    CHECK(fake->last_host == "pico-test.local"); stream.close();
    for (const std::string invalid : {"", "pico..local", "pico.local..", "-pico.local", "pico-.local",
         "pico_local", "pico.local:443", "pico.local/", "pico.local\r\nHost: evil",
         "*.local", "127.1", "0127.0.0.1", "0x7f000001", "0x7f000001.", "127.0.0.1.", "256.0.0.1", "[::1]", "::g"}) {
      const auto before = fake->calls;
      auto bad = selection; bad.host = invalid;
      CHECK(!stream.begin_open(bad, credentials) && fake->calls == before);
      bad = selection; bad.expected_identity = invalid.empty() ? "*.local" : invalid;
      CHECK(!stream.begin_open(bad, credentials) && fake->calls == before);
    }
    CHECK(!canonical_network_identity(std::string("::1\0evil", 8)));
    CHECK(canonical_network_identity("PICO.LOCAL.") == "pico.local");
    CHECK(canonical_network_identity("2001:0DB8::1") == "2001:db8::1");
    CHECK(!canonical_network_identity(std::string(64, 'a') + ".local"));
    CHECK(canonical_network_identity(std::string(63, 'a') + ".local"));

    struct LookupState {
      std::mutex mutex;
      std::condition_variable changed;
      unsigned active{}, calls{}, maximum_active{};
      bool release_first{};
      std::vector<std::string> hosts;
    };
    auto lookup_state = std::make_shared<LookupState>();
    auto lookup = [lookup_state](const std::string &host, unsigned) {
      std::unique_lock lock(lookup_state->mutex);
      ++lookup_state->calls;
      ++lookup_state->active;
      lookup_state->maximum_active = std::max(lookup_state->maximum_active,
                                               lookup_state->active);
      lookup_state->hosts.push_back(host);
      lookup_state->changed.notify_all();
      if (lookup_state->calls == 1)
        if (!lookup_state->changed.wait_for(lock,std::chrono::seconds(5),[&] { return lookup_state->release_first; })) {
          std::cerr << "stage=tls-lookup-release; expected=explicit release; budget=5s\n";
          std::abort();
        }
      --lookup_state->active;
      lookup_state->changed.notify_all();
      return std::vector<std::string>{"127.0.0.1"};
    };
    auto first = system_tls_resolver_for_test(lookup);
    auto replacement = system_tls_resolver_for_test(lookup);
    CHECK(first->begin("first.local", 18444));
    {
      std::unique_lock lock(lookup_state->mutex);
      CHECK(lookup_state->changed.wait_for(lock, std::chrono::seconds(1),
                                           [&] { return lookup_state->calls == 1; }));
    }
    first->cancel();
    CHECK(replacement->begin("replacement.local", 18444));
    CHECK(!replacement->poll().has_value());
    {
      std::lock_guard lock(lookup_state->mutex);
      lookup_state->release_first = true;
      lookup_state->changed.notify_all();
    }
    std::optional<std::vector<std::string>> replacement_result;
    for (unsigned attempt = 0; attempt < 1000 && !replacement_result; ++attempt) {
      replacement_result = replacement->poll();
      std::this_thread::sleep_for(std::chrono::milliseconds(1));
    }
    CHECK(replacement_result == std::vector<std::string>{"127.0.0.1"});
    {
      std::lock_guard lock(lookup_state->mutex);
      CHECK(lookup_state->calls == 2);
      CHECK(lookup_state->maximum_active == 1);
      CHECK((lookup_state->hosts == std::vector<std::string>{"first.local", "replacement.local"}));
    }

    fake->result = std::vector<std::string>{};
    CHECK(stream.begin_open(selection, credentials)); stream.poll_open();
    const auto diagnostic = stream.observation().diagnostic; stream.close();
    CHECK(!diagnostic.empty() && stream.observation().diagnostic == diagnostic);
    auto native = std::make_unique<Resolver>(); auto *guarded = native.get();
    TlsStream production([&] { return now; }, TlsStream::Access::Production, std::move(native));
    setenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS", "1", 1);
    CHECK(!production.begin_open(selection, credentials) && guarded->calls == 0);
    DeviceConnectionSettings s; s.transport = "network"; s.hostname = "pico-test.local"; s.tcp_port = 18444;
    s.device_id = std::string(32, 'a'); s.tls_ca = selection.ca_file; s.tls_certificate = selection.certificate_file; s.tls_key = selection.key_file;
    s.path = "/dev/preserved"; s.usb_serial = "00000001";
    CHECK(parse_device_connection_settings(device_connection_settings_json(s), true) == s);
    s.hostname = "PiCo-Test.LoCaL."; s.tls_identity = "PICO-TEST.LOCAL.";
    CHECK(parse_device_connection_settings(device_connection_settings_json(s), true) == s);
    CHECK(parse_device_connection_settings(device_connection_settings_json(s), false) == s);
    auto old = device_connection_settings_json(s); old.erase("Transport");
    CHECK(parse_device_connection_settings(old, false).transport == "usb");
    for (auto key : {"Hostname", "TLS CA File", "TLS Client Certificate", "TLS Client Key", "Device ID"}) {
      auto invalid = device_connection_settings_json(s); invalid[key] = "";
      bool rejected = false; try { (void)parse_device_connection_settings(invalid, true); } catch (...) { rejected = true; }
      CHECK(rejected);
    }
    CHECK(device_connection_settings_json(s).dump().find("PRIVATE KEY") == std::string::npos);
    std::cout << "TLS certificate-date rejection, resolver deadlines/cancellation/address refresh, production guard, credential fingerprints and legacy/settings round trips passed with "
              << OpenSSL_version(OPENSSL_VERSION) << '\n';
  } catch (const std::exception &e) { std::cerr << e.what() << '\n'; return 1; }
}
