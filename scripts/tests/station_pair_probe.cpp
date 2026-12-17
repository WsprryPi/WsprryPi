// SPDX-License-Identifier: MIT
// Disposable guest only. The synthetic peer key lives outside station storage.
#include "application_storage/sqlite_catalog.hpp"
#include "device_connection_json.hpp"
#include "device_management/pi_pair_operations.hpp"
#include "device_management/pi_pair_owner.hpp"
#include "device_management/pi_pair_peers.hpp"
#include "device_management/pi_pair_records.hpp"
#include "device_management/tls.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>
using namespace wsprrypi;
namespace {
using Json = nlohmann::json;
void require(bool ok) {
  if (!ok)
    throw std::runtime_error("station pairing check failed");
}
std::string id(char c) { return std::string(32, c); }
class LocalPeer final : public TlsResolver {
public:
  bool begin(const std::string &host, unsigned port) override {
    return host == "pico-test.local" && port == 18444;
  }
  std::optional<std::vector<std::string>> poll() override {
    return std::vector<std::string>{"127.0.0.1"};
  }
  void cancel() noexcept override {}
};

void profile(const std::string &self, bool create) {
  auto store = std::make_shared<SqliteStateStore>(
      "/var/lib/wsprrypi/application-state/generation-1", self, StateRole::Pi,
      StateOpen::Existing);
  DeviceCatalog catalog(sqlite_catalog_storage(store));
  auto snapshot = catalog.snapshot({});
  if (create) {
    require(snapshot.first.at("profiles").empty());
    DeviceConnectionSettings settings;
    settings.transport = "network";
    settings.hostname = "pico-test.local";
    settings.tcp_port = 18444;
    settings.device_id = id('d');
    settings.tls_ca = "/root/guest-client/ca.crt";
    settings.tls_certificate = "/root/guest-client/client.crt";
    settings.tls_key = "/root/guest-client/client.key";
    snapshot = catalog.mutate(
        {{"operation", "add"},
         {"name", "Guest Pico"},
         {"method", "manual"},
         {"discovery_id", ""},
         {"consent_plain", false},
         {"settings", management_profile_settings_json(settings)}},
        snapshot.second, {});
  }
  const auto &profiles = snapshot.first.at("profiles");
  require(profiles.size() == 1);
  const auto saved =
      catalog.profile(profiles.at(0).at("id"), snapshot.second, {}).settings;
  require(saved.device_id == id('d') && saved.transport == "network");
  TlsSelection selection{saved.hostname, saved.tls_identity,
                         saved.tls_ca,   saved.tls_certificate,
                         saved.tls_key,  static_cast<unsigned>(saved.tcp_port)};
  auto credentials = std::make_shared<TlsCredentials>(selection);
  TlsStream stream(
      [] {
        return std::chrono::duration_cast<std::chrono::milliseconds>(
                   std::chrono::steady_clock::now().time_since_epoch())
            .count();
      },
      TlsStream::Access::LoopbackTest, std::make_unique<LocalPeer>());
  require(stream.begin_open(selection, credentials));
  while (stream.opening()) {
    stream.poll_open();
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  require(stream.ready() &&
          stream.observation().authenticated_identity == "pico-test.local");
  std::cout << "PASS-client-TLS" << std::endl;
}
void seed(PiPairHistory &owner, const std::string &self,
          const PiPairSecret &secret) {
  require(owner.available());
  const auto before = owner.snapshot();
  auto catalog = parse_pi_pair_catalog(before.catalog.bytes, self),
       peers = parse_pi_pair_peers(before.peers->bytes, self);
  require(catalog.at("active").is_null() &&
          catalog.at("authorization_generation") == "0");
  Json pair{{"schema", "pi-management-pair/1"},
            {"self_id", self},
            {"peer_id", id('b')},
            {"pair_id", id('c')},
            {"authorization_generation", "1"},
            {"role", "manager"},
            {"state", "active"},
            {"pending", nullptr},
            {"previous", nullptr},
            {"current",
             {{"epoch", "1"},
              {"tls_psk", secret.storage_encoding()},
              {"service_ms", "0"},
              {"connections", "0"}}},
            {"receipt", nullptr},
            {"retirement_verifier", secret.storage_encoding()}};
  {
    catalog["authorization_generation"] = "1";
    catalog["active"] = pair;
  }
  auto operations = parse_pi_pair_operations(before.operations.bytes, self);
  operations["entries"].push_back({{"scope", "paired"},
                                   {"principal_id", id('b')},
                                   {"target_id", self},
                                   {"pair_id", id('c')},
                                   {"authorization_generation", "1"},
                                   {"operation_id", id('c')},
                                   {"request_digest", std::string(64, 'e')},
                                   {"state", "committed"},
                                   {"result_digest", std::string(64, 'f')},
                                   {"unresolved", false},
                                   {"receipt", nullptr},
                                   {"continuation", nullptr}});
  owner.publish(before, catalog, operations, peers);
}
void authenticate(PiPairHistory &owner, const std::string &self,
                  std::array<unsigned char, 32> key, bool valid) {
  if (!valid)
    key[0] ^= 1;
  int fd[2];
  require(socketpair(AF_UNIX, SOCK_STREAM, 0, fd) == 0);
  PiPairTlsIdentity identity{PiPairTlsPurpose::Management, id('c'), "1", "1"};
  PiPairTlsChannel client(
      fd[0],
      [&](const auto &selected) {
        return std::make_shared<const PiPairTlsCredential>(
            PiPairTlsCredential{selected, id('b'), self, PiPairSecret(key)});
      },
      identity);
  PiPairTlsChannel server(fd[1], [&](const auto &selected) {
    return owner.management_credential(selected);
  });
  using Status = PiPairTlsChannel::Handshake;
  for (int i = 0; i < 5000; ++i) {
    auto a = client.handshake(), b = server.handshake();
    if (a == Status::Failed || b == Status::Failed) {
      require(!valid && !server.principal());
      return;
    }
    if (a == Status::Ready && b == Status::Ready) {
      require(valid && server.principal() &&
              owner.accept_finished(*server.principal()) ==
                  PiPairHistory::ManagementAccess::Current);
      return;
    }
    std::this_thread::sleep_for(std::chrono::milliseconds(1));
  }
  throw std::runtime_error("station TLS timeout");
}
} // namespace
int main(int argc, char **argv) {
  try {
    require(argc == 2 && geteuid() == 0 &&
            std::filesystem::exists("/run/guest-peer"));
    const auto self =
        Json::parse(
            std::ifstream("/var/lib/wsprrypi/application-state/authority.json"))
            .at("identity")
            .get<std::string>();
    std::array<unsigned char, 32> key{};
    require(bool(std::ifstream("/run/guest-peer")
                     .read(reinterpret_cast<char *>(key.data()), key.size())));
    profile(self, std::string(argv[1]) == "seed");
    auto owner = prepare_pi_pair_owner(self);
    auto history = owner->history();
    if (std::string(argv[1]) == "seed")
      seed(*history, self, PiPairSecret(key));
    else
      require(std::string(argv[1]) == "verify");
    authenticate(*history, self, key, false);
    authenticate(*history, self, key, true);
    std::cout << "PASS-pair-tls-" << argv[1] << std::endl;
  } catch (...) {
    std::cerr << "station pairing probe failed\n";
    return 1;
  }
}
