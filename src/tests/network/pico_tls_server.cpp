// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
// WsprryPi-owned harness: selected Pico TLS server and common service.
#include "network/pico/server.hpp"
#include "network_support.hpp"
#include "network_diagnostics_fixture.hpp"
#include "standalone/progress.hpp"
#include "network_credentials.hpp"
#include "network_credentials_second.hpp"
#include "pico/time.h"
#include "fixture_clock.hpp"
#include "time/mapping.hpp"
#include <chrono>
#include <csignal>
#include <poll.h>
#include <unistd.h>
#include <thread>
namespace {
struct DiagnosticNetwork final : network_test::Network {
  std::string status() const override {
    return network_diagnostics_fixture(enabled,pending);
  }
};
using Clock = network_test::FixtureClock;
// Preserve the production dry-run engine's timing policy. Diagnose a host OS
// scheduling miss instead of treating a later retry as evidence it never happened.
struct ObservedEngine final : wsprrypico::execution::RfEngine {
  wsprrypico::standalone::DryRunEngine engine;
  Clock &clock;
  explicit ObservedEngine(Clock &value) : clock(value) {}
  std::uint64_t start{}, allowance{}, start_utc{};
  bool reported{};
  unsigned disables{}, prepares{};
  bool can_disable=true;
  wsprrypico::execution::PrepareResult prepare(const wsprrypico::execution::Job &job) override {
    ++prepares; return engine.prepare(job);
  }
  bool schedules_locally() const override { return true; }
  bool schedule(const wsprrypico::execution::Job &job, std::uint64_t when,
                const wsprrypico::execution::LocalStartConditions &conditions) override {
    start = when; allowance = conditions.maximum_uncertainty_ns; start_utc = conditions.start_utc_ns; reported = false;
    return engine.schedule(job, when, conditions);
  }
  bool begin(const wsprrypico::execution::Job &job, std::uint64_t when) override {
    return engine.begin(job, when);
  }
  wsprrypico::execution::EngineReport poll(std::uint64_t now) override {
    const auto result = engine.poll(now);
    if (!reported && result.state == wsprrypico::execution::EngineState::Missed) {
      reported = true;
      const auto &sample = clock.last_snapshot();
      std::uint64_t mapped{};
      const bool valid = wsprrypico::time::project(sample, start, mapped);
      std::cerr << "HOST_DRY_RUN_MISSED start_ns=" << start << " poll_ns=" << now
                << " elapsed_ns=" << (now >= start ? now - start : 0)
                << " allowance_ns=" << allowance << " start_utc_ns=" << start_utc
                << " window_ns=" << wsprrypico::execution::start_window_ns(start_utc)
                << " mapping_valid=" << valid << " mapping_error_ns="
                << (mapped > start_utc ? mapped - start_utc : start_utc - mapped)
                << " uncertainty_ns=" << sample.uncertainty_ns << std::endl;
    }
    return result;
  }
  bool disable(std::uint64_t when) override { ++disables; return can_disable && engine.disable(when); }
  bool output_active() const override { return false; }
};
}
int main(int argc, char **argv) {
  std::signal(SIGPIPE, SIG_IGN);
  network_test::Flash flash;
  wsprrypico::standalone::Store store{flash};
  network_test::Flash progress_flash;
  wsprrypico::standalone::Progress progress(progress_flash);
  if (!progress.load()) return 1;
  network_test::FixtureFlash<wsprrypico::standalone::flash_layout::signal_size> signal_flash;
  wsprrypico::standalone::SignalJournal signal(signal_flash);
  store.signal_journal(signal);
  store.progress(progress);
  if (!store.load()) return 1;
  if (argc > 3 && std::string(argv[3]) != "blank") {
    auto config = *wsprrypico::standalone::parse_config(network_test::config);
    config.power_dbm = 20;
    // A complete current-source fixture selects its standalone WSPR dial at
    // runtime. This whole-Hz USB dial is independent of native event frequencies.
    config.wspr_dial_frequency_hz = 3568600;
    config.pins.rf = 28;
    config.allow_unqualified_frequency = config.allow_non_amateur_frequency = true;
    if (!store.apply_wspr(config) || !store.reserve(1'700'000'000'000'000'000ULL)) return 1;
  }
  const auto utc_epoch = static_cast<std::uint64_t>(std::chrono::duration_cast<std::chrono::nanoseconds>(
      std::chrono::system_clock::now().time_since_epoch()).count());
  const auto mono_epoch = time_us_64() * 1000;
  Clock clock{utc_epoch, mono_epoch, [] { return time_us_64() * 1000; }};
  network_test::Identity identities;
  if (argc > 1) identities.boot = static_cast<unsigned>(std::stoul(argv[1]));
  ObservedEngine engine{clock};
  wsprrypico::execution::JobService service{clock, engine, identities};
  wsprrypico::standalone::Scheduler scheduler{store, service};
  DiagnosticNetwork network;
  const std::string device(32, argc > 2 ? argv[2][0] : 'a');
  wsprrypico::network::BrowserApi api{service, store, scheduler, network, device, "phase11-host-test"};
  network_test::Flash udp_flash;
  wsprrypico::logging::UdpStore udp_store(udp_flash);
  if(!udp_store.load())return 1;
  wsprrypico::logging::UdpSender udp_sender(device,service.status().boot_id,"pico.local");
  api.udp_logging_service(udp_store,udp_sender);
    wsprrypico::logging::Logger udp_logger(device,service.status().boot_id,"pico.local");
    udp_logger.udp_sink(udp_sender);api.logging_service(udp_logger);
  api.progress_settings(progress);
  // Match the Pico standalone image's active-job connection policy.
  api.set_active_job_connections(true);
  api.management_availability({wsprrypico::network::ManagementProfile::Engineering,
      0, false, true, false, false, false});
  using namespace wsprrypico::network::credentials;
  const auto selected_port=argc>4?std::stoul(argv[4]):port;
  if(selected_port<1024||selected_port>49151)return 2;
  const bool second=argc>5&&std::string(argv[5])=="second";
  const wsprrypico::provisioning::CredentialMaterial material=second?
    wsprrypico::provisioning::CredentialMaterial{wsprrypico::network::credentials_second::device_id,
        wsprrypico::network::credentials_second::hostname,static_cast<std::uint16_t>(selected_port),
        wsprrypico::network::credentials_second::certificate,wsprrypico::network::credentials_second::key,
        wsprrypico::network::credentials_second::ca}:
    wsprrypico::provisioning::CredentialMaterial{device_id,hostname,static_cast<std::uint16_t>(selected_port),certificate,key,ca};
  wsprrypico::network::PicoServer server{service, api, device, material};
  if (!server.start()) { std::cerr << "TLS server initialization failed: " << server.last_error() << "\n"; return 1; }
  std::cout << "READY " << server.port() << std::endl;
  while (true) {
    pollfd command{STDIN_FILENO, POLLIN, 0};
    if (argc > 3 && ::poll(&command, 1, 0) > 0 && (command.revents & POLLIN)) {
      std::string input; std::getline(std::cin, input);
      if (input == "FAIL") { signal_flash.fail = flash.fail = true; std::cout << "ACK" << std::endl; }
      else if (input == "RESUME") { signal_flash.fail = flash.fail = false; std::cout << "ACK" << std::endl; }
      else if (input == "RELOAD_STORE") { signal_flash.fail = flash.fail = false; std::cout << (store.load() ? "ACK" : "FAILED") << std::endl; }
      else if (input == "DISABLE_FAIL") { engine.can_disable=false; std::cout << "ACK" << std::endl; }
      else if (input == "STOP") { (void)scheduler.command("STOP"); std::cout << "ACK" << std::endl; }
      else if (input.starts_with("CONFIG ")) { std::cout << scheduler.command(input) << std::flush; }
      else if (input == "ACTIVE_JOB") {
        unsigned sequence=0;
        const auto invoke=[&](const std::string &operation,wsprrypico::execution::RequestBody body) {
          wsprrypico::execution::Request request;request.principal="shared-setup-software-fixture";
          request.session_id=std::string(32,'d');request.request_id=std::string(31,'0')+std::to_string(++sequence);
          request.operation=operation;request.body=std::move(body);request.payload_digest[0]=sequence;
          return service.handle(request).ok;
        };
        wsprrypico::execution::Job job{std::string(32,'e'),"rf-events/1","tone",1'000'000'000,{},false};
        const bool events=job.events.push_back({0,job.total_duration_ns,true,7'040'000'000'000'000ULL});
        const bool ready=events && invoke("HELLO",wsprrypico::execution::HelloBody{{wsprrypico::execution::session_version}}) &&
            invoke("CLAIM",wsprrypico::execution::ClaimBody{std::string(32,'d'),60000}) && invoke("LOAD",std::move(job)) &&
            invoke("ARM",wsprrypico::execution::ArmBody{std::string(32,'e'),clock.snapshot().utc_now_ns+30'000'000'000ULL,1'000'000'000ULL});
        std::cout << (ready ? "ACK" : "FAILED") << std::endl;
      }
      else if (input == "END_ACTIVE_JOB") {
        wsprrypico::execution::Request request;request.principal="shared-setup-software-fixture";
        request.session_id=std::string(32,'d');request.request_id=std::string(32,'9');
        request.operation="ABORT";request.body=wsprrypico::execution::AbortBody{std::string(32,'e')};request.payload_digest[0]=99;
        std::cout << (service.handle(request).ok ? "ACK" : "FAILED") << std::endl;
      }
      else if (input == "JOB_STATE") {
        const auto current=service.status();
        std::cout << "JOB " << static_cast<int>(current.state) << ' ' << current.owner_id.value_or("none")
                  << ' ' << current.job_id.value_or("none") << ' ' << engine.prepares << ' ' << engine.disables << std::endl;
      }
      else if (input == "DUMP") {
        wsprrypico::standalone::Store reload{flash};
        wsprrypico::standalone::SignalJournal restored(signal_flash);
        reload.signal_journal(restored);
        const bool healthy = reload.load();
        std::string config = "null", digest;
        if (reload.config()) {
          auto redacted = *reload.config();
          const auto &password = redacted.password;
          for (const auto byte : wsprrypico::execution::sha256(std::span(
              reinterpret_cast<const std::uint8_t *>(password.data()), password.size()))) {
            digest += "0123456789abcdef"[byte >> 4]; digest += "0123456789abcdef"[byte & 15];
          }
          redacted.password.clear(); config = wsprrypico::standalone::serialize_config(redacted);
        }
        std::string flash_digest;
        std::vector<std::uint8_t> contents(flash.bytes.begin(), flash.bytes.end());
        contents.insert(contents.end(), signal_flash.bytes.begin(), signal_flash.bytes.end());
        for (const auto byte : wsprrypico::execution::sha256(contents)) { flash_digest += "0123456789abcdef"[byte >> 4]; flash_digest += "0123456789abcdef"[byte & 15]; }
        const auto status_text = scheduler.status();
        const auto status = wsprrypico::execution::json::parse(status_text);
        std::cout << "DUMP {\"healthy\":" << (healthy ? "true" : "false") << ",\"config\":" << config
                  << ",\"cursor\":\"" << reload.watermark() << "\",\"password_sha256\":\"" << digest
                  << "\",\"generation\":\"" << reload.config_sequence() << "\",\"bytes_sha256\":\"" << flash_digest
                  << '"'
                  << ",\"inhibit\":" << (service.output_inhibited() ? "true" : "false")
                  << ",\"pending_restart\":" << (scheduler.hardware_restart_required() ? "true" : "false")
                  << ",\"disables\":" << engine.disables << ",\"prepares\":" << engine.prepares
                  << ",\"suspended\":" << (status ? std::string(status->get("suspended")->raw) : "null") << "}" << std::endl;
      }
    }
    mock_tcp_poll();
    const auto *test_address = std::getenv("WSPRRY_TEST_LISTEN_ADDRESS");
    server.poll(network.enabled, std::string(test_address ? test_address : "127.0.0.1") + ":" + std::to_string(server.port()));
    std::this_thread::sleep_for(std::chrono::microseconds(100));
  }
}
