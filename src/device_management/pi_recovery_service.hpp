// SPDX-License-Identifier: MIT
#pragma once
#include "browser_api.hpp"
#include <atomic>
#include "pi_managed_startup.hpp"
namespace wsprrypi {
// Host startup state is supplied by the owning process, never inferred from a
// default configuration or from this read-only management service.
enum class PiHostReadiness {Starting,Ready,ConfigurationRecovery,StorageRecovery,OutputRecovery};
class PiRecoveryService {
public:
    using Observe=std::function<PiHostReadiness()>;
    PiRecoveryService(PiManagedStartup &,std::string self,std::string process_boot,Observe);
    void refresh_readiness();
    void publish_storage_hold();
    PicoHttpResponse handle(const BrowserRequest &,bool authorized_local);
private:
    nlohmann::json binding() const;
    struct RecoveryView {
        PiHostReadiness state{};
        std::string revision;
        nlohmann::json binding;
        std::shared_ptr<const ConfigIniDraftSnapshot> saved;
        bool installing{}, validated{}, rp1_onboard{};
        int web_port{}, socket_port{};
        bool operator==(const RecoveryView &) const = default;
        bool editable() const;
    };
    RecoveryView verified_view();
    PicoHttpResponse read_recovery();
    PicoHttpResponse render_recovery(const RecoveryView &, nlohmann::json known) const;
    PiManagedStartup &owner_;
    std::string self_,boot_,capability_revision_;
    Observe observe_;
    struct Readiness {
        PiHostReadiness state;
        bool editable;
        bool available;
    };
    std::atomic<Readiness> readiness_{{PiHostReadiness::Starting, false, false}};
    std::mutex mutex_;
    // Only GETs take this mutex. Writers and health checks never wait for rendering.
    std::mutex readers_;
    std::atomic<std::uint64_t> arrivals_{0};
    std::uint64_t verified_through_{}; // protected by config_update_mutex()
    std::optional<RecoveryView> cached_view_;
    PicoHttpResponse cached_document_;
};
} // namespace wsprrypi
