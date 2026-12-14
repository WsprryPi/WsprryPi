// SPDX-License-Identifier: MIT
// Actual host routes and native runtime; all output is explicitly simulated.
#include "arg_parser.hpp"
#include "application_storage/application_state.hpp"
#include "config_handler.hpp"
#include "runtime_config_bridge.hpp"
#include "version.hpp"
#include "web_server_routes.hpp"
#include "httplib.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <thread>
#include <unistd.h>
#include <sys/stat.h>
using namespace wsprrypi;
#define CHECK(x) do{if(!(x))throw std::runtime_error(std::string(#x)+" at "+std::to_string(__LINE__));}while(false)
int main(int,char**){
 try{
  char pattern[]="/tmp/host-configuration-http-XXXXXX";CHECK(mkdtemp(pattern));
  const std::string root=pattern,ini=root+"/station.ini";
  struct Cleanup{std::string path;~Cleanup(){std::filesystem::remove_all(path);}}cleanup{root};
  {std::ofstream initial(ini);initial<<"[Security]\nPrivileged Network Safety = enforced\n";}
  CHECK(chmod(ini.c_str(),0600)==0);
  init_default_config();config.use_ini=true;config.ini_filename=ini;iniFile.set_filename(ini);
  config.transmit_backend=TransmitBackendKind::SIMULATED;config.simulated_backend_override=true;config.transmit=false;
  config.use_led=config.use_amp=config.use_shutdown=false;
  config.callsign="AA0NT";config.grid_square="EM18";config.power_dbm=20;config.frequencies="20m";
  resolve_backend_specific_config(config);config_to_json();
  const auto state=root+"/state";CHECK(mkdir(state.c_str(),0700)==0);
  auto database=std::make_shared<SqliteStateStore>(state,std::string(32,'a'),StateRole::Pi,StateOpen::CreateNew);
  database->commit("0",{{StateRecord::Configuration,encode_persistent_configuration(jConfig,{},StateRole::Pi)}});
  ApplicationStateSelection selected(database);
  config.ini_filename=application_configuration_namespace();config_to_json();
  set_config_persistence_owner([&](const auto &source,const auto &persist){
   const auto snapshot=database->snapshot();
   database->commit(snapshot.revision,{{StateRecord::Configuration,database_configuration_after_image(source)}});persist();
  },[](const auto &){},[](const auto &,const auto &){throw std::logic_error("Unused test owner");});
  struct ClearOwner{~ClearOwner(){set_config_persistence_owner({},{},{});}}clear_owner;
  set_hardware_platform_detection_enabled(false);
  CHECK(get_raspberry_pi_generation()==-1);
  set_raspberry_pi_generation_override_for_test(4);
  CHECK(get_raspberry_pi_generation()==4&&platform_supports_gpio_clock_transmission());
  clear_raspberry_pi_generation_override_for_test();
  CHECK(get_raspberry_pi_generation()==-1);
  set_patch_all_from_web_runtime_apply_suppressed_for_test(true);
  httplib::Server server;web_server_routes::register_control(server,[](httplib::Response&){});
  const int port=server.bind_to_any_port("127.0.0.1");CHECK(port>0);
  std::thread thread([&]{server.listen_after_bind();});
  struct Stop{httplib::Server& server;std::thread& thread;~Stop(){server.stop();thread.join();}}stop{server,thread};
  httplib::Client client("127.0.0.1",port);client.set_read_timeout(10,0);
  const std::string authority="127.0.0.1:"+std::to_string(port);
  const httplib::Headers read{{"Host",authority}};
  const auto before=client.Get("/api/control/v1/host/config",read);CHECK(before&&before->status==200);
  const auto revision=before->get_header_value("ETag");CHECK(!revision.empty());
  httplib::Headers write{{"Host",authority},{"Origin","http://"+authority},{"X-WsprryPico-Request","1"},{"If-Match",revision}};
  const auto saved=client.Put("/api/control/v1/host/config",write,R"({"CW":{"Fade Shape":"raised_cosine","Fade In Ms":25,"Fade Out Ms":40,"Fade Slice Ms":7}})","application/json");
  CHECK(saved&&saved->status==200&&saved->get_header_value("ETag")!=revision);
  const auto stale=client.Put("/api/control/v1/host/config",write,"{}","application/json");CHECK(stale&&stale->status==412);
  write.erase("If-Match");CHECK(client.Put("/api/control/v1/host/config",write,"{}","application/json")->status==428);
  write.erase("Origin");CHECK(client.Put("/api/control/v1/host/config",write,"{}","application/json")->status==403);
  RuntimeConfigCandidate restored;prepare_runtime_config_candidate(config.ini_filename,restored);
  CHECK(restored.valid);
  CHECK(restored.normalized_config.cw_fade_in_ms==25&&restored.normalized_config.cw_fade_out_ms==40);
  CHECK(database_configuration_input().settings.configuration["CW"]["Fade In Ms"]==25);
  CHECK(!std::filesystem::exists(config.ini_filename));
  std::ifstream original(ini);CHECK(std::string((std::istreambuf_iterator<char>(original)),{})=="[Security]\nPrivileged Network Safety = enforced\n");
  std::cout<<"PASS production host configuration, request preconditions, and SQLite-only settings persistence\n";
 }catch(const std::exception& error){std::cerr<<error.what()<<'\n';return 1;}
}
