#include "udp_logging/management.hpp"
// SPDX-License-Identifier: MIT
// Deterministic actual Pi coordinator/OpenSSL -> Pico ConsumerRadioApi/Mbed
// TLS. Transport is in-process; this does not qualify lwIP routing or hardware.
#include "mbedtls/platform.h"
#include "network/consumer_radio.hpp"
#include "network/bootstrap_codec.hpp"
#include "network/pico/consumer_radio_crypto.hpp"
#include "network_support.hpp"
#include "standalone/progress.hpp"
#include "provisioning/consumer_profile.hpp"
#include "provisioning/hostname.hpp"
#include "device_management/browser_api.hpp"
#include "device_management/management_identity.hpp"
#include "device_management/configuration.hpp"
#include "privileged_network_policy.hpp"
#include "protected_browser_fixture.hpp"
#include "device_management/consumer_radio.hpp"
#include <cassert>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <map>
#include <sys/wait.h>
#include <unistd.h>
#include <openssl/rand.h>
#include <random>
#include <set>
extern "C" mbedtls_ms_time_t mbedtls_ms_time(void) { return 1000; }
extern "C" int mbedtls_hardware_poll(void *, unsigned char *out,
                                     std::size_t count, std::size_t *received) {
  if (RAND_bytes(out, count) != 1)
    return -1;
  *received = count;
  return 0;
}
namespace {
using Json = nlohmann::json;
namespace pico = wsprrypico;
namespace pi = wsprrypi;
const std::string device(32, 'a');
struct Media : pico::provisioning::Media {
  std::array<std::uint8_t, 16384> data{};
  Media() { data.fill(255); }
  bool read(std::size_t at, std::span<std::uint8_t> out) override {
    std::copy_n(data.begin() + at, out.size(), out.begin());
    return true;
  }
  bool erase(std::size_t at) override {
    std::fill_n(data.begin() + at, 8192, 255);
    return true;
  }
  bool program(std::size_t at, std::span<const std::uint8_t> in) override {
    std::copy(in.begin(), in.end(), data.begin() + at);
    return true;
  }
};
struct Random : pico::provisioning::RandomSource {
  bool fail=false;
  bool fill(std::span<std::uint8_t> out) override {
    return !fail && RAND_bytes(out.data(), out.size()) == 1;
  }
};
struct HostClock {
  std::uint64_t now = 1000;
  std::uint64_t now_ms() const { return now; }
  std::optional<std::uint64_t> utc_now_ns() const {
    return 1800000000000000000ULL;
  }
  void wait_ms(std::uint64_t ms) { now += ms; }
};
struct FixtureEngine : pico::execution::RfEngine {
  pico::standalone::DryRunEngine dry;
  bool can_disable=true, failure_report=false, reported_active=false;
  unsigned disables{},prepares{};
  std::optional<pico::execution::Job> accepted;
  pico::execution::PrepareResult prepare(const pico::execution::Job &j) override {
    ++prepares;
    auto result = dry.prepare(j);
    if (result.accepted) accepted = j;
    return result;
  }
  bool schedules_locally() const override { return true; }
  bool schedule(const pico::execution::Job &j,std::uint64_t n,const pico::execution::LocalStartConditions &c) override {return dry.schedule(j,n,c);}
  bool begin(const pico::execution::Job &j,std::uint64_t n) override {return dry.begin(j,n);}
  pico::execution::EngineReport poll(std::uint64_t n) override {
    return failure_report ? pico::execution::EngineReport{pico::execution::EngineState::Failed,reported_active,{}} : dry.poll(n);
  }
  bool disable(std::uint64_t n) override {++disables;return can_disable&&dry.disable(n);}
  bool output_active() const override {return reported_active;}
};
struct ResourceFixture {
  network_test::Flash flash;
  network_test::Flash udp_flash;
  pico::logging::UdpStore udp_store{udp_flash};
  pico::standalone::Store store{flash};
  network_test::Clock clock;
  FixtureEngine engine;
  network_test::Identity identities;
  pico::execution::JobService service{clock,engine,identities,network_test::Fixture::physical_policy()};
  pico::standalone::Scheduler scheduler{store,service};
  network_test::Network network;
  pico::network::BrowserApi api{service,store,scheduler,network,device,"test-firmware"};
  pico::logging::UdpSender udp_sender{device,service.status().boot_id,"pico.local"};
  pico::logging::Logger udp_logger{device,service.status().boot_id,"pico.local"};
  ResourceFixture(){assert(store.load());assert(udp_store.load());api.udp_logging_service(udp_store,udp_sender);udp_logger.udp_sink(udp_sender);api.logging_service(udp_logger);}
};
// Simulate a historical discovery policy inside a genuine encrypted response.
// Ordinary tests delegate unchanged to production Mbed TLS.
struct PolicyCrypto : pico::network::ConsumerRadioCrypto {
  pico::network::PicoConsumerRadioCrypto actual;
  unsigned version{};
  std::function<void(Json &)> management_edit;
  bool begin() override { return actual.begin(); }
  std::array<std::uint8_t, 32> public_key() const override {
    return actual.public_key();
  }
  bool authenticate(pico::execution::FrameBuffer &packet,
                    const pico::network::ConsumerRadioBinding &binding,
                    std::string_view password) override {
    return actual.authenticate(packet, binding, password);
  }
  std::optional<pico::execution::InputView>
  open(pico::execution::FrameBuffer &packet,
       const pico::network::ConsumerRadioBinding &binding,
       std::uint64_t sequence) override {
    return actual.open(packet, binding, sequence);
  }
  std::optional<pico::network::HttpResponse>
  seal(pico::execution::InputView plain,
       const pico::network::ConsumerRadioBinding &binding,
       std::uint64_t sequence) {
    if (version || management_edit) {
      auto value = Json::parse(static_cast<std::string>(plain), nullptr, false);
      if (value.is_object() && value.contains("body") &&
          value["body"].contains("limits")) {
        auto &body = value["body"];
        if (version) {
          body["schema"] = "transmitter-management/" + std::to_string(version);
          body["limits"]["idle_ms"] = 300000;
          body["limits"]["absolute_ms"] = 900000;
          if (version == 1) {
            body["limits"]["consumer_sessions"] = 1;
            body["limits"].erase("consumer_pending_logins");
          }
        }
        if (management_edit) management_edit(body);
        return actual.seal(value.dump(), binding, sequence);
      }
    }
    return actual.seal(plain, binding, sequence);
  }
  std::optional<pico::network::HttpResponse>
  seal_parts(std::span<const pico::execution::InputView> parts,
             const pico::network::ConsumerRadioBinding &binding,
             std::uint64_t sequence) override {
    if (version || management_edit) {
      std::string plain;
      for (const auto part : parts) plain += static_cast<std::string>(part);
      return seal(plain, binding, sequence);
    }
    return actual.seal_parts(parts, binding, sequence);
  }
  std::optional<pico::network::HttpResponse>
  seal_buffer(pico::execution::OutputBuffer plain,
              const pico::network::ConsumerRadioBinding &binding,
              std::uint64_t sequence) override {
    if (version || management_edit) return seal(plain.view(), binding, sequence);
    return actual.seal_buffer(std::move(plain), binding, sequence);
  }
  std::optional<pico::network::HttpResponse>
  seal_source(pico::execution::ResponseSourcePtr plain,
              const pico::network::ConsumerRadioBinding &binding,
              std::uint64_t sequence) override {
    if (version || management_edit) {
      std::string text;
      for (std::size_t offset = 0; offset < plain->size();) {
        const auto part = plain->at(offset);
        assert(!part.empty());
        text.append(reinterpret_cast<const char *>(part.data()), part.size());
        offset += part.size();
      }
      return seal(text, binding, sequence);
    }
    return actual.seal_source(std::move(plain), binding, sequence);
  }
  void clear() override { actual.clear(); }
};
// These adapter checks execute synchronously; the current target coordinator
// is exercised separately by the actual independent management pair.
bool with_management(const std::function<void()> &operation,bool = false) {operation();return true;}
struct Test {
  ResourceFixture f;
  network_test::Flash progress_flash;
  pico::standalone::Progress progress{progress_flash};
  Media media;
  Random random;
  HostClock host;
  pico::provisioning::ProfileStore profiles{media};
  pico::provisioning::RuntimeProfile runtime;
  pico::provisioning::LocalSettings local_settings{
      profiles, runtime, f.store, progress, device, "wsprrypico-0a60df.local"};
  PolicyCrypto crypto[4];
  pico::network::ConsumerRadioApi radio{f.api,
                                        profiles,
                                        runtime,
                                        random,
                                        {&crypto[0], &crypto[1], &crypto[2]},
                                        device,
                                        f.service.status().boot_id
                                        , &crypto[3]
                                        };
  DeviceConnectionSettings settings;
  std::string authority = "192.168.1.53", origin = "http://192.168.1.53";
  pico::network::ConsumerInterface interface =
      pico::network::ConsumerInterface::Station;
  bool drop = false, drop_mutation = false, tamper = false, replay = false;
  unsigned mutations{}, exchanges{}, last_response_status{};
  bool last_response_encrypted{};
  bool drop_recovery_finish=false, drop_before_recovery_finish=false;
  std::map<std::string,unsigned> handler_calls;
  std::string previous_packet;
  std::function<void()> before_identity;
  std::uint64_t transaction = 1, observed_generation = 1;
  explicit Test(bool configured=true, std::string callsign="AA0NT", std::string locator="EM18") {
    pico::provisioning::ConsumerProfile profile;
    profile.device_id = device;
    profile.ssid = "test-network";
    profile.password = "test-password";
    profile.time_server = "192.0.2.1";
    profile.callsign = std::move(callsign);
    profile.locator = std::move(locator);
    profile.power_dbm = 37;
    profile.tls_pending = true;
    profile.tls.hostname = "wsprrypico-0a60df.local";
    profile.request_sha256 = std::string(64, 'a');
    assert(profiles.load() &&
           profiles.select(
               pico::provisioning::ProfileSource::ConsumerProfile,
               pico::provisioning::serialize_consumer_profile(profile)));
    assert(runtime.load(profiles, device,
                        pico::provisioning::BuildBundleState::Absent));
    f.api.consumer_config(runtime);
    assert(progress.load());
    f.api.progress_settings(progress);
    f.api.local_usb_settings(local_settings);
    if (configured) {
      auto config = *pico::standalone::parse_config(network_test::config);
      config.wspr_dial_frequency_hz = 3568600;
      assert(f.scheduler.command("CONFIG " + pico::standalone::serialize_config(config)).find("true") != std::string::npos);
      assert(f.store.reserve(1791970000000000000ULL));
    }
    radio.admission(true);
    radio.listeners(true, "192.168.1.53", "wsprrypico-0a60df.local");
    f.api.management_availability({pico::network::ManagementProfile::Consumer,
                                   profiles.sequence(), true, false, false,
                                   true, true});
    settings.device_id = device;

  }
  auto client(bool logout_on_loss=false) {
    return std::make_unique<pi::ConsumerRadioClient>(
        [this](auto path, auto method, auto body, auto media) {
          return send(path, method, body, media);
        },
        [this] { return host.now; },logout_on_loss);
  }
  pi::PicoHttpResponse send(const std::string &path, const std::string &method,
                            std::string body, const std::string &type) {
    ++exchanges;
    if (path == "/api/consumer/v1/identity" && before_identity) {
      auto action = std::move(before_identity);
      before_identity = {};
      action();
    }
    if (runtime.generation() != observed_generation) {
      observed_generation = runtime.generation();
      f.api.management_availability({pico::network::ManagementProfile::Consumer,
                                     runtime.generation(), true, false, false,
                                     true, true});
    }
    if (drop_before_recovery_finish && path == "/api/consumer/v1/recovery/finish") {
      drop_before_recovery_finish=false;
      return {503,R"({"error":{"code":"reply_lost_before_dispatch"}})",{}};
    }
    ++handler_calls[path];
    pico::network::HttpRequest r{method,
                                 path,
                                 {},
                                 {{"host", authority},
                                  {"origin", origin},
                                  {"content-type", type},
                                  {"x-wsprrypico-radio", "1"}}};
    if (type == "application/octet-stream") {
      if (replay && !previous_packet.empty()) {
        body = previous_packet;
        replay = false;
      } else
        previous_packet = body;
      r.buffered_body = std::make_shared<pico::execution::FrameBuffer>();
      assert(r.buffered_body->reserve(body.size()));
      r.buffered_body->append(pico::execution::InputView(body));
    } else
      r.body = body;
    const auto before = f.store.config_sequence();
    const auto tx = transaction++;
    auto response = radio.handle(r, host.now, tx, interface);
    last_response_status=response.status;last_response_encrypted=response.type=="application/octet-stream";
    if (f.store.config_sequence() != before) {
      ++mutations;
      if (drop_mutation) {
        drop = true;
        drop_mutation = false;
      }
    }
    auto output = response.body_text();
    radio.finish_request(tx, !drop);
    if (drop_recovery_finish && path == "/api/consumer/v1/recovery/finish") {
      drop_recovery_finish=false;
      return {503,R"({"error":{"code":"reply_lost_after_dispatch"}})",{}};
    }
    if (drop && path == "/api/consumer/v1/request") {
      drop = false;
      return {503, R"({"error":{"code":"management_outcome_unknown"}})", {}, "application/json", pi::HttpLoss::AwaitingReply};
    }
    if (tamper && type == "application/octet-stream" && !output.empty()) {
      output.back() ^= 1;
      tamper = false;
    }
    return {response.status, output, response.etag, response.type};
  }
  pi::PicoHttpResponse coordinated(pi::ConsumerRadioClient &c,
                                   const std::string &method = "GET",
                                   const std::string &body = {},
                                   const std::string &revision = {}) {
    pi::PicoHttpResponse result;
    assert(with_management(
        [&] {
          result = pi::pico_configuration_request(
              [&](auto resource, auto verb, auto payload, auto etag) {
                return c.request(resource, verb, payload, etag);
              },
              c.device(), c.boot(), method, body, revision,
              interface == pico::network::ConsumerInterface::Station
                  ? "consumer_station"
                  : "consumer_ap",
              c.generation());
        },
        true));
    return result;
  }
};
void managed_read_loss(bool ap) {
  Test t;
  if (ap) {
    t.authority = "192.168.4.1";
    t.origin = "http://" + t.authority;
    t.interface = pico::network::ConsumerInterface::AccessPoint;
  }
  unsigned calls = 0, at = 0;
  bool repeat = false;
  std::vector<std::string> events;
  pi::HttpLoss loss = pi::HttpLoss::None;
  pi::ConsumerRadioClient client(
      [&](const auto &path, const auto &method, const auto &body, const auto &media) {
        ++calls;
        const bool interrupt = calls == at || (repeat && calls == at + 1);
        if (interrupt && loss == pi::HttpLoss::BeforeSend)
          return pi::PicoHttpResponse{503, "", {}, "application/json", loss};
        auto response = t.send(path, method, body, media);
        if (interrupt) {
          assert(response.status == 200);
          pi::PicoHttpResponse interrupted{503, R"({"error":{"code":"radio_response_unavailable","detail":"PRIVATE_VALUE"}})", {}, "application/json", loss};
          if (loss == pi::HttpLoss::None) interrupted.trace.wire_status = 503;
          else {
            interrupted.body.clear();
            interrupted.trace.stage = "receive_failed";
            interrupted.trace.socket_error = 104;
            interrupted.trace.elapsed_ms = 87;
          }
          return interrupted;
        }
        return response;
      }, [&] { return t.host.now; }, true, [&](std::string_view line) {
        assert(line.find("PRIVATE_VALUE") == line.npos && line.find("test-password") == line.npos);
        assert(line.find(device) == line.npos && line.find(t.authority) == line.npos);
        events.emplace_back(line);
      });
  assert(client.login(device, ap ? "consumer_ap" : "consumer_station", "test-password").status == 200);
  calls = 0;
  const auto baseline = t.coordinated(client);
  const auto count = calls;
  assert(baseline.status == 200 && count >= 6 && events.empty());
  bool identity_seen = false;
  for (auto failure : {pi::HttpLoss::BeforeSend, pi::HttpLoss::AwaitingReply}) {
    loss = failure;
    for (at = 1; at <= count; ++at) {
      calls = 0;
      events.clear();
      auto result = t.coordinated(client);
      assert(events.size()==2 && events[0].find("event=retry")!=std::string::npos &&
             events[1].find("event=recovered")!=std::string::npos);
      assert(events[0].substr(0,events[0].find(" event=")) == events[1].substr(0,events[1].find(" event=")));
      assert(events[1].find("attempt=2")!=std::string::npos);
      if (failure == pi::HttpLoss::AwaitingReply) {
        assert(events[0].find("errno=104")!=std::string::npos && events[0].find("elapsed_ms=87")!=std::string::npos);
        identity_seen |= events[0].find("leg=identity")!=std::string::npos;
      }
      assert(result.status == 200 && result.etag == baseline.etag && result.body == baseline.body);
      assert(client.active() && calls == count + 1 && !t.mutations);
    }
  }
  assert(identity_seen);
  events.clear();
  // A real peer refusal with the same status must not cause a second GET.
  loss = pi::HttpLoss::None;
  calls = 0;
  at = 1;
  assert(client.request("config","GET").status != 200 && !client.active());
  assert(calls == 2 && !t.mutations); // one read plus logout
  assert(events.size()==2 && events[0].find("wire=503 peer=radio_response_unavailable")!=std::string::npos &&
         events[1].find("event=logout_confirmed")!=std::string::npos);
  events.clear();
  t.host.now += 1100;
  at = 0;
  assert(client.login(device, ap ? "consumer_ap" : "consumer_station", "test-password").status == 200);
  calls = 0;
  at = 1;
  repeat = true;
  loss = pi::HttpLoss::AwaitingReply;
  assert(client.request("management","GET").status != 200 && !client.active());
  assert(calls == 3 && !t.mutations); // two missing replies and a single logout
  assert(events.size()==3 && events[1].find("event=failed")!=std::string::npos &&
         events[1].find("attempt=2")!=std::string::npos && events[1].find("transport=receive_failed")!=std::string::npos);
  events.clear();
  repeat=false;
  at=0;
  t.host.now += 1100;
  assert(client.login(device, ap ? "consumer_ap" : "consumer_station", "test-password").status == 200);
  t.tamper=true;
  assert(client.request("config","GET").status != 200 && !client.active() && !t.mutations);
  assert(events.size()==2 && events[0].find("phase=authenticate_reply")!=std::string::npos);
  std::cout << "Managed configuration: recovered each of " << count
            << " transport interruptions before send and after dispatch without re-login or mutation\n";
}
void cases(bool ap) {
  Test t;
  if (ap) {
    t.authority = "192.168.4.1";
    t.origin = "http://192.168.4.1";
    t.interface = pico::network::ConsumerInterface::AccessPoint;
  }
  auto c = t.client();
  const auto carrier = ap ? "consumer_ap" : "consumer_station";
  assert(c->login(device, carrier, "test-password").status == 200);
  auto context = t.coordinated(*c);
  assert(context.status == 200);
  auto state = Json::parse(context.body);
  assert(state["config"]["wifi"]["password"].is_null());
  const auto original = *t.f.store.config();
  Json edit = {{"contract","Wsprry-Control/1"},{"schema", "pico-settings"},
               {"target", state["target"]},
               {"operation", "save"},
               {"config",
                {{"allow_non_amateur_frequency", true},
                 {"allow_unqualified_frequency", true}}}};
  auto saved = t.coordinated(*c, "POST", edit.dump(), context.etag);
  assert(saved.status == 200 && t.mutations == 1);
  assert(t.f.store.config()->password == original.password &&
         t.f.store.watermark() == 1791970000000000000ULL);
  assert(t.f.store.config()->callsign == original.callsign &&
         t.f.store.config()->pins == original.pins);
  const auto seq = t.f.store.config_sequence();
  assert(t.coordinated(*c, "POST", edit.dump(), context.etag).status == 412 &&
         t.f.store.config_sequence() == seq);
  edit["config"] = {{"wifi", {{"ssid", "other-network"}}}};
  auto fresh = t.coordinated(*c);
  assert(t.coordinated(*c, "POST", edit.dump(), fresh.etag).status == 409 &&
         t.mutations == 1);
  auto stranger = t.client();
  t.host.now += 1000;
  assert(stranger->login(device, carrier, "test-password").status == 200);
  for (unsigned i=0;i<3;++i) {
    assert(stranger->request("status","GET").status == 200);
    assert(c->request("status","GET").status == 200);
  }
  auto third=t.client(); t.host.now+=1000;
  assert(third->login(device,carrier,"test-password").status==200);
  auto fourth=t.client(); t.host.now+=1000;
  assert(fourth->login(device,carrier,"test-password").status==409);
  assert(third->request("status","GET").status==200);
  stranger->logout();
  assert(c->request("status","GET").status==200);
  assert(c->active());
  const auto prohibited_exchanges=t.exchanges;
  assert(c->request("jobs", "POST", R"({"contract":"Wsprry-Control/1"})", "\"r1\"").status == 404 && t.mutations == 1);
  assert(t.exchanges==prohibited_exchanges);
  t.origin = "http://foreign.local";
  assert(c->request("config", "GET").status != 200 && !c->active());
  assert(t.mutations == 1);
}
void session_policy_cases() {
  for (const bool ap : {false, true}) for (const bool shorter : {false, true}) {
    Test t;
    if (ap) {
      t.authority = "192.168.4.1";
      t.origin = "http://192.168.4.1";
      t.interface = pico::network::ConsumerInterface::AccessPoint;
    }
    const std::string carrier = ap ? "consumer_ap" : "consumer_station";
    if (shorter) for (auto &crypto : t.crypto) crypto.management_edit=[](Json &body) {
      body["limits"]["idle_ms"]=300000;body["limits"]["absolute_ms"]=900000;
    };
    auto c = t.client();
    assert(c->login(device, carrier, "test-password").status == 200);
    const auto started = t.host.now;
    const std::uint64_t idle = shorter ? 300000 : 1800000,
                        absolute = shorter ? 900000 : 28800000;
    t.host.now = started + idle - 1;
    assert(c->active());
    assert(c->request("status", "GET").status == 200);
    // Authenticated status renewed idle time; public identity does not renew
    // it.
    t.host.now += idle - 1;
    assert(c->active());
    assert(t.send("/api/consumer/v1/identity", "GET", {}, "application/json")
               .status == 200);
    ++t.host.now;
    const auto calls = t.exchanges;
    assert(c->request("status", "GET").status == 401 && t.exchanges == calls);
    ++t.host.now;
    assert(c->login(device, carrier, "test-password").status == 200);
    const auto fresh = t.host.now;
    for (std::uint64_t elapsed = idle / 2; elapsed < absolute;
         elapsed += idle / 2) {
      t.host.now = fresh + elapsed;
      assert(c->request("status", "GET").status == 200);
    }
    t.host.now = fresh + absolute - 1;
    assert(c->active());
    ++t.host.now;
    const auto absolute_calls = t.exchanges;
    assert(!c->active());
    assert(c->request("status", "GET").status == 401 &&
           t.exchanges == absolute_calls);
    ++t.host.now;
    assert(c->login(device, carrier, "test-password").status == 200);
    --t.host.now;
    assert(!c->active());
    assert(t.mutations == 0);
  }
  // Historical peers refuse at negotiation; they cannot regain mutation authority.
  for (const auto old : {1U,2U,3U,4U,5U}) {
    Test t;for (auto &crypto:t.crypto) crypto.version=old;
    auto c=t.client();assert(c->login(device,"consumer_station","test-password").status==409);
    assert(!c->active() && t.mutations==0);
  }
  // Even authentic encrypted discovery cannot extend an unsupported policy.
  for (unsigned fault = 0; fault < 8; ++fault) {
    Test t;
    for (auto &crypto : t.crypto) crypto.management_edit = [fault](Json &body) {
      if (fault == 0) body["schema"] = "unknown-management";
      if (fault == 1) body["limits"]["idle_ms"] = 1800000.0;
      if (fault == 2) body["limits"]["absolute_ms"] = 86400001;
      if (fault == 3) body["target"]["boot_id"] = std::string(32, 'b');
      if (fault == 4) body["contract"] = "Wsprry-Control/2";
      if (fault == 5) body["selected"] = "usb_physical";
      if (fault == 6) body["profile_generation"] = 1;
      if (fault == 7) body["limits"]["future"] = true;
    };
    auto c = t.client();
    const auto result = c->login(device, "consumer_station", "test-password");
    assert(result.status == 409 && !c->active());
    assert(Json::parse(result.body)["error"]["code"] == "unsupported_management_contract");
    assert(t.mutations == 0);
  }
  std::cout << "Native authenticated bounded policy selection: short "
               "and default boundaries plus historical-peer refusal passed\n";
}
void recovery_cases() {
  Test t; auto a=t.client(),b=t.client(),c=t.client();
  for (auto* client : {a.get(),b.get(),c.get()}) {
    assert(client->login(device,"consumer_station","test-password").status==200);t.host.now+=1000;
  }
  const auto selected=a->lost_session();
  const Json scope={{"target_selector",selected.at("selector")},{"device_id",device},
      {"boot_id",selected.at("boot_id")},{"generation",selected.at("generation")}};
  assert(a->recovery(device,"consumer_station",t.authority).status==200);
  auto fourth=t.client();assert(fourth->login(device,"consumer_station","test-password").status==409);
  assert(b->retire(device,"consumer_station",t.authority,"wrong-password",scope).status!=200);
  for (auto* client : {a.get(),b.get(),c.get()}) assert(client->request("status","GET").status==200);
  t.host.now+=1000;
  assert(b->retire(device,"consumer_station",t.authority,"test-password",scope).status==200);
  assert(a->request("status","GET").status!=200);assert(!a->active());
  for (auto* client : {b.get(),c.get()}) assert(client->request("config","GET").status==200);
  t.host.now+=1000;assert(a->login(device,"consumer_station","test-password").status==200);
  assert(b->retire(device,"consumer_station",t.authority,"test-password",scope).status==200);
  assert(a->request("status","GET").status==200);
  auto stale=scope;stale["boot_id"]=std::string(32,'f');t.host.now+=1000;
  assert(b->retire(device,"consumer_station",t.authority,"test-password",stale).status==409);
  assert(t.mutations==0);
}

// Current closed configuration resources retain independent standalone WSPR
// dial selection for current merge updates, without snapshot producers.
struct HostnamePlatform : pico::provisioning::ConsumerClaimCommitPlatform {
  bool safe_to_commit() override { return true; }
  std::uint64_t monotonic_now_ms() override { return 1000; }
  bool station_ready(std::string_view) override { return true; }
  std::optional<std::uint64_t> trusted_utc_now() override { return {}; }
  std::string_view local_hostname() override {
    return "wsprrypico-0a60df.local";
  }
  bool valid_owner_point(std::string_view) override { return false; }
  bool generate_tls(std::string_view, std::string_view, std::uint64_t,
                    pico::provisioning::ConsumerTls &) override {
    return false;
  }
  bool valid_tls(const pico::provisioning::ConsumerTls &, std::string_view,
                 std::uint64_t) override {
    return false;
  }
};

void hostname_progress_preservation_cases() {
  for (const bool ap : {false, true}) {
    Test t;
    auto &progress = t.progress;
    const auto fields =
        pico::execution::json::parse(R"({"callsign":"BB1BB","locator":null})");
    assert(progress.save(*fields, std::string(64, 'a')));
    const auto saved_draft = progress.fields();
    const auto saved_sequence = progress.sequence();
    HostnamePlatform platform;
    const auto active = t.runtime.consumer_profile()->tls.hostname;
    pico::provisioning::HostnameSettings settings(
        t.profiles, t.runtime, platform, device, active, active);
    t.f.api.hostname_settings(settings);
    if (ap) {
      t.authority = "192.168.4.1";
      t.origin = "http://192.168.4.1";
      t.interface = pico::network::ConsumerInterface::AccessPoint;
    }
    auto c = t.client();
    const auto carrier = ap ? "consumer_ap" : "consumer_station";
    assert(c->login(device, carrier, "test-password").status == 200);
    const auto exchanges_before = t.exchanges;
    const auto unsupported = pi::pico_resource_request(
        [&](auto p, auto m, auto b, auto e) { return c->request(p, m, b, e); },
        c->device(), c->boot(), "hostname", "PUT", "{}", "", carrier,
        c->generation());
    assert(unsupported.status == 404 && t.exchanges == exchanges_before);
    // The Pico browser owns hostname changes; the Pi management role cannot
    // access them even though the Pico's complete route catalog advertises them.
    assert(c->request("hostname","GET",{},{}).status==404);
    const auto profile_sequence=t.profiles.sequence();
    assert(c->request("hostname", "PUT", Json{{"contract","Wsprry-Control/1"},{"schema","hostname"},{"target",{{"scope","member"},{"device_id",device},{"boot_id",c->boot()}}},{"hostname","pico-safe.local"}}.dump(), "\"r1\"").status == 404);
    assert(t.exchanges==exchanges_before);
    assert(t.profiles.sequence()==profile_sequence && t.runtime.consumer_profile()->tls.hostname==active);
    assert(progress.fields()==saved_draft && progress.sequence()==saved_sequence);
    // Hostname belongs to the Pico profile. Rename through its production
    // coordinator; authenticated HTTP saves are covered by hostname_sessions.
    assert(settings.save(std::string{"pico-a.local"}).empty());
    assert(Json::parse(settings.readback(c->boot()))["pending_restart"] ==
           true);
    assert(t.runtime.consumer_profile()->tls.hostname == "pico-a.local");
    t.f.api.management_availability({pico::network::ManagementProfile::Consumer,
                                     t.profiles.sequence(), true, false, false,
                                     true, true});
    assert(t.coordinated(*c).status !=
           200); // Old generation cannot keep its session.
    t.host.now += 1000;
    c = t.client();
    assert(c->login(device, carrier, "test-password").status == 200);
    auto config = t.coordinated(*c);
    assert(config.status == 200);
    // The production Pi configuration coordinator must preserve both
    // independent stores.
    const auto value = Json::parse(config.body);
    const Json edit = {{"contract","Wsprry-Control/1"},{"schema", "pico-settings"},
                       {"target", value["target"]},
                       {"operation", "save"},
                       {"config", {{"allow_non_amateur_frequency", true}}}};
    assert(t.coordinated(*c, "POST", edit.dump(), config.etag).status == 200);
    assert(t.runtime.consumer_profile()->tls.hostname == "pico-a.local");
    assert(t.f.store.watermark() == 1791970000000000000ULL);
    assert(progress.fields() == saved_draft &&
           progress.sequence() == saved_sequence);
    assert(t.f.store.config()->callsign != "BB1BB");
    assert(c->request("progress", "GET", {}, {}).status == 200);
    std::cout << carrier
              << " Pi relogin/read/save retains Pico-owned hostname and "
                 "incomplete saved progress"
              << std::endl;
  }
}

void configuration_write_preservation_cases() {
  for (const bool ap : {false, true}) {
    const std::string mode="merge";
    Test t;
    if (ap) {
      t.authority = "192.168.4.1"; t.origin = "http://192.168.4.1";
      t.interface = pico::network::ConsumerInterface::AccessPoint;
    }
    auto initial = *t.f.store.config();
    initial.wspr_dial_frequency_hz = 3568737;
    initial.allow_unqualified_frequency = initial.allow_non_amateur_frequency = true;
    assert(t.f.store.save(initial));
    const auto watermark = t.f.store.watermark();
    auto c = t.client();
    assert(c->login(device, ap ? "consumer_ap" : "consumer_station", "test-password").status == 200);
    const auto read = c->request("config", "GET");
    if (read.status != 200) std::cerr << "Configuration read: " << read.status << " " << read.body << std::endl;
    assert(read.status == 200);
    const auto closed = Json::parse(read.body).at("config");
    assert(!closed.contains("wspr_dial_frequency_hz") && closed["wifi"]["password"].is_null());
    Json candidate{{"expires_utc_s", 1900000000}};
    const auto payload = [&](const Json &value) -> Json {
      return Json{{"contract","Wsprry-Control/1"},{"schema", "config-update"},
        {"target", {{"scope", "member"}, {"device_id", c->device()}, {"boot_id", c->boot()}}},
        {"mode", mode}, {"config", value}};
    };
    const std::string resource = "config/update";
    const std::string method = "POST";
    auto wrong = payload(candidate); wrong["target"]["device_id"] = std::string(32, 'b');
    assert(c->request(resource, method, wrong.dump(), read.etag).status == 409);
    assert(*t.f.store.config() == initial && t.f.store.watermark() == watermark);
    assert(c->request("config","PUT",payload(candidate).dump(),read.etag).status==404);
    auto unsupported=payload(candidate);unsupported["mode"]="replace";
    assert(c->request(resource,method,unsupported.dump(),read.etag).status==400);
    assert(*t.f.store.config()==initial && t.f.store.watermark()==watermark);
    const auto saved = c->request(resource, method, payload(candidate).dump(), read.etag);
    if (saved.status != 200) std::cerr << "Configuration " << mode << ": " << saved.status << " " << saved.body << std::endl;
    assert(saved.status == 200);
    auto expected = initial; expected.expires_utc_s = 1900000000;
    assert(*t.f.store.config() == expected && t.f.store.watermark() == watermark);
    assert(c->request(resource, method, payload(candidate).dump(), read.etag).status == 412);
    const auto fresh = c->request("config", "GET"); assert(fresh.status == 200);
    candidate["expires_utc_s"] = 1900000010;
    t.f.flash.fail = true;
    assert(c->request(resource, method, payload(candidate).dump(), fresh.etag).status == 503);
    assert(*t.f.store.config() == expected && t.f.store.watermark() == watermark);
  }
  std::cout << "Current merge updates preserve independent WSPR dial and unrelated settings; target, revision and atomic-save checks passed\n";
}

void live_station_application_cases() {
  for (const bool ap : {false, true}) {
    Test t;
    if (ap) {
      t.authority = "192.168.4.1";
      t.origin = "http://192.168.4.1";
      t.interface = pico::network::ConsumerInterface::AccessPoint;
    }
    const std::string carrier = ap ? "consumer_ap" : "consumer_station";
    auto a = t.client(), b = t.client();
    assert(a->login(device, carrier, "test-password").status == 200);
    t.host.now += 1000;
    assert(b->login(device, carrier, "test-password").status == 200);
    const auto old = a->request("config", "GET");
    const auto before = *t.f.store.config();
    const auto watermark = t.f.store.watermark();
    const Json target = {
        {"scope", "member"}, {"device_id", device}, {"boot_id", a->boot()}};
    const Json patch = {{"contract", "Wsprry-Control/1"},
                        {"schema", "config-update"},
                        {"target", target},
                        {"mode", "merge"},
                        {"config", {{"station", {{"power_dbm", 0}}}}}};
    t.host.now += 1'799'900;
    assert(a->request("status", "GET").status == 200);
    t.before_identity = [&] {
      t.host.now +=
          200; // Cross the old idle deadline after the authenticated reply.
      assert(
          a->request("config/update", "POST", patch.dump(), old.etag).status ==
          200);
    };
    assert(b->request("management", "GET").status == 200);
    assert(!t.before_identity); // Policy/identity race retained the original
                                // session.
    assert(a->active() && b->active());
    assert(b->request("config/update", "POST", patch.dump(), old.etag).status ==
           412);
    assert(t.f.store.config()->power_dbm == 0 &&
           t.f.store.watermark() == watermark);
    auto expected = before;
    expected.power_dbm = 0;
    assert(*t.f.store.config() == expected);
    const auto exchange = [&](auto p, auto m, auto body, auto revision) {
      return b->request(p, m, body, revision);
    };
    const auto context = pi::pico_resource_request(
        exchange, b->device(), b->boot(), "application", "GET", {}, {}, carrier,
        b->generation());
    assert(context.status == 200);
    assert(Json::parse(context.body)["profile_owned_station"] == false);
    assert(b->generation() == std::to_string(t.profiles.sequence()));
    t.host.now += 61'000;
    assert(a->request("status", "GET").status == 200 &&
           b->request("status", "GET").status == 200);
    a->logout();
    b->logout();
  }
  std::cout << "Live station application retains native consumer sessions and "
               "strict current policy on LAN/AP\n";
}

void alias_fixed_vector(const Json &vector) {
  // The fixed grant enters the production native login path. Losing its finish
  // reply leaves only the public alias, whose expected bytes are independently
  // fixed by Consumer-Recovery/1's selector vector.
  const Json identity={{"version",1},{"device_id",vector.at("device_id")},
      {"boot_id",vector.at("boot_id")},{"generation",vector.at("generation")},
      {"authentication","saved_wifi_passphrase"}};
  const Json grant={{"version",1},{"device_id",vector.at("device_id")},
      {"boot_id",vector.at("boot_id")},{"generation",vector.at("generation")},
      {"session_id",vector.at("session_id")},{"public_key",vector.at("pico_public_key")},
      {"challenge",vector.at("challenge")},{"login_ms",30000}};
  unsigned finishes=0;
  pi::ConsumerRadioClient client([&](auto path,auto method,auto,auto) {
    if (path=="/api/consumer/v1/identity") {
      assert(method=="GET");return pi::PicoHttpResponse{200,identity.dump(),{},"application/json"};
    }
    if (path=="/api/consumer/v1/start") {
      assert(method=="POST");return pi::PicoHttpResponse{200,grant.dump(),{},"application/json"};
    }
    assert(path=="/api/consumer/v1/finish" && method=="POST");++finishes;
    return pi::PicoHttpResponse{503,"",{}};
  },[]{return 1000;});
  assert(client.login(vector.at("device_id"),"consumer_station",vector.at("password").get<std::string>()).status==401);
  assert(finishes==1 && !client.active());
  assert(client.lost_session().at("selector")=="e1adf81f3688e1b7fcc7f1bb034c63ea");
  assert(!client.lost_session().contains("session_id"));
}

void retirement_job_authority_cases() {
  for (unsigned phase=0;phase<5;++phase) {
    Test t;auto victim=t.client(),peer=t.client();
    assert(victim->login(device,"consumer_station","test-password").status==200);
    t.host.now+=1000;assert(peer->login(device,"consumer_station","test-password").status==200);
    unsigned sequence=0;
    const auto invoke=[&](const std::string &operation,pico::execution::RequestBody body) {
      pico::execution::Request request;request.principal="fixture-owner";request.session_id=std::string(32,'b');
      request.request_id=std::string(31,'0')+std::to_string(++sequence);request.operation=operation;
      request.body=std::move(body);request.payload_digest[0]=sequence;return t.f.service.handle(request);
    };
    assert(invoke("HELLO",pico::execution::HelloBody{{pico::execution::session_version}}).ok);
    assert(invoke("CLAIM",pico::execution::ClaimBody{std::string(32,'b'),60000}).ok);
    pico::execution::Job job{std::string(32,'c'),"rf-events/1","tone",1'000'000'000,{},false};
    assert(job.events.push_back({0,job.total_duration_ns,true,7'040'000'000'000'000ULL}));
    assert(invoke("LOAD",std::move(job)).ok);
    if (phase>=1) assert(invoke("ARM",pico::execution::ArmBody{std::string(32,'c'),t.f.clock.snapshot().utc_now_ns+3'000'000'000,1000}).ok);
    if (phase>=2) {
      t.f.clock.now+=3'000'000'000;t.f.service.poll();
      assert(t.f.service.status().state==pico::execution::State::Running);
    }
    if (phase==3) {t.f.engine.failure_report=true;t.f.service.poll();}
    if (phase==4) {
      t.f.engine.can_disable=false;t.f.engine.reported_active=true;
      assert(!invoke("ABORT",pico::execution::AbortBody{std::string(32,'c')}).ok);
    }
    const auto before=t.f.service.status();
    const std::array expected{pico::execution::State::Loaded,pico::execution::State::Armed,pico::execution::State::Running,pico::execution::State::Failed,pico::execution::State::Failed};
    assert(before.state==expected[phase] && before.owner_id==std::string(32,'b') && before.job_id==std::string(32,'c'));
    if (phase>=3) assert(before.terminal_records.front().error==(phase==3 ? pico::execution::ErrorCode::DeviceFault : pico::execution::ErrorCode::OutputStateUnknown));
    const auto flash=t.f.flash.bytes,profile=t.media.data;
    const auto scheduler=t.f.scheduler.status();const auto watermark=t.f.store.watermark();
    const auto disables=t.f.engine.disables,prepares=t.f.engine.prepares;
    const bool inhibit=t.f.service.output_inhibited();
    const auto retained=victim->lost_session();
    const Json scope={{"target_selector",retained.at("selector")},{"device_id",device},
        {"boot_id",retained.at("boot_id")},{"generation",retained.at("generation")}};
    assert(peer->retire(device,"consumer_station",t.authority,"wrong-password",scope).status!=200);
    assert(victim->request("status","GET").status==200 && peer->request("status","GET").status==200);
    t.host.now+=1000;
    assert(peer->retire(device,"consumer_station",t.authority,"test-password",scope).status==200);
    assert(victim->request("status","GET").status!=200 && peer->request("status","GET").status==200);
    assert(t.f.service.status()==before && t.f.flash.bytes==flash && t.media.data==profile);
    assert(t.f.scheduler.status()==scheduler && t.f.store.watermark()==watermark && t.f.service.output_inhibited()==inhibit);
    assert(t.f.engine.disables==disables && t.f.engine.prepares==prepares && t.mutations==0);
  }
}


void local_retirement_refusal_cases() {
  Test t;auto native=t.client(),peer=t.client();
  assert(native->login(device,"consumer_station","test-password").status==200);
  t.host.now+=1000;assert(peer->login(device,"consumer_station","test-password").status==200);
  const auto retained=native->lost_session();
  const Json scope={{"target_selector",retained.at("selector")},{"device_id",device},
      {"boot_id",retained.at("boot_id")},{"generation",retained.at("generation")}};
  const auto starts=t.handler_calls["/api/consumer/v1/recovery/start"],finishes=t.handler_calls["/api/consumer/v1/recovery/finish"];
  assert(native->retire(device,"consumer_station",t.authority,"short",scope).status!=200);
  auto malformed=scope;malformed.erase("generation");
  assert(native->retire(device,"consumer_station",t.authority,"test-password",malformed).status!=200);
  assert(native->active() && native->lost_session()==retained && native->request("status","GET").status==200);
  assert(t.handler_calls["/api/consumer/v1/recovery/start"]==starts && t.handler_calls["/api/consumer/v1/recovery/finish"]==finishes);
  t.random.fail=true;
  assert(native->retire(device,"consumer_station",t.authority,"test-password",scope).status!=200);
  t.random.fail=false;
  assert(native->active() && native->request("status","GET").status==200 && peer->request("status","GET").status==200);
  assert(t.handler_calls["/api/consumer/v1/recovery/start"]==starts+1 && t.handler_calls["/api/consumer/v1/recovery/finish"]==finishes);
  assert(t.mutations==0);
}

// Test-only outer request adapter. The clients, AEAD, strict resource adapters,
// and Pico handlers are production code; no execution runtime is constructed.
struct NativeManagementFixture {
  Test &test;
  std::unique_ptr<pi::ConsumerRadioClient> client;
  std::string carrier,selection{pi::device_random_identity()};
  explicit NativeManagementFixture(Test &value):test(value){}
  Json state() const {return {{"carrier",carrier},{"host",test.authority},{"selection_id",selection},
      {"connected",client&&client->active()},{"session",client?client->lost_session():Json(nullptr)}};}
  pi::PicoHttpResponse request(const std::string &resource,const std::string &method,
      const std::string &body={},const std::string &revision={},const std::string &expected={}) {
    const auto refused=[](unsigned status,const char *code){return pi::PicoHttpResponse{status,Json{{"error",{{"code",code}}}}.dump(),{}};};
    if(!expected.empty()&&expected!=selection)return refused(409,"connection_changed");
    if(resource=="member/management") {
      if(method=="GET")return {200,state().dump(),{}};
      const auto input=pi::strict_browser_json(body);const auto action=input.value("action","");
      if(action=="disconnect"){if(client)client->logout();client.reset();selection=pi::device_random_identity();return {200,"{}",{}};}
      if(action=="connect") {
        if(input.size()!=4||!input.contains("password")||!input["password"].is_string())return refused(400,"invalid_management_selection");
        if(client&&client->active())return refused(409,"management_session_already_selected");
        if(input.value("host","")!=test.authority)return refused(400,"invalid_consumer_endpoint");
        carrier=input.value("carrier","");client=test.client();
        const auto reply=client->login(device,carrier,input["password"].get_ref<const std::string&>());selection=pi::device_random_identity();return reply;
      }
      if(action!="inspect_logins"&&action!="retire_login")return refused(400,"invalid_management_selection");
      if(input.value("host","")!=test.authority)return refused(400,"invalid_consumer_endpoint");
      const bool retiring=action=="retire_login";
      if(retiring&&input.value("selection_id","")!=selection)return refused(409,"connection_changed");
      const auto scope=input.value("scope",Json(nullptr));
      pi::ConsumerRadioClient proof([&](auto path,auto verb,auto payload,auto media){
        if(retiring&&path=="/api/consumer/v1/recovery/finish"&&client&&scope.is_object()) {
          const auto &saved=client->lost_session();
          if(saved.is_object()&&saved.value("selector",Json(nullptr))==scope.value("target_selector",Json(nullptr))&&
              saved.value("boot_id",Json(nullptr))==scope.value("boot_id",Json(nullptr)))client->clear();
        }
        return test.send(path,verb,payload,media);
      },[&]{return test.host.now;});
      auto result=retiring?proof.retire(device,input.value("carrier",""),test.authority,input.value("password",""),scope):
          proof.recovery(device,input.value("carrier",""),test.authority);
      if(result.status==200){if(retiring)selection=pi::device_random_identity();auto value=Json::parse(result.body);value["selection_id"]=selection;result.body=value.dump();}
      return result;
    }
    if(!client||!client->active())return refused(401,"consumer_login_required");
    if(resource.starts_with("member/")) {
      const auto name=resource.substr(7);
      const pi::PicoManagementExchange exchange=[&](auto p,auto m,auto b,auto e){return client->request(p,m,b,e);};
      if(name.starts_with("udp-logging"))return pi::pico_udp_logging_request(exchange,client->device(),client->boot(),name,method,body,revision);
      if(name=="configuration")return pi::pico_configuration_request(exchange,client->device(),client->boot(),method,body,revision,carrier,client->generation());
      if(name=="progress"||name=="progress/update"||name=="progress/apply")return pi::pico_progress_request(exchange,client->device(),client->boot(),name,method,body,revision,carrier,client->generation());
      return pi::pico_resource_request(exchange,client->device(),client->boot(),name,method,body,revision,carrier,client->generation());
    }
    return client->request(resource,method,body,revision);
  }
};
void runtime_recovery_continuity_cases() {
  for (bool after_effect : {false,true}) {
    Test t;
    NativeManagementFixture owner(t);
    const auto management=[&](const Json &body) {return owner.request("member/management","POST",body.dump(),"");};
    const auto state=[&] {return owner.state();};
    const Json connect={{"action","connect"},{"carrier","consumer_station"},{"host",t.authority},{"password","test-password"}};
    // The native result reached its handler but the browser need not observe it.
    assert(management(connect).status==200);
    const auto native=state();assert(native.at("connected")==true && native.at("session").contains("selector"));

    Json local_self={{"action","retire_login"},{"carrier","consumer_station"},{"host",t.authority},{"password","short"},
        {"selection_id",native.at("selection_id")},{"scope",{{"target_selector",native.at("session").at("selector")},
        {"device_id",device},{"boot_id",native.at("session").at("boot_id")},{"generation",native.at("session").at("generation")}}}};
    const auto proof_starts=t.handler_calls["/api/consumer/v1/recovery/start"],proof_finishes=t.handler_calls["/api/consumer/v1/recovery/finish"];
    assert(management(local_self).status!=200);
    local_self["password"]="test-password";local_self["scope"].erase("generation");
    assert(management(local_self).status!=200);
    assert(state().at("connected")==true && state().at("session")==native.at("session"));
    assert(t.handler_calls["/api/consumer/v1/recovery/start"]==proof_starts && t.handler_calls["/api/consumer/v1/recovery/finish"]==proof_finishes);
    local_self["scope"]["generation"]=native.at("session").at("generation");t.random.fail=true;
    assert(management(local_self).status!=200);t.random.fail=false;
    assert(state().at("connected")==true && owner.request("member/configuration","GET","","").status==200);
    assert(t.handler_calls["/api/consumer/v1/recovery/start"]==proof_starts+1 && t.handler_calls["/api/consumer/v1/recovery/finish"]==proof_finishes);
    t.host.now+=1000;

    const auto starts=t.handler_calls["/api/consumer/v1/start"];
    assert(state().at("session")==native.at("session") && t.handler_calls["/api/consumer/v1/start"]==starts);
    auto victim=t.client(),healthy=t.client();
    t.host.now+=1000;assert(victim->login(device,"consumer_station","test-password").status==200);
    t.host.now+=1000;assert(healthy->login(device,"consumer_station","test-password").status==200);
    const Json inspect={{"action","inspect_logins"},{"carrier","consumer_station"},{"host",t.authority}};
    auto inspected=Json::parse(management(inspect).body);assert(inspected.at("sessions").size()==3);
    const auto scope_for=[&](const Json &retained) {
      return Json{{"target_selector",retained.at("selector")},{"device_id",device},
          {"boot_id",retained.at("boot_id")},{"generation",retained.at("generation")}};
    };
    Json retire={{"action","retire_login"},{"carrier","consumer_station"},{"host",t.authority},{"password","test-password"},
        {"selection_id",inspected.at("selection_id")},{"scope",scope_for(victim->lost_session())}};
    assert(management(retire).status==200);
    assert(state().at("connected")==true && state().at("session")==native.at("session"));
    assert(owner.request("member/configuration","GET","","").status==200);
    assert(victim->request("status","GET").status!=200 && healthy->request("status","GET").status==200);
    const auto calls=t.exchanges;
    assert(management(retire).status!=200 && t.exchanges==calls); // Old selection cannot dispatch.
    inspected=Json::parse(management(inspect).body);
    retire["selection_id"]=inspected.at("selection_id");retire["scope"]=scope_for(native.at("session"));
    t.host.now+=1000;
    const auto before_finish=t.handler_calls["/api/consumer/v1/recovery/finish"];
    const auto before_starts=t.handler_calls["/api/consumer/v1/start"];
    t.drop_recovery_finish=after_effect;t.drop_before_recovery_finish=!after_effect;
    assert(management(retire).status!=200);
    assert(state().at("connected")==false && state().at("session")==native.at("session"));
    assert(t.handler_calls["/api/consumer/v1/recovery/finish"]==before_finish+(after_effect ? 1U : 0U));
    assert(t.handler_calls["/api/consumer/v1/start"]==before_starts);
    assert(healthy->request("status","GET").status==200);
    const auto list=Json::parse(healthy->recovery(device,"consumer_station",t.authority).body);
    const bool occupied=std::any_of(list.at("sessions").begin(),list.at("sessions").end(),[&](const Json &entry){return entry.at("selector")==native.at("session").at("selector");});
    assert(occupied==!after_effect);
    // Only the dedicated five-second proof is expired; ordinary sessions stay live.
    t.host.now+=5000;assert(management(retire).status==200);
    assert(state().at("connected")==false && healthy->request("status","GET").status==200);
    assert(t.mutations==0);
  }
}

void runtime_recovery_admission_cases() {
  Test t;NativeManagementFixture owner(t);
  assert(owner.request("member/management","POST",Json{{"action","connect"},{"carrier","consumer_station"},
      {"host",t.authority},{"password","test-password"}}.dump()).status==200);
  const std::string session(32,'d');
  assert(network_test::internal_command(t.f.service,"HELLO",pico::execution::HelloBody{{pico::execution::session_version}},"native-fixture",session).ok);
  assert(network_test::internal_command(t.f.service,"CLAIM",pico::execution::ClaimBody{session,60000},"native-fixture",session).ok);
  const auto before=t.f.service.status();
  const auto list=owner.request("member/management","POST",Json{{"action","inspect_logins"},{"carrier","consumer_station"},{"host",t.authority}}.dump());
  assert(list.status==200); // Login recovery is independent of native output ownership.
  assert(owner.request("member/application","GET").status==200);
  const auto after=t.f.service.status();
  assert(before.owner_id==after.owner_id&&before.state==after.state&&before.output_active==after.output_active);
  assert(t.mutations==0);
}

void gray_line_cases() {
  Test t;auto c=t.client();assert(c->login(device,"consumer_station","test-password").status==200);
  const auto invoke=[&](const std::string& method,const std::string& body={},const std::string& revision={}) {
    pi::PicoHttpResponse result;
    assert(with_management([&]{result=pi::pico_resource_request(
      [&](auto p,auto m,auto b,auto e){return c->request(p,m,b,e);},
      c->device(),c->boot(),"gray-line",method,body,revision,"consumer_station",c->generation());},true));
    return result;
  };
  const auto before=invoke("GET");assert(before.status==200);
  const auto original=Json::parse(before.body);auto settings=original.at("saved");
  settings["morning"]["enabled"]=true;settings["morning"]["wspr_dial_frequency_hz"]=7038600;
  Json edit={{"contract","Wsprry-Control/1"},{"schema","gray-line"},{"target",original.at("target")},{"settings",settings}};
  assert(invoke("PUT","{",before.etag).status==400);
  for(unsigned fault=0;fault<9;++fault) {
    auto bad=edit;
    if(fault==0)bad["target"]["boot_id"]=std::string(32,'f');
    if(fault==1)bad["settings"]["morning"]["upper_mdeg"]=-6000;
    if(fault==2)bad["settings"]["evening"]["extra"]=1;
    if(fault==3)bad["contract"]="Wsprry-Control/0";
    if(fault==4)bad["settings"]["morning"]["message_frequency_nhz"]="18446744073709551616";
    if(fault==5)bad["schema"]="gray-line/0";
    if(fault==6)bad["settings"]=Json::array();
    if(fault==7)bad["settings"]["morning"]["wspr_dial_frequency_hz"]=1234567;
    if(fault==8)bad["settings"]["evening"]["message_frequency_nhz"]="1";
    assert(invoke("PUT",bad.dump(),before.etag).status>=400);
    const auto unchanged=invoke("GET");assert(unchanged.etag==before.etag && Json::parse(unchanged.body).at("saved")==original.at("saved"));
  }
  for(unsigned fault=0;fault<3;++fault) {
    unsigned writes=0;pi::PicoHttpResponse refused;
    const auto hostile=[&](auto path,auto method,auto body,auto revision) {
      if(method!="GET")++writes;
      auto result=c->request(path,method,body,revision);
      if(path=="capabilities" && result.status==200) {
        auto value=Json::parse(result.body);
        if(fault==0)value.erase("gray_line");
        if(fault==1)value["gray_line"]["maximum"]=90001;
        if(fault==2)value["gray_line"]["schema"]="gray-line/0";
        result.body=value.dump();
      }
      return result;
    };
    assert(with_management([&]{refused=pi::pico_resource_request(hostile,c->device(),c->boot(),
      "gray-line","PUT",edit.dump(),before.etag,"consumer_station",c->generation());},true));
    assert(refused.status==502U && writes==0);
  }
  const auto saved=invoke("PUT",edit.dump(),before.etag);assert(saved.status==200 && saved.etag!=before.etag);
  assert(Json::parse(saved.body).at("saved")==settings);
  assert(invoke("PUT",edit.dump(),before.etag).status==412);
}

void resource_admission_cases() {
  for (unsigned phase=0;phase<5;++phase) {
    Test t; auto c=t.client(); assert(c->login(device,"consumer_station","test-password").status==200);
    const auto request=[&](const std::string &method,const std::string &body={},const std::string &revision={}) {
      pi::PicoHttpResponse result;
      assert(with_management([&]{result=pi::pico_resource_request([&](auto p,auto m,auto b,auto e){return c->request(p,m,b,e);},
        c->device(),c->boot(),method=="GET" ? "application" : "hardware",method,body,revision,"consumer_station",c->generation());},true));
      return result;
    };
    const auto loaded=request("GET"); assert(loaded.status==200);
    const auto app=Json::parse(loaded.body);
    const Json edit={{"contract","Wsprry-Control/1"},{"schema","hardware"},{"target",app["target"]},{"pins",app["application"]["hardware"]["saved"]}};
    unsigned sequence=0;
    const auto invoke=[&](std::string operation,pico::execution::RequestBody body) {
      pico::execution::Request r; r.principal="fixture-owner";r.session_id=std::string(32,'b');
      r.request_id=std::string(31,'0')+std::to_string(++sequence);r.operation=operation;r.body=std::move(body);r.payload_digest[0]=sequence;
      return t.f.service.handle(r);
    };
    assert(invoke("HELLO",pico::execution::HelloBody{{pico::execution::session_version}}).ok);
    assert(invoke("CLAIM",pico::execution::ClaimBody{std::string(32,'b'),60000}).ok);
    if (phase>=1) {
      pico::execution::Job job{std::string(32,'c'),"rf-events/1","tone",1'000'000'000,{},false};
      assert(job.events.push_back({0,job.total_duration_ns,true,7'040'000'000'000'000ULL}));
      assert(invoke("LOAD",std::move(job)).ok);
    }
    if (phase>=2) assert(invoke("ARM",pico::execution::ArmBody{std::string(32,'c'),t.f.clock.snapshot().utc_now_ns+3'000'000'000,1000}).ok);
    if (phase==3) {t.f.clock.now+=3'000'000'000;t.f.service.poll();assert(t.f.service.status().state==pico::execution::State::Running);}
    if (phase==4) {t.f.engine.can_disable=false;(void)invoke("ABORT",pico::execution::AbortBody{std::string(32,'c')});assert(t.f.service.status().state==pico::execution::State::Failed);}
    const auto bytes=t.f.flash.bytes;const auto status=t.f.service.status();
    const auto result=request("PUT",edit.dump(),loaded.etag);
    assert(result.status==409 && t.f.flash.bytes==bytes && t.f.service.status()==status && t.mutations==0);
  }
}
void type23_profile_cases() {
  for (bool ap : {false,true}) for (const auto &call : {"AA0NT/P","<AA0NT>","PJ4/AA0NT","W1A/AA0NT","<W1A/AA0NT>","AA0NT/09"}) {
    const std::string grid=std::string(call)=="AA0NT/P" ? "EM18" : "EM18IG";
    Test t(true,call,grid);
    if (ap) { t.authority="192.168.4.1";t.origin="http://192.168.4.1";t.interface=pico::network::ConsumerInterface::AccessPoint; }
    const auto carrier=ap ? "consumer_ap" : "consumer_station";
    auto c=t.client();assert(c->login(device,carrier,"test-password").status==200);
    const auto state=t.coordinated(*c);assert(state.status==200);
    const auto saved=Json::parse(state.body);
    assert(saved["config"]["station"]["callsign"]==call && saved["config"]["station"]["locator"]==grid);
    const auto before=t.f.flash.bytes;const auto profile=t.profiles.sequence();
    pi::PicoHttpResponse resources;
    assert(with_management([&]{ resources=pi::pico_resource_request([&](auto p,auto m,auto b,auto e){return c->request(p,m,b,e);},
      c->device(),c->boot(),"application","GET",{}, {},carrier,c->generation());},true));
    assert(resources.status==200);
    const auto application=Json::parse(resources.body)["application"];
    assert(application["schema"]=="application" && application["station"]["station"]["callsign"]==call && application["wspr_plan"]["supported"]==true);
    assert(application["wspr_plan"]["frames"]==(grid.size()==4 || std::string(call).starts_with('<') ? 1 : 2));
    assert(t.f.flash.bytes==before && t.profiles.sequence()==profile && t.mutations==0);
    c->logout();
  }
  std::cout<<"Type 2/3 profile readback through native station/AP crypto and strict resource adapters passed\n";
}
void interactive(bool ap, bool configured, bool migrated, bool solar) {
  network_test::FixtureFlash<pico::standalone::flash_layout::signal_size> media;
  pico::standalone::SignalJournal journal(media);
  Test t(configured);
  if (migrated) {
    const auto baseline = t.f.store.config();
    t.f.store.signal_journal(journal);
    assert(t.f.store.load());
    t.runtime.use_signal_station();
    assert(t.f.store.config() && t.f.store.config()->callsign.empty());
    // Solar restoration exercises a configured station on the production journal layout.
    if (solar) assert(baseline && !baseline->enabled && t.f.store.apply_wspr(*baseline));
  }
  if (ap) { t.authority="192.168.4.1"; t.origin="http://192.168.4.1"; t.interface=pico::network::ConsumerInterface::AccessPoint; }
  NativeManagementFixture owner(t);
  pi::DeviceBrowserApi api([]{return Json{{"selected",false},{"ready",false}};},
      [&](auto r,auto m,auto b,auto e,auto selected){return owner.request(r,m,b,e,selected);});
  std::cout<<"READY consumer"<<std::endl;
  std::string line;
  while (std::getline(std::cin,line)) {
    const auto command=pi::strict_browser_json(line);
    // Test-only second transport client: genuine shipped browser packets share
    // this exact Pico manager with the production native runtime session.
    if (command.contains("consumer_packet")) {
      const auto packet=command["consumer_packet"];
      std::vector<std::uint8_t> bytes;
      const std::string encoded=packet.at("body_b64");
      assert(encoded.empty()||pico::network::bootstrap_unb64url(encoded,bytes,0,32768));
      const auto response=t.send(packet.at("path"),packet.at("method"),std::string(bytes.begin(),bytes.end()),packet.at("media"));
      const auto view=std::span(reinterpret_cast<const std::uint8_t*>(response.body.data()),response.body.size());
      std::cout<<Json{{"status",response.status},{"media",response.media_type},{"body_b64",pico::network::bootstrap_b64url(view)}}.dump()<<std::endl;
      continue;
    }
    if (command.contains("control")) {
      const auto control=command["control"];
      if (control=="drop_mutation_reply") t.drop_mutation=true;
      if (control=="expire") t.host.now+=pico::network::ConsumerRadioApi::idle_ms+1;
      if (control=="advance") t.host.now+=1001;
      if (control=="change_profile") {
        auto profile=*t.runtime.consumer_profile(); profile.request_sha256=std::string(64,'b');
        assert(t.profiles.select(pico::provisioning::ProfileSource::ConsumerProfile,pico::provisioning::serialize_consumer_profile(profile)));
        assert(t.runtime.load(t.profiles,device,pico::provisioning::BuildBundleState::Absent));
        t.f.api.management_availability({pico::network::ManagementProfile::Consumer,t.profiles.sequence(),true,false,false,true,true});
      }
      if (control=="fail_storage") t.f.flash.fail=true;
      if (control=="fail_disable") t.f.engine.can_disable=false;
      if (control=="stop") (void)t.f.scheduler.command("STOP");
      if (control=="dump") {
        pico::standalone::Store reload(t.f.flash);
        pico::standalone::SignalJournal cold(media);
        if (migrated) reload.signal_journal(cold);
        const bool healthy=reload.load();
        auto config=reload.config();
        if (config) config->password.clear();
        std::cout<<Json{{"healthy",healthy},{"config",config ? Json::parse(pico::standalone::serialize_config(*config)) : Json(nullptr)},
          {"generation",std::to_string(reload.config_sequence())},{"cursor",std::to_string(reload.watermark())},
          {"bytes_sha256",pico::network::bootstrap_hex(pico::execution::sha256(t.f.flash.bytes))},
          {"inhibit",t.f.service.output_inhibited()},{"pending_restart",t.f.scheduler.hardware_restart_required()},
          {"application_error",t.f.scheduler.hardware_application_failed()},{"scheduler",Json::parse(t.f.scheduler.status())},
          {"disables",t.f.engine.disables},{"prepares",t.f.engine.prepares},{"mutations",t.mutations}}.dump()<<std::endl;
      } else std::cout<<"{}"<<std::endl;
      continue;
    }
    const auto result=protected_browser_fixture(api,command);
    std::cout<<Json{{"status",result.status},{"body",pi::strict_browser_json(result.body)},{"etag",result.etag},
      {"mutations",t.mutations}}.dump()<<std::endl;
  }
}
void scheduler_frequency_interop(const char *path) {
  ResourceFixture f;
  auto config = *pico::standalone::parse_config(network_test::config);
  config.wspr_dial_frequency_hz = 3568600; // Deliberately unrelated to the remote jobs.
  config.manual_correction_ppb = 2500;
  assert(f.store.save(config));
  const auto saved = f.flash.bytes;
  const std::string native_session(32,'1');
  const auto command=[&](std::string op,pico::execution::RequestBody body={}){
    const auto result=network_test::internal_command(f.service,std::move(op),std::move(body),"scheduler-frequency-test",native_session);
    assert(result.ok);
  };
  command("HELLO",pico::execution::HelloBody{{pico::execution::session_version}});
  command("CLAIM",pico::execution::ClaimBody{native_session,30000});
  std::ifstream input(path);
  assert(input.is_open());
  std::string line;
  unsigned frame = 0;
  const std::array<std::uint64_t,4> zero{
      14097097802734375ULL,14097099267578125ULL,14097100732421875ULL,14097102197265625ULL};
  while (std::getline(input,line)) {
    assert(frame < 5);
    const auto wire = Json::parse(line);
    assert(wire.at("schema")=="native-plan-fixture/1");
    pico::execution::Job submitted;submitted.job_id=wire.at("job_id");submitted.mode=wire.at("mode");
    submitted.total_duration_ns=std::stoull(wire.at("total_duration_ns").get<std::string>());submitted.allow_frequency_adjustment=true;
    for(const auto &event:wire.at("events"))submitted.events.push_back({std::stoull(event.at("offset_ns").get<std::string>()),
        std::stoull(event.at("duration_ns").get<std::string>()),event.at("rf_on").get<bool>(),std::stoull(event.at("frequency_nhz").get<std::string>())});
    command("LOAD",std::move(submitted));
    assert(f.engine.accepted && f.engine.accepted->mode == "wspr");
    const auto &job = *f.engine.accepted;
    assert(f.engine.prepares == frame + 1 && job.job_id == wire.at("job_id").get<std::string>() &&
           job.events.size() == 162 && job.total_duration_ns == 110591999892ULL);
    const auto shift = frame < 2 ? 37000000000LL : frame == 2 ? -21000000000LL : 0LL;
    std::set<std::uint64_t> actual;
    for (std::size_t i = 0; i < job.events.size(); ++i) {
      const auto &event = job.events[i];
      const auto &sent = wire.at("events").at(i);
      assert(event.rf_on && event.frequency_nhz &&
             *event.frequency_nhz == std::stoull(sent.at("frequency_nhz").get<std::string>()) &&
             event.offset_ns == i * 682666666ULL && event.duration_ns == 682666666ULL);
      actual.insert(*event.frequency_nhz);
    }
    std::set<std::uint64_t> expected;
    for (auto tone : zero) expected.insert(static_cast<std::uint64_t>(static_cast<std::int64_t>(tone) + shift));
    assert(actual == expected);
    assert(f.flash.bytes == saved); // Neither the dial nor calibration is persisted again.
    command("ABORT",pico::execution::AbortBody{job.job_id});
    ++frame;
  }
  assert(frame == 5);
  command("RELEASE");

  // Compare to a real Pico standalone producer, rather than another helper call.
  FixtureEngine standalone_engine;
  network_test::Fixture standalone{0,device,&standalone_engine};
  config.wspr_dial_frequency_hz = 14095600;
  config.callsign = "AA0NT/12";
  config.locator = "EM18IG";
  config.power_dbm = 20;
  config.enabled = true;
  assert(standalone.store.save(config));
  pico::standalone::Scheduler scheduler{standalone.store,standalone.service};
  standalone.clock.now = 115000000000ULL; // Six seconds before the next UTC slot.
  scheduler.poll();
  assert(standalone_engine.accepted);
  std::set<std::uint64_t> standalone_grid;
  for (const auto &event : standalone_engine.accepted->events)
    if (event.rf_on) standalone_grid.insert(*event.frequency_nhz);
  assert(standalone_grid == std::set<std::uint64_t>(zero.begin(),zero.end()));
  std::cout << "Five scheduler-produced Pi WSPR slots passed Pico receiving handlers unchanged; "
               "+37/-21/zero grids and actual nonrandom Pico standalone grid agree\n";
}
} // namespace
// The independent public read surface does not alter the Pi's closed login,
// authenticated management, or carrier authority contracts.
static void public_read_cases() {
  for (const bool ap : {false, true}) {
    Test t;
    if (ap) {
      t.authority = "192.168.4.1";
      t.origin = "http://192.168.4.1";
      t.interface = pico::network::ConsumerInterface::AccessPoint;
    }
    const auto flash = t.f.flash.bytes;
    const auto sequence = t.f.store.config_sequence();
    const auto status = t.f.service.status();
    const auto discovery =
        t.send("/api/consumer/v1/read", "GET", {}, "application/json");
    assert(discovery.status == 200);
    const auto d = Json::parse(discovery.body);
    assert(d.size() == 5 && d.at("contract")=="Wsprry-Control/1" && d.at("schema") == "public-read" &&
           d.at("prefix") == "/api/consumer/v1/read/" && d.at("resources").is_array());
    std::set<std::string> reads;
    for (const auto &name:d.at("resources")) assert(name.is_string() && reads.insert(name.get<std::string>()).second);
    for (const auto required:{"config","application","hardware","progress","amplifier-timing","ntp-timeout"}) assert(reads.contains(required));
    for (const auto obsolete:{"config/4","application/2","hardware/3","progress/2","ntp-timeout/2"}) assert(!reads.contains(obsolete));
    assert(d.at("target").size() == 3 &&
           d.at("target").at("scope") == "member" &&
           d.at("target").at("device_id") == device &&
           d.at("target").at("boot_id") == t.f.service.status().boot_id);
    for (const auto &name :
         {"operations", "config", "station", "hardware", "progress"}) {
      const auto r = t.send(std::string("/api/consumer/v1/read/") + name, "GET",
                            {}, "application/json");
      assert(r.status == 200);
      if (std::string(name) == "config")
        assert(Json::parse(r.body)
                   .at("config")
                   .at("wifi")
                   .at("password")
                   .is_null());
      assert(r.body.find("test-password") == std::string::npos);
    }
    for (const auto &name : d.at("resources"))
      for (const auto &method : {"POST", "PUT", "DELETE"})
        assert(t.send("/api/consumer/v1/read/" + name.get<std::string>(),
                      method, "{}", "application/json")
                   .status == 405);
    for (const auto &name :
         {"jobs", "restart", "config/update", "progress/apply", "../jobs"})
      assert(t.send(std::string("/api/consumer/v1/read/") + name, "GET", {},
                    "application/json")
                 .status == 404);
    assert(
        t.send("/api/consumer/v1/read/config", "GET", "{}", "application/json")
            .status == 400);
    assert(t.f.flash.bytes == flash &&
           t.f.store.config_sequence() == sequence &&
           t.f.service.status() == status && t.mutations == 0 &&
           !t.radio.active(t.host.now));
    auto client = t.client();
    assert(client
               ->login(device, ap ? "consumer_ap" : "consumer_station",
                       "test-password")
               .status == 200);
    assert(t.coordinated(*client).status == 200);
  }
  std::cout << "Independent public read descriptor, redaction, no-write "
               "refusal and existing Pi carrier management passed\n";
}

int main(int argc, char **argv) {
  if (argc == 3 && std::string(argv[1]) == "--scheduler-frequency") {
    scheduler_frequency_interop(argv[2]);
    return 0;
  }
  if (argc == 3 && std::string(argv[1])=="--stdio") {
    const std::string mode(argv[2]);
    const bool solar = mode.ends_with("-solar");
    interactive(mode.starts_with("ap"), !mode.ends_with("-blank"), mode.ends_with("-migrated") || solar, solar);
    return 0;
  }
  assert(argc == 2);
  std::ifstream vector_file(argv[1]);
  Json vectors;
  vector_file >> vectors;
  public_read_cases();
  pi::consumer_radio_fixed_vectors(vectors);
  alias_fixed_vector(vectors);
  std::ifstream recovery_vector_file(std::filesystem::path(argv[1]).parent_path()/"Consumer-Recovery-v1-vectors.json");
  assert(recovery_vector_file.is_open());
  Json recovery_vectors;recovery_vector_file >> recovery_vectors;
  pi::consumer_radio_fixed_vectors(recovery_vectors);
  alias_fixed_vector(recovery_vectors);
  std::cout << "Consumer-Recovery/1 fixed AEAD/HKDF and native selector vectors passed\n";
  configuration_write_preservation_cases();
  live_station_application_cases();
  hostname_progress_preservation_cases();
  retirement_job_authority_cases();
  local_retirement_refusal_cases();
  runtime_recovery_continuity_cases();
  runtime_recovery_admission_cases();
  recovery_cases();
  session_policy_cases();
  managed_read_loss(false);
  managed_read_loss(true);
  cases(false);
  cases(true);
  gray_line_cases();
  resource_admission_cases();
  type23_profile_cases();
  {
    Test t;
    auto c = t.client();
    assert(c->login(device, "consumer_station", "wrong-password").status ==
               401 &&
           t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client();
    assert(c->login(std::string(32, 'b'), "consumer_station", "test-password")
                   .status == 401 &&
           t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client(true);
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    t.tamper = true;
    assert(c->request("config", "GET").status != 200 && !c->active() &&
           t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client();
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    t.replay = true;
    assert(c->request("config", "GET").status != 200 && !c->active() &&
           t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client();
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    t.host.now += 1800000;
    assert(c->request("config", "GET").status == 401 && t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client();
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    t.authority = "wsprrypico-0a60df.local";
    t.origin = "http://" + t.authority;
    assert(c->request("config", "GET").status != 200 && t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client();
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    t.interface = pico::network::ConsumerInterface::AccessPoint;
    assert(c->request("config", "GET").status != 200 && t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client(true);
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    auto context = t.coordinated(*c);
    auto state = Json::parse(context.body);
    Json edit = {{"contract","Wsprry-Control/1"},{"schema", "pico-settings"},
                 {"target", state["target"]},
                 {"operation", "save"},
                 {"config", {{"allow_unqualified_frequency", true}}}};
    // Drop the actual encrypted mutation reply after the Pico journal commit.
    t.drop_mutation = true;
    const auto r = t.coordinated(*c, "POST", edit.dump(), context.etag);
    assert(r.status != 200 && t.mutations == 1 && !c->active());
    const auto before = t.mutations;
    assert(t.coordinated(*c, "POST", edit.dump(), context.etag).status != 200);
    assert(t.mutations == before); // No replay or alternative strategy.
    // Best-effort logout releases this client's slot without waiting for expiry.
    const auto slots=c->recovery(device,"consumer_station",t.authority);
    assert(slots.status==200 && Json::parse(slots.body).at("sessions").empty());
    t.host.now += 1000;
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    const auto readback = t.coordinated(*c);
    assert(readback.status == 200 && readback.etag != context.etag);
    assert(t.coordinated(*c, "POST", edit.dump(), context.etag).status == 412);
    assert(t.mutations == 1);
    pico::standalone::Store reload(t.f.flash);
    assert(reload.load() && reload.config()->allow_unqualified_frequency &&
           reload.watermark() == t.f.store.watermark());
  }

  {
    Test t;
    auto good = Json::parse(pico::network::management_contract(
        {pico::network::ManagementProfile::Consumer, 1, true, false, false,
         true, true},
        pico::network::ManagementCarrier::ConsumerStation, device,
        t.f.service.status().boot_id));
    // The external API wrapper adds the common contract to this internal document.
    good["contract"]="Wsprry-Control/1";
    assert(pi::valid_management_contract(good, "consumer_station", device,
                                         t.f.service.status().boot_id, "1"));
    for (unsigned variant = 0; variant < 16; ++variant) {
      auto bad = good;
      if (variant == 0)
        bad["schema"] = "unknown-management";
      if (variant == 1)
        bad["limits"]["update"] = 2048.0;
      if (variant == 2)
        bad["profile_generation"] = "2";
      if (variant == 3)
        bad["target"]["device_id"] = std::string(32, 'b');
      if (variant == 4)
        bad["target"]["boot_id"] = std::string(32, 'b');
      if (variant == 5)
        bad["selected"] = "consumer_ap";
      if (variant == 6)
        bad["carriers"][2]["available"] = false;
      if (variant == 7)
        bad["carriers"][2]["built_in"] = false;
      if (variant == 8)
        bad["operations"]["POST"].push_back("jobs");
      if (variant == 9)
        bad["unexpected"] = true;
      if (variant == 10)
        bad["preclock"] = 1;
      if (variant == 11)
        bad["carriers"][2]["available"] = "true";
      if (variant == 12) bad.erase("contract");
      if (variant == 13) bad["operations"]["GET"].erase(bad["operations"]["GET"].begin());
      if (variant == 14) bad["operations"]["GET"][1]=bad["operations"]["GET"][0];
      if (variant == 15) bad["operations"]["GET"][0]="unknown-resource";
      assert(!pi::valid_management_contract(bad, "consumer_station", device,
                                            t.f.service.status().boot_id, "1"));
    }
    for (const auto old:{1,2,3,4,5}) {
      auto unsupported=good;unsupported["schema"]="transmitter-management/"+std::to_string(old);
      assert(!pi::valid_management_contract(unsupported,"consumer_station",device,t.f.service.status().boot_id,"1"));
    }
    for (const auto idle:{300000,1800000,3600000}) {
      auto current=good;current["limits"]["idle_ms"]=idle;
      assert(pi::valid_management_contract(current,"consumer_station",device,t.f.service.status().boot_id,"1"));
      for(const Json &invalid:{Json(-1),Json(0),Json(true),Json(1.5),Json(86400001),Json("3"),Json(nullptr)}) {
        auto bad=current;bad["limits"]["idle_ms"]=invalid;
        assert(!pi::valid_management_contract(bad,"consumer_station",device,t.f.service.status().boot_id,"1"));
      }
    }
    assert(t.mutations == 0);
  }
  // Discovery refusals pass through the actual native coordinator and never write.
  for (unsigned variant=0;variant<13;++variant) {
    Test t;auto c=t.client();assert(c->login(device,"consumer_station","test-password").status==200);
    const auto before_bytes=t.f.flash.bytes;
    const auto exchange=[&](const std::string& resource,const std::string& method,const std::string& body,const std::string& revision) {
      auto response=c->request(resource,method,body,revision);
      if(resource=="management") {
        auto j=Json::parse(response.body);
        if(variant==0)j["schema"]="unknown-management";
        if(variant==1)j["limits"]["consumer_sessions"]=0;
        if(variant==2)j["limits"]["consumer_sessions"]=true;
        if(variant==3)j["limits"]["consumer_sessions"]=3.0;
        if(variant==4)j["limits"]["consumer_sessions"]=-1;
        if(variant==5)j["limits"]["consumer_sessions"]=100;
        if(variant==6){j["limits"]["consumer_sessions"]=1;j["limits"]["consumer_pending_logins"]=2;}
        if(variant==7)j["target"]["boot_id"]=std::string(32,'b');
        if(variant==8)j.erase("schema");
        if(variant==9)j=Json::array();
        if(variant==10)j=nullptr;
        if(variant==11){
          // Unknown control major with otherwise bounded policy values.
          j["contract"]="Wsprry-Control/2";
          j["limits"]["idle_ms"]=300000;
          j["limits"]["absolute_ms"]=900000;
        }
        if(variant==12)j["unsupported"]={"unknown_plain","unknown_tls","ble_json"};
        response.body=j.dump();
      }
      return response;
    };
    pi::PicoHttpResponse config,resource,progress;
    assert(with_management([&]{
      config=pi::pico_configuration_request(exchange,c->device(),c->boot(),"GET",{}, {},"consumer_station",c->generation());
      resource=pi::pico_resource_request(exchange,c->device(),c->boot(),"application","GET",{}, {},"consumer_station",c->generation());
      progress=pi::pico_progress_request(exchange,c->device(),c->boot(),"progress","GET",{}, {},"consumer_station",c->generation());
    },true));
    // The resource reader rejects malformed outer documents before descriptor
    // negotiation; config/progress classify these at the descriptor boundary.
    const unsigned resource_status=(variant==9 || variant==10 || variant==11)?502:409;
    if(!(config.status==409 && resource.status==resource_status && progress.status==409 && t.mutations==0 && c->active()))
      std::cerr<<"Management hostile variant "<<variant<<" config "<<config.status<<" "<<config.body<<" resource "<<resource.status<<" "<<resource.body<<" progress "<<progress.status<<" "<<progress.body<<" mutations "<<t.mutations<<" active "<<c->active()<<std::endl;
    assert(config.status==409 && resource.status==resource_status && progress.status==409);
    if(resource_status==502)assert(Json::parse(resource.body)["error"]["code"]=="invalid_remote_response");
    assert(t.mutations==0 && t.f.flash.bytes==before_bytes && c->active());
  }
  // Hostile timing descriptors/documents travel over the real encrypted peer;
  // the production coordinator must refuse each before touching its journal.
  for (unsigned variant=0;variant<14;++variant) {
    Test t; auto c=t.client();
    assert(c->login(device,"consumer_station","test-password").status==200);
    const auto real=[&](auto p,auto m,auto b,auto e){return c->request(p,m,b,e);};
    pi::PicoHttpResponse before;
    assert(with_management([&]{before=pi::pico_resource_request(real,c->device(),c->boot(),"amplifier-timing","GET",{}, {},"consumer_station",c->generation());},true));
    assert(before.status==200);
    const auto target=Json::parse(before.body)["target"];
    const auto bytes=t.f.flash.bytes;
    const auto hostile=[&](auto p,auto m,auto b,auto e){
      auto r=real(p,m,b,e); auto v=Json::parse(r.body);
      if(p=="capabilities" && variant<6){
        auto &d=v["amplifier_timing"];
        if(variant==0)d["schema"]="unknown-amplifier-timing";
        if(variant==1)d["maximum"]=1001;
        if(variant==2)d["default_lead_ms"]=true;
        if(variant==3)d.erase("units");
        if(variant==4)d["extra"]=0;
        if(variant==5)d=Json::array();
      }
      if(p=="amplifier-timing" && variant>=6){
        if(variant==6)v["extra"]=0;
        if(variant==7)v["saved"]["lead_ms"]=200.0;
        if(variant==8)v["target"]["boot_id"]=std::string(32,'f');
        if(variant==9)v["phase"]="lead";
        if(variant==10){v["saved"]["lead_ms"]=0;v["pending_restart"]=false;}
        if(variant==11)v.erase("schema");
        if(variant==12)v=nullptr;
        if(variant==13)v["saved"]["tail_ms"]=1001;
      }
      r.body=v.dump();return r;
    };
    const Json input{{"contract","Wsprry-Control/1"},{"schema","amplifier-timing"},{"target",target},{"timing",{{"lead_ms",0},{"tail_ms",0}}}};
    pi::PicoHttpResponse result;
    assert(with_management([&]{result=pi::pico_resource_request(hostile,c->device(),c->boot(),"amplifier-timing","PUT",input.dump(),before.etag,"consumer_station",c->generation());},true));
    const unsigned timing_status=502U;
    if(result.status!=timing_status)std::cerr<<"Timing hostile variant "<<variant<<" status "<<result.status<<" "<<result.body<<" mutations "<<t.mutations<<" unchanged "<<(t.f.flash.bytes==bytes)<<std::endl;
    assert(result.status==timing_status);
    if(variant==5)assert(Json::parse(result.body)["error"]["code"]=="invalid_remote_response");
    assert(Json::parse(result.body)["mutation_attempted"]==false && t.mutations==0 && t.f.flash.bytes==bytes);
    c->logout();
  }
  // Verify the current selector through the encrypted production coordinator.
  {
    Test t;
    auto c=t.client();
    assert(c->login(device,"consumer_station","test-password").status==200);
    const auto exchange=[&](auto p,auto m,auto b,auto e){return c->request(p,m,b,e);};
    const auto call=[&](std::string method,std::string body={},std::string revision={}) {
      pi::PicoHttpResponse result;
      assert(with_management([&]{result=pi::pico_resource_request(exchange,c->device(),c->boot(),
          "filter-selector",method,body,revision,"consumer_station",c->generation());},true));
      return result;
    };
    const auto before=call("GET");
    assert(before.status==200);
    const auto original=Json::parse(before.body);
    const Json settings={{"backend","i2c"},{"policy","required"},{"release_ms",20},{"settle_ms",20},
        {"sda",4},{"scl",5},{"variant","pcf8574a"},{"address",63},{"mode","binary"},
        {"inversion_mask",255},{"idle",129},{"intermediate",0},
        {"labels",{"P0","P1","P2","P3","P4","P5","P6","P7"}},
        {"ranges",Json::array({{{"name","20m"},{"low_hz",14000000},{"high_hz",14350000},{"channel",3},{"binary",0}}})}};
    Json input={{"contract","Wsprry-Control/1"},{"schema","filter-selector"},{"target",original.at("target")},{"settings",settings}};
    const auto saved=call("PUT",input.dump(),before.etag);
    assert(saved.status==200);
    const auto readback=call("GET");
    assert(readback.status==200 && readback.etag==saved.etag);
    const auto record=Json::parse(readback.body);
    assert(record.at("saved")==settings && record.at("runtime").at("backend")=="gpio" && record.at("pending_restart")==true);
    const auto flash=t.f.flash.bytes;
    input["settings"]["selectors"]=Json::array();
    assert(call("PUT",input.dump(),readback.etag).status==400);
    assert(t.f.flash.bytes==flash && call("GET").etag==readback.etag);
    c->logout();
  }
  // Malformed selector metadata/readback must refuse before persistence.
  for (unsigned variant=0;variant<16;++variant) {
    Test t;auto c=t.client();assert(c->login(device,"consumer_station","test-password").status==200);
    const auto real=[&](auto p,auto m,auto b,auto e){return c->request(p,m,b,e);};
    pi::PicoHttpResponse before;
    assert(with_management([&]{before=pi::pico_resource_request(real,c->device(),c->boot(),"filter-selector","GET",{}, {},"consumer_station",c->generation());},true));assert(before.status==200);
    const auto readback=Json::parse(before.body);const auto target=readback["target"];const auto bytes=t.f.flash.bytes;
    const auto hostile=[&](auto p,auto m,auto b,auto e){auto r=real(p,m,b,e);auto v=Json::parse(r.body);
      if(p=="capabilities" && variant<4){auto &d=v["filter_selector"];if(variant==0)d["schema"]="unknown-filter-selector";if(variant==1)d["path"]="/api/control/v1/config";if(variant==2)d=Json::array();if(variant==3)d["maximum_ranges"]=11;}
      if(p=="filter-selector" && variant>=4){
        if(variant==4)v["extra"]=0;
        if(variant==5)v["saved"]["release_ms"]=20.0;
        if(variant==6)v["target"]["boot_id"]=std::string(32,'f');
        if(variant==7)v["runtime"]["id"]=9;
        if(variant==8)v["boot_active"]=Json::array();
        if(variant==9){v["saved"]["policy"]="required";v["pending_restart"]=false;}
        if(variant==10)v["reserved"][0]["role"]="relay";
        if(variant==11)v["reserved"].push_back(v["reserved"][0]);
        if(variant==12)v["storage_healthy"]=false;
        if(variant==13){v["runtime"]["stage"]="unknown";v["runtime"]["id"]=1;}
        if(variant==14){v["rf_active"]=true;v["output_active"]=false;}
        if(variant==15)v["saved"]["settle_ms"]=251;
      }r.body=v.dump();return r;};
    const Json input{{"contract","Wsprry-Control/1"},{"schema","filter-selector"},{"target",target},{"settings",readback["saved"]}};pi::PicoHttpResponse result;
    assert(with_management([&]{result=pi::pico_resource_request(hostile,c->device(),c->boot(),"filter-selector","PUT",input.dump(),before.etag,"consumer_station",c->generation());},true));
    const unsigned selector_status=502U;
    if(result.status!=selector_status)std::cerr<<"Selector hostile variant "<<variant<<" status "<<result.status<<" "<<result.body<<" mutations "<<t.mutations<<" unchanged "<<(t.f.flash.bytes==bytes)<<std::endl;
    assert(result.status==selector_status);if(variant==2)assert(Json::parse(result.body)["error"]["code"]=="invalid_remote_response");assert(Json::parse(result.body)["mutation_attempted"]==false && t.mutations==0 && t.f.flash.bytes==bytes);c->logout();
  }
  // Si5351 metadata/readback failures use the actual encrypted carrier and
  // must be rejected without any persistence or fallback.
  for (unsigned variant=0;variant<10;++variant) {
    Test t;auto c=t.client();assert(c->login(device,"consumer_station","test-password").status==200);
    const auto bytes=t.f.flash.bytes;
    const auto hostile=[&](auto p,auto m,auto b,auto e){auto r=c->request(p,m,b,e);auto v=Json::parse(r.body);
      if(p=="capabilities") {
        if(variant==0)v["si5351"]["schema"]="superseded-si5351";
        if(variant==1)v["si5351"]["maximum_events"]=513;
        if(variant==2)v["si5351"]=Json::array();
        if(variant==3)v.erase("si5351");
      }
      if(p=="si5351") {
        if(variant==4)v["extra"]=0;
        if(variant==5)v["target"]["boot_id"]=std::string(32,'f');
        if(variant==6)v["saved"]=Json::array();
        if(variant==7)v["runtime"]=Json::object();
        if(variant==8)v["physically_qualified"]=true;
        if(variant==9)v["pending_restart"]=1;
      }
      r.body=v.dump();return r;
    };
    pi::PicoHttpResponse result;
    assert(with_management([&]{result=pi::pico_resource_request(hostile,c->device(),c->boot(),"si5351","GET",{}, {},"consumer_station",c->generation());},true));
    assert(result.status!=200 && Json::parse(result.body)["mutation_attempted"]==false);
    assert(t.mutations==0 && t.f.flash.bytes==bytes);c->logout();
  }
  for (const auto profile : {pico::network::ManagementProfile::Blank,
                             pico::network::ManagementProfile::Recovery,
                             pico::network::ManagementProfile::Unavailable}) {
    Test t;
    t.f.api.management_availability({profile});
    auto c = t.client();
    assert(c->login(device, "consumer_station", "test-password").status !=
               200 &&
           !c->active() && t.mutations == 0);
  }
  {
    Test t;
    auto c = t.client();
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    const auto exchanges = t.exchanges;
    assert(c->request("config/update", "POST", std::string(2049, 'x'), "\"r\"")
               .status == 413);
    for (const auto route :
         {"station", "hardware", "jobs", "restart", "hostname", "consumer/password",
          "jobs/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/abort", "consumer/setup/api/bootstrap/v1/start", "../config", "config?x"})
      assert(c->request(route, "POST", R"({"contract":"Wsprry-Control/1"})", "\"r\"").status == 404);
    for(const auto route:{"jobs","hostname","consumer/password","consumer/setup/api/owner/v1/public-status"})
      assert(c->request(route,"GET",{},"\"r\"").status==404);
    assert(c->request("consumer/password","PUT",R"({"contract":"Wsprry-Control/1"})","\"r\"").status==404);
    assert(c->request("config", "DELETE", "{}", "\"r\"").status == 404);
    assert(t.exchanges == exchanges && t.mutations == 0);
    c->logout();
    assert(!c->active() && !t.radio.active(t.host.now) && t.mutations == 0);
    assert(t.last_response_status==200 && t.last_response_encrypted); // Valid encrypted logout, not protocol-error retirement.
  }
  for (bool fail : {false, true}) {
    Test t;
    auto c = t.client();
    assert(c->login(device, "consumer_station", "test-password").status == 200);
    const auto context = t.coordinated(*c);
    const auto state = Json::parse(context.body);
    const Json edit = {{"contract","Wsprry-Control/1"},{"schema", "pico-settings"},
                       {"target", state["target"]},
                       {"operation", "save"},
                       {"config", {{"allow_unqualified_frequency", true}}}};
    const auto bytes = t.f.flash.bytes;
    if (fail)
      t.f.flash.fail = true;
    else
      t.radio.setup_handler(nullptr, nullptr, nullptr,
                            [](void *) { return true; });
    assert(t.coordinated(*c, "POST", edit.dump(), context.etag).status != 200 &&
           t.mutations == 0);
    assert(t.f.flash.bytes == bytes);
    pico::standalone::Store reload(t.f.flash);
    assert(reload.load() && !reload.config()->allow_unqualified_frequency);
  }
  std::cout << "Actual OpenSSL Consumer-Radio/1 station/AP, coordinator, Mbed "
               "TLS, journal and management-only admission passed\n";
}
