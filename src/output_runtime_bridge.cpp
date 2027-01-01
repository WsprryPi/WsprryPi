// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#include "output_runtime_bridge.hpp"
#include "managed_output.hpp"
#include "device_management/management_identity.hpp"
#include "pico_usb_runtime_ownership.hpp"
#include <atomic>
#include <mutex>
#include <thread>
#include <stdexcept>
namespace {
std::mutex operation_mutex;
struct ManagedGate {std::string token;std::thread::id thread;};
std::optional<ManagedGate> managed_gate;
bool stop_reserved{};
}
// No outgoing execution owner exists. Preserve the short reservation gate
// shared with native settings/STOP so their atomic observation remains valid.
std::optional<wsprrypi::ManagedOutput> wsprrypi::runtime_managed_output() {
  std::unique_lock operation(operation_mutex,std::try_to_lock);
  if(!operation.owns_lock())return {};
  ManagedOutput result;
  result.output.generation=1;
  result.cancellable=true;
  result.stop_reserved=stop_reserved;
  const auto token=device_random_identity();
  const auto release=[token]{
    std::lock_guard lock(operation_mutex);
    if(managed_gate&&managed_gate->token==token){managed_gate.reset();stop_reserved=false;}
  };
  if(!managed_gate&&!runtime_firmware_busy()){
    result.reserve_configuration=[token]{
      std::unique_lock lock(operation_mutex,std::try_to_lock);
      if(!lock.owns_lock()||managed_gate||runtime_firmware_busy())return false;
      managed_gate=ManagedGate{token,std::this_thread::get_id()};return true;
    };
    result.release_configuration=release;
    result.reserve_stop=[token,expected=result.output](const ManagedOutputObservation &observed){
      std::unique_lock lock(operation_mutex,std::try_to_lock);
      if(!lock.owns_lock()||managed_gate||runtime_firmware_busy()||observed!=expected)return false;
      managed_gate=ManagedGate{token,std::this_thread::get_id()};stop_reserved=true;return true;
    };
    result.release_stop=release;
  }
  return result;
}
std::string management_configuration_error(){
  std::lock_guard lock(operation_mutex);
  return managed_gate&&managed_gate->thread!=std::this_thread::get_id()?"management_busy":"";
}
namespace wsprrypi::testing { std::atomic<unsigned> firmware_holds{0}; }
bool runtime_firmware_busy() noexcept{
    return wsprrypi::testing::firmware_holds.load()!=0 || wsprrypi::pico_usb_any_update_blocked();
}
std::string runtime_json(){return nlohmann::json{{"selected",false},{"firmware_maintenance",runtime_firmware_busy()}}.dump();}
wsprrypi::PicoHttpResponse runtime_management(const std::string &,const std::string &,const std::string &,const std::string &,const std::string &){
  return {409,R"({"error":{"code":"member_not_selected"}})",{}};
}
wsprrypi::PicoHttpResponse runtime_firmware(const std::string &,const std::string &){
  return {409,R"({"error":{"message":"Select a Pico connected to this Pi by USB first."}})",{}};
}
nlohmann::json runtime_safe_probe(const std::function<nlohmann::json()> &probe){std::lock_guard lock(operation_mutex);return probe();}
bool management_reservation_clear() noexcept{std::lock_guard lock(operation_mutex);return !managed_gate;}
