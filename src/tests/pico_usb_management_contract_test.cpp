// SPDX-License-Identifier: MIT
#include "firmware_mutation.hpp"
#include "device_management/usb_management.hpp"
#include "device_management/browser_api.hpp"
#include "privileged_network_policy.hpp"
#include <deque>
#include <limits>
#include <iostream>
using namespace wsprrypi;
using Json=nlohmann::json;
#define CHECK(x) do { if (!(x)) throw std::runtime_error("line "+std::to_string(__LINE__)+": " #x); } while(false)
namespace {
struct Device : byte_stream::ByteStream {
  std::vector<std::uint8_t> input;
  std::deque<std::uint8_t> output;
  std::vector<Json> operations;
  bool bad_boot{}, drop{}, closed{}, duplicate{};
  unsigned mutations{}, acks{};
  std::function<void(const Json &)> on_request;
  std::size_t chunk{3};
  Json time_result{{"accepted",true},{"selected",true},{"source","controller"},{"uncertainty_ns","1000000"},{"age_ns","0"}};
  Json time_sample{{"sample","token"},{"monotonic_ns","1000000000"}};
  Json target{{"scope","member"},{"device_id",std::string(32,'a')},{"boot_id",std::string(32,'b')}};
  void respond(const Json &request) {
    operations.push_back(request);
    if(on_request)on_request(request);
    if(drop)return;
    const auto operation=request.at("operation").get<std::string>();
    if(operation=="ack")++acks;
    std::string body="{}";
    if(operation=="hello")body=Json{{"schema","usb-management-discovery/1"},{"product","WsprryPico"}}.dump();
    if(operation=="request") {
      if(request.at("method")!="GET")++mutations;
      if(request.at("path")=="/api/usb/v1/time/sample")body=time_sample.dump();
      if(request.at("path")=="/api/usb/v1/time/submit")body=time_result.dump();
    }
    auto binding=target;if(bad_boot)binding["boot_id"]=std::string(32,'c');
    auto text=Json{{"schema","usb-management/1"},{"id",request.at("id")},{"status",200},
      {"session",std::string(32,'f')},{"target",binding},{"body",body},{"etag","\"r1\""},{"delivery_required",operation=="request"}}.dump();
    if(duplicate)text.insert(1,"\"id\":0,");
    std::vector<std::uint8_t> frame{'U','M','P','1',std::uint8_t(text.size()>>24),std::uint8_t(text.size()>>16),std::uint8_t(text.size()>>8),std::uint8_t(text.size())};
    frame.insert(frame.end(),text.begin(),text.end());output.insert(output.end(),frame.begin(),frame.end());
  }
  byte_stream::IoResult write(std::span<const std::uint8_t> bytes) override {
    auto n=std::min(chunk,bytes.size());input.insert(input.end(),bytes.begin(),bytes.begin()+n);
    if(input.size()>=8) {
      const auto length=(std::uint32_t(input[4])<<24)|(std::uint32_t(input[5])<<16)|(std::uint32_t(input[6])<<8)|input[7];
      if(input.size()==8+length){auto request=Json::parse(input.begin()+8,input.end());input.clear();respond(request);}
    }
    return {byte_stream::IoState::Progress,n};
  }
  byte_stream::IoResult read(std::span<std::uint8_t> bytes) override {
    auto n=std::min({chunk,bytes.size(),output.size()});
    for(std::size_t i=0;i<n;++i){bytes[i]=output.front();output.pop_front();}
    return {n?byte_stream::IoState::Progress:byte_stream::IoState::WouldBlock,n};
  }
  void close() noexcept override {closed=true;}
};
}
int main() {
 try {
  std::uint64_t now{}; Device device; bool cancelled=false;
  UsbManagementClient client(device,[&]{return now;},[&](unsigned n){now+=n;},[&]{return cancelled;});
  CHECK(client.hello(std::string(32,'a')));
  CHECK(client.connection_generation()>0);
  CHECK(client.request("/api/control/v1/hostname","GET").status==200 && device.acks==1);
  CHECK(device.operations[1].at("target")==device.target && device.operations[2].at("operation")=="ack");
  CHECK(client.request("/api/usb/v1/wifi","DELETE","{}","\"r1\"").status==200 && device.mutations==1);
  {
    const auto operations=device.operations.size();unsigned admissions=0;
    {
      FirmwareMutation late(+[]() noexcept{return true;});
      CHECK(client.request("/api/usb/v1/wifi","DELETE","{}","\"r1\"").status==409);
      CHECK(device.operations.size()==operations && device.input.empty() && client.connected());
    }
    const auto cancelled=client.request_guarded("/api/usb/v1/wifi","DELETE","{}","\"r1\"",1000,
      [&]()->std::optional<PiPairMutationGuard>{++admissions;return {};},[]{return true;});
    CHECK(cancelled.status==409&&admissions==0&&device.operations.size()==operations&&device.input.empty()&&client.connected()&&!device.closed);
    const auto refused=client.request_guarded("/api/usb/v1/wifi","DELETE","{}","\"r1\"",1000,[&]()->std::optional<PiPairMutationGuard>{++admissions;return {};});
    CHECK(refused.status==409&&Json::parse(refused.body)["error"]["code"]=="unauthorized");
    CHECK(admissions==1&&device.operations.size()==operations&&device.input.empty()&&device.mutations==1&&client.connected()&&!device.closed);
    CHECK(client.request_guarded("/api/usb/v1/wifi","DELETE","{}","\"r1\"",1000,{}).status==409&&device.operations.size()==operations);
    const auto failed=client.request_guarded("/api/usb/v1/wifi","DELETE","{}","\"r1\"",1000,[]()->std::optional<PiPairMutationGuard>{throw std::runtime_error("fixture guard unavailable");});
    CHECK(failed.status==409&&device.operations.size()==operations&&client.connected());
    // Read-only negotiation has no settings mutation guard or save effect.
    CHECK(client.request_guarded("/api/control/v1/hostname","GET","","",1000,[&]()->std::optional<PiPairMutationGuard>{++admissions;return {};}).status==200);
    CHECK(admissions==1&&device.mutations==1);
  }
  unsigned observations{};
  CHECK(client.synchronize([&]{++observations;return HostUtcObservation{true,observations*1000000ULL,1700000000000000000ULL+observations*1000000ULL,200000};}));
  auto last=device.operations[device.operations.size()-2];auto time=Json::parse(last.at("body").get<std::string>());
  CHECK(std::stoull(time.at("uncertainty_ns").get<std::string>())==800000ULL && time.at("leap")=="normal");
  CHECK(client.observation().at("time").at("sample_round_trip_ns")=="1000000");
  CHECK(client.observation().at("time").at("host_uncertainty_ns")=="200000");
  const auto qualified=[] {return HostUtcObservation{true,1000000000,1700000000000000000,200000};};
  for(const auto source:{"gps","sntp"}) {
    Device peer;peer.time_result["accepted"]=false;peer.time_result["selected"]=false;peer.time_result["source"]=source;
    UsbManagementClient checked(peer,[&]{return now;},[&](unsigned n){now+=n;});CHECK(checked.hello(""));
    CHECK(!checked.synchronize(qualified));
    CHECK(checked.observation().at("time").at("selected_source")==source);
  }
  for(unsigned fault=0;fault<7;++fault) {
    Device peer;
    if(fault==0)peer.time_result.erase("age_ns");
    if(fault==1)peer.time_result["extra"]=true;
    if(fault==2)peer.time_result["source"]="unknown";
    if(fault==3)peer.time_result["selected"]=false;
    if(fault==4)peer.time_result["accepted"]="true";
    if(fault==5)peer.time_result["uncertainty_ns"]="18446744073709551616";
    if(fault==6)peer.time_result["age_ns"]="01";
    UsbManagementClient checked(peer,[&]{return now;},[&](unsigned n){now+=n;});CHECK(checked.hello(""));
    CHECK(!checked.synchronize(qualified));CHECK(checked.observation().at("time").at("reason")=="invalid_time_exchange");
  }
  for(unsigned fault=0;fault<4;++fault) {
    Device peer;
    if(fault==0)peer.time_sample.erase("sample");
    if(fault==1)peer.time_sample["extra"]=true;
    if(fault==2)peer.time_sample["sample"]="";
    if(fault==3)peer.time_sample["monotonic_ns"]=1000000000;
    UsbManagementClient checked(peer,[&]{return now;},[&](unsigned n){now+=n;});CHECK(checked.hello(""));
    CHECK(!checked.synchronize(qualified));CHECK(peer.mutations==0);
  }

  // A delayed delivery ACK is outside the device-sample bracket. It must
  // neither bias the UTC midpoint nor inflate the transfer uncertainty.
  for (const std::uint64_t duration : {1ULL,100001ULL,1000000ULL,100000000ULL}) {
    Device peer;std::uint64_t mono=1000000000ULL;unsigned reads=0;
    UsbManagementClient timed(peer,[&]{return mono/1000000;},[&](unsigned n){mono+=n*1000000ULL;});
    CHECK(timed.hello(""));
    peer.on_request=[&](const Json &r){if(r.at("operation")=="ack")mono+=200000000ULL;};
    CHECK(timed.synchronize([&]{
      if(reads++==1)mono+=duration;
      return HostUtcObservation{true,mono,1700000000000000000ULL+mono,200000ULL};
    }));
    CHECK(reads==3);
    const auto report=timed.observation().at("time");
    CHECK(report.at("sample_ack_ms")=="200");
    CHECK(report.at("sample_round_trip_ns")==std::to_string(duration));
    auto submit=Json::parse(peer.operations[peer.operations.size()-2].at("body").get<std::string>());
    const auto bound=std::stoull(submit.at("uncertainty_ns").get<std::string>());
    const auto center=std::stoull(submit.at("utc_ns").get<std::string>());
    CHECK(bound==300000ULL+duration/2+duration%2);
    // Both extremes are possible: all request delay or all reply delay.
    // Neither case relies on half the *one-way* delay being symmetric.
    const auto left=1700000001000000000ULL,right=left+duration;
    CHECK(center>=left && center<=right);
    CHECK(center-left<=bound && right-center<=bound);
    CHECK((bound<=1000000ULL)==(duration<=1000000ULL));
  }
  // Clock steps, regressions, huge host error and unqualified second samples
  // remain refusals and must never submit a time update.
  for (unsigned failure=0;failure<8;++failure) {
    Device peer;unsigned reads=0;
    UsbManagementClient timed(peer,[&]{return now;},[&](unsigned n){now+=n;});
    CHECK(timed.hello(""));
    CHECK(!timed.synchronize([&]{
      const auto index=reads++;const bool second=index==1;
      HostUtcObservation v{true,1000000000ULL+index*100000ULL,1700000001000000000ULL+index*100000ULL,200000ULL};
      if(failure==0 && second)v.utc_ns+=2000000;
      if(failure==1 && second)v.monotonic_ns=0;
      if(failure==2)v.uncertainty_ns=std::numeric_limits<std::uint64_t>::max();
      if(failure==3 && second)v.qualified=false;
      if(failure==4 && second)v.utc_ns=0;
      if(failure==5 && index==2)v.utc_ns+=2000000ULL;
      if(failure==6 && index==2)v.qualified=false;
      if(failure==7 && index==2)v.monotonic_ns=0;
      return v;
    }));
    CHECK(peer.mutations==0);
  }

  Device no_ack;unsigned sample_reads=0;
  UsbManagementClient unconfirmed(no_ack,[&]{return now;},[&](unsigned n){now+=n;});
  CHECK(unconfirmed.hello(""));
  no_ack.on_request=[&](const Json &r){if(r.at("operation")=="ack")no_ack.drop=true;};
  CHECK(!unconfirmed.synchronize([&]{++sample_reads;return HostUtcObservation{true,sample_reads*100000ULL,1700000000000000000ULL+sample_reads*100000ULL,200000ULL};}));
  CHECK(no_ack.closed && no_ack.mutations==0 && sample_reads==2);
  CHECK(!client.synchronize([]{return HostUtcObservation{};}));
  CHECK(client.observation().at("time").at("reason")=="host_utc_unqualified");
  const auto before=device.operations.size(); cancelled=true;
  CHECK(client.request("/api/control/v1/hostname","GET").status==503 && device.closed && device.operations.size()==before);
  // Cancellation of a silent endpoint must end before the ten-second deadline.
  Device silent; cancelled=false;
  UsbManagementClient bounded(silent,[&]{return now;},[&](unsigned n){now+=n;if(now%100000>=7)cancelled=true;},[&]{return cancelled;});
  CHECK(bounded.hello(std::string(32,'a')));silent.drop=true;const auto cancel_start=now;
  cancelled=false;
  CHECK(bounded.request("/api/control/v1/status","GET").status==503 && now-cancel_start<=7 && silent.closed);
  cancelled=false;
  Device wrong;UsbManagementClient rejected(wrong,[&]{return now;},[&](unsigned n){now+=n;});
  CHECK(!rejected.hello(std::string(32,'d')) && wrong.closed);
  Device replay;UsbManagementClient bound(replay,[&]{return now;},[&](unsigned n){now+=n;});
  CHECK(bound.hello(std::string(32,'a')));replay.bad_boot=true;
  CHECK(bound.request("/api/usb/v1/wifi","PUT","{}","\"r1\"").status==503 && replay.mutations==1 && replay.acks==0);
  CHECK(bound.request("/api/usb/v1/wifi","PUT","{}","\"r1\"").status==409 && replay.mutations==1);
  Device repeated;repeated.duplicate=true;UsbManagementClient strict(repeated,[&]{return now;},[&](unsigned n){now+=n;});
  CHECK(!strict.hello(""));
  Device stalled;stalled.drop=true;UsbManagementClient timeout(stalled,[&]{return now;},[&](unsigned n){now+=n;});
  const auto start=now;CHECK(!timeout.hello("") && now-start==2000 && stalled.closed);
  Device short_wait;short_wait.drop=true;
  UsbManagementClient remaining(short_wait,[&]{return now;},[&](unsigned n){now+=n;});
  const auto short_start=now;
  CHECK(!remaining.hello("",7) && now-short_start==7 && short_wait.closed);
  unsigned writes{};std::string selection="selection1";
  DeviceBrowserApi api([]{return Json::object();},[&](auto resource,auto method,auto,auto,auto) {
    if(resource=="member/management")return PicoHttpResponse{200,Json{{"carrier","usb_physical"},{"selection_id",selection}}.dump(),{}};
    if(method!="GET")++writes;
    return PicoHttpResponse{200,R"({"contract":"Wsprry-Control/1"})","\"r1\""};
  });
  for(const auto resource:{"wifi","hostname"}) {
    const std::string path="/api/control/v1/member/"+std::string(resource);
    CHECK(classify_privileged_http_operation("GET",path)==PrivilegedOperationClass::protected_operation);
    CHECK(api.handle({"PUT",path,R"({"contract":"Wsprry-Control/1"})","\"r1\"",false}).status==403);
    CHECK(api.handle({"PUT",path,R"({"contract":"Wsprry-Control/1"})","\"r1\"",true}).status==428);
    CHECK(api.handle({"GET",path,{},{},false}).status==200);
    CHECK(api.handle({"PUT",path,R"({"contract":"Wsprry-Control/1"})","\"r1\"",true}).status==200);
    CHECK(api.handle({"PUT",path,R"({"contract":"Wsprry-Control/1"})","\"r1\"",true}).status==428);
  }
  CHECK(api.handle({"GET","/api/control/v1/member/wifi",{},{},false}).status==200);selection="selection2";
  CHECK(api.handle({"DELETE","/api/control/v1/member/wifi",R"({"contract":"Wsprry-Control/1"})","\"r1\"",true}).status==409 && writes==2);
  CHECK(classify_privileged_http_operation("DELETE","/api/control/v1/member/wifi")==PrivilegedOperationClass::protected_operation);
  CHECK(classify_privileged_http_operation("DELETE","/api/control/v1/member/hostname")==PrivilegedOperationClass::reject);
  CHECK(classify_privileged_http_operation("GET","/api/control/v1/member/progress")==PrivilegedOperationClass::protected_operation);
  CHECK(classify_privileged_http_operation("POST","/api/control/v1/member/progress/apply")==PrivilegedOperationClass::protected_operation);
  CHECK(api.handle({"POST","/api/control/v1/member/progress/update",R"({"contract":"Wsprry-Control/1"})","\"r1\"",true}).status==428);
  CHECK(api.handle({"GET","/api/control/v1/member/progress",{},{},false}).status==200);
  CHECK(api.handle({"POST","/api/control/v1/member/progress/update",R"({"contract":"Wsprry-Control/1"})","\"r1\"",true}).status==200);
  CHECK(api.handle({"POST","/api/control/v1/member/progress/apply",R"({"contract":"Wsprry-Control/1"})","\"r1\"",true}).status==428);
  {
    Device accepted;bool stop=false;UsbManagementClient observed(accepted,[&]{return now;},[&](unsigned n){now+=n;});
    CHECK(observed.hello(std::string(32,'a')));
    accepted.on_request=[&](const Json &request){if(request["operation"]=="request"&&request["method"]=="PUT")stop=true;};
    const auto unknown=observed.request("/api/control/v1/hostname","PUT","{}","\"r1\"",1000,[&]{return stop;});
    CHECK(unknown.status==503&&Json::parse(unknown.body)["error"]["code"]=="management_outcome_unknown");
    CHECK(accepted.mutations==1&&accepted.acks==0&&accepted.closed&&!observed.connected());
  }
  {
    Device first,second;UsbManagementClient a(first,[&]{return now;},[&](unsigned n){now+=n;});
    CHECK(a.hello(std::string(32,'a')));const auto original=a.connection_generation();
    // Identical device, boot and artificial Pico session must still be a new
    // local transport establishment, including after client reconstruction.
    CHECK(a.hello(std::string(32,'a'))&&a.connection_generation()>original);
    UsbManagementClient b(second,[&]{return now;},[&](unsigned n){now+=n;});CHECK(b.hello(std::string(32,'a'))&&b.connection_generation()>a.connection_generation());
    b.close();CHECK(b.connection_generation()==0);
  }
  std::cout<<"USB management framing, ACK, identity, replay refusal, time bounds, cancellation, deadline and browser revision guards passed\n";
 } catch(const std::exception &e){std::cerr<<e.what()<<'\n';return 1;}
}
