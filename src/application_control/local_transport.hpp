// SPDX-License-Identifier: MIT
#pragma once
#include "json.hpp"
#include <functional>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string>
#include <cstdint>
#ifndef _WIN32
#include <sys/types.h>
#endif
namespace wsprrypi {
#ifdef _WIN32
using LocalTransportDescriptor=std::intptr_t;
#else
using LocalTransportDescriptor=int;
#endif
enum class LocalPeer {Administrator,WebService};
enum class LocalOperation {SettingsRead,SettingsWrite,DiagnosticRead,RouteRead,ScheduleResume,ListenerRead,EventsRead,BrowserOpen,BrowserMessage,HttpOpen,HttpBody,HttpDispatch,HttpRead,HttpComplete,WebBootstrap,WebAttach,WebHeartbeat,BrowserCheck,RecoveryCapture,RecoveryObserve,RecoveryValidate,RecoveryPrepare,RecoveryReview,RecoveryCommand,RecoverySessionIssue};
enum class LocalChannel {Control,Events,Browser,Http,WebService,Recovery};
struct LocalRequest {
    LocalOperation operation;
    nlohmann::json arguments;
    // Set only by the verified server transport; never read from JSON.
    std::string transport_connection{};
    LocalTransportDescriptor transport_descriptor{-1};
    std::function<bool()> transport_alive{}; // Verified connection lifetime, never JSON.
};
enum class LocalRefusal {InvalidRequest,RevisionConflict,Busy,SetupRequired,StorageUnavailable};
// The handler may use this only for an admission refusal before mutation.
class LocalCommandRefused:public std::runtime_error {
public:
    explicit LocalCommandRefused(LocalRefusal value):std::runtime_error("Local command refused before mutation"),value_(value){}
    LocalRefusal reason() const noexcept{return value_;}
private:LocalRefusal value_;
};
// Peers are derived from the connected OS socket, never request JSON.
struct LocalTransportOptions {
    std::string directory;
#ifdef _WIN32
    std::wstring backend_sid,web_sid;
    LocalChannel channel{LocalChannel::Control};
    std::optional<std::wstring> administrator_sid{};
    bool allow_elevated_administrators{true};
#else
    uid_t backend_uid;
    uid_t web_uid;
    gid_t socket_group;
    LocalChannel channel{LocalChannel::Control};
    // Optional additional OS administrator, distinct from the backend owner.
    std::optional<uid_t> administrator_uid{};
#endif
};
class LocalControlError:public std::runtime_error {
public:
    enum class Code {Unavailable,Protocol,Unauthorized,UnknownOutcome};
    LocalControlError(Code);
    Code code() const noexcept{return code_;}
private:Code code_;
};
class LocalControlServer {
public:
    using Handler=std::function<nlohmann::json(LocalPeer,const LocalRequest &)>;
    using Disconnected=std::function<void(LocalPeer,const std::string &)>;
    LocalControlServer(LocalTransportOptions,std::string boot_id,Handler,Disconnected = {});
    ~LocalControlServer();
    LocalControlServer(const LocalControlServer &)=delete;
    LocalControlServer &operator=(const LocalControlServer &)=delete;
    void start();
    void stop() noexcept;
private:
    struct Impl;std::unique_ptr<Impl> impl_;
};
// Browser sessions retain one authenticated OS connection. Sequence numbers
// advance exactly once; reconnect never replays an earlier command.
class LocalControlConnection {
public:
    explicit LocalControlConnection(const LocalTransportOptions &);
    ~LocalControlConnection();
    LocalControlConnection(const LocalControlConnection &)=delete;
    nlohmann::json request(const LocalRequest &);
    const std::string &boot() const noexcept;
private:
    struct Impl;std::unique_ptr<Impl> impl_;
};
// One request per verified connection. No request, mutation, or Start replay.
nlohmann::json local_control_request(const LocalTransportOptions &,const LocalRequest &);
}
