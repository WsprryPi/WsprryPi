// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#include "device_management/catalog.hpp"
#include "device_management/discovery.hpp"
#include "device_connection_json.hpp"
#include <cassert>
#include <stdexcept>
#include <unistd.h>

using namespace wsprrypi;
int main() {
  const std::vector<std::string> management_txt{"txtvers=1","product=WsprryPico","management=Consumer-Radio/1"};
  assert(dns_sd_binding(management_txt)=="consumer");
  assert(dns_sd_binding({"management=Consumer-Radio/1","product=WsprryPico","txtvers=1"})=="consumer");
  for(const auto &txt:std::vector<std::vector<std::string>>{
      {"txtvers=1","binding=tls"},{"txtvers=1","binding=plain"},
      {"txtvers=2","product=WsprryPico","management=Consumer-Radio/1"},
      {"txtvers=1","product=Other","management=Consumer-Radio/1"},
      {"txtvers=1","product=WsprryPico","management=unknown/1"},
      {"txtvers=1","product=WsprryPico","MANAGEMENT=Consumer-Radio/1","management=Consumer-Radio/1"},
      {"txtvers=1","product=WsprryPico","future=Consumer-Radio/1"}})
    assert(!dns_sd_binding(txt));

  DeviceDiscovery discovery;
  discovery.available(true);
  const DeviceServiceKey one{1, 0, "Shared Pico", "local"};
  const DeviceServiceKey two{2, 0, "Shared Pico", "local"};
  discovery.found(one, 1000);
  discovery.found(two, 1000);
  discovery.resolved(one, "pico-one.local", 80, management_txt, 1001);
  discovery.resolved(two, "pico-two.local", 80, management_txt, 1001);
  auto snapshot = discovery.snapshot(1002);
  assert(snapshot["candidates"].size() == 2);
  assert(snapshot["candidates"][0]["port"] == 80);
  assert(snapshot["candidates"][0]["id"] != snapshot["candidates"][1]["id"]);
  const auto id = snapshot["candidates"][0]["id"].get<std::string>();
  assert(discovery.candidate(id, 1002).has_value());
  discovery.removed(one, 1003);
  assert(!discovery.candidate(id, 1004));
  assert(discovery.snapshot(1004)["candidates"][0]["state"] == "removed");
  discovery.restart(1005);
  assert(discovery.snapshot(1006)["candidates"][1]["state"] == "stale");
  discovery.found(one, 1007);
  discovery.resolved(one, "pico-one.local", 1, {"txtvers=1", "binding=tls", "BINDING=plain"}, 1008);
  assert(discovery.snapshot(1009)["candidates"][0]["state"] == "invalid");
  discovery.failed(two, "resolver failed", 1010);
  assert(discovery.snapshot(1011)["candidates"][1]["state"] == "failed");
  discovery.available(false, "daemon stopped");
  assert(!discovery.snapshot(1012)["available"].get<bool>());

  char name[] = "/tmp/wsprrypi-catalog-XXXXXX";
  const int fd = mkstemp(name);
  assert(fd >= 0); close(fd); unlink(name);
  DeviceCatalog catalog(name);
  DeviceConnectionSettings legacy;
  legacy.path = "/dev/ttyACM1"; legacy.usb_serial = "123";
  legacy.vendor_id = 0xcafe; legacy.product_id = 0x4012;
  legacy.start_uncertainty_ns = 1'000'000;
  legacy.device_id = "a" + std::string(31, 'a');
  auto [initial, revision] = catalog.snapshot(legacy);
  assert(initial["profiles"].size() == 1 && !initial["active_id"].get<std::string>().empty());
  assert(initial["profiles"][0]["settings"] == management_profile_settings_json(legacy));
  auto [again, same_revision] = catalog.snapshot(legacy);
  assert(initial == again && same_revision == revision);
  bool rejected = false;
  try { catalog.mutate({{"operation", "remove"}, {"id", initial["active_id"]}}, "\"stale\"", legacy); }
  catch (const std::exception &e) { rejected = std::string(e.what()) == "revision_conflict"; }
  assert(rejected);
  DeviceCatalog reopened(name);
  assert(reopened.snapshot(legacy).first == initial);
  assert(reopened.profile(initial["active_id"], revision, legacy).settings.start_uncertainty_ns == 1'000'000);
  rejected=false;
  try{catalog.mutate({{"operation","edit"},{"id",initial["active_id"]},{"name","Legacy"},
      {"settings",device_connection_settings_json(legacy)},{"consent_plain",false}},revision,legacy);}catch(...){rejected=true;}
  assert(rejected && catalog.snapshot(legacy).second==revision);
  auto [edited,edited_revision]=catalog.mutate({{"operation","edit"},{"id",initial["active_id"]},{"name","Legacy renamed"},
      {"settings",management_profile_settings_json(legacy)},{"consent_plain",false}},revision,legacy);
  assert(catalog.profile(initial["active_id"],edited_revision,legacy).settings.start_uncertainty_ns==1'000'000);
  assert(edited["profiles"][0]["name"]=="Legacy renamed");revision=edited_revision;
  auto plain = legacy;
  plain.transport = "network_plain"; plain.hostname = "pico.local"; plain.tcp_port = 41234;
  rejected = false;
  try { catalog.mutate({{"operation", "add"}, {"name", "Plain"}, {"method", "manual"},
      {"discovery_id", ""}, {"settings", management_profile_settings_json(plain)}, {"consent_plain", false}}, revision, legacy); }
  catch (...) { rejected = true; }
  assert(rejected);
  auto missing_limit = management_profile_settings_json(plain);
  assert(!missing_limit.contains("Start Uncertainty ns")&&!missing_limit.contains("Allow Frequency Adjustment"));
  auto [added, added_revision] = catalog.mutate({{"operation", "add"}, {"name", "Plain"},
      {"method", "manual"}, {"discovery_id", ""}, {"settings", missing_limit},
      {"consent_plain", true}}, revision, legacy);
  assert(added["profiles"].size() == 2 && added_revision != revision);
  const auto plain_id = added["profiles"][1]["id"].get<std::string>();
  plain.start_uncertainty_ns = 100'000'000;
  assert(catalog.profile(plain_id, added_revision, legacy).settings == plain);
  auto [renamed, renamed_revision] = catalog.mutate({{"operation", "rename"},
      {"id", plain_id}, {"name", "Nearby bench"}}, added_revision, legacy);
  assert(renamed["profiles"][1]["name"] == "Nearby bench");
  assert(!renamed["profiles"][0]["settings"].contains("Start Uncertainty ns"));
  assert(catalog.profile(initial["active_id"],renamed_revision,legacy).settings.start_uncertainty_ns==1'000'000);
  assert(catalog.profile(plain_id,renamed_revision,legacy).settings.start_uncertainty_ns==100'000'000);
  DeviceCatalog renamed_reload(name);
  assert(renamed_reload.profile(plain_id, renamed_revision, legacy).settings == plain);
  auto [removed, removed_revision] = catalog.mutate({{"operation", "remove"},
      {"id", plain_id}}, renamed_revision, legacy);
  assert(removed["profiles"].size() == 1 && removed_revision != renamed_revision);
  unlink(name);
}
