// SPDX-License-Identifier: MIT
// Native management reservations must retain their original owner.
#include "wtp_managed_output.hpp"
#include "wtp_runtime_bridge.hpp"
#include <iostream>
#include <thread>
#include <stdexcept>
using namespace wsprrypi;
#define CHECK(x) do {if(!(x))throw std::runtime_error(#x);}while(false)
int main(){try{
  const auto initial=wtp_runtime_managed_output();CHECK(initial&&!initial->unknown&&!initial->ready&&initial->cancellable);
  CHECK(!initial->destination_id&&!initial->output.owner_id&&!initial->output.job_id);
  auto stale=initial->output;++stale.generation;
  CHECK(!initial->reserve_stop(stale));
  CHECK(initial->reserve_configuration());CHECK(!management_reservation_clear());
  CHECK(management_configuration_error().empty());
  std::thread observer([]{const auto held=wtp_runtime_managed_output();CHECK(held&&!held->reserve_stop&&!held->reserve_configuration);CHECK(!management_configuration_error().empty());});observer.join();
  CHECK(!initial->reserve_stop(initial->output));
  initial->release_configuration();CHECK(management_reservation_clear());
  const auto fresh=wtp_runtime_managed_output();CHECK(fresh&&fresh->reserve_stop(fresh->output));
  initial->release_configuration(); // A stale release cannot release a successor.
  CHECK(!management_reservation_clear());
  const auto stopped=wtp_runtime_managed_output();CHECK(stopped&&stopped->stop_reserved&&!stopped->reserve_configuration);
  fresh->release_stop();CHECK(management_reservation_clear());
  std::cout<<"PASS native management reservations, and stale-release fencing\n";
}catch(const std::exception& e){std::cerr<<e.what()<<'\n';return 1;}}
