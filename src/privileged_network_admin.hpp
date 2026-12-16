#pragma once

#include "privileged_network_transaction.hpp"

#include <functional>
#include <mutex>
#include <optional>
#include <string>
#include <vector>

struct PrivilegedNetworkAdminPaths {
    std::string ini_file;
    std::string apache_policy_file =
#ifdef WSPRRYPI_PACKAGED
        "/etc/wsprrypi/apache-network-policy.conf";
#else
        "/usr/local/etc/wsprrypi-apache-network-policy.conf";
#endif
    std::string apache_control = "/usr/sbin/apache2ctl";
    std::string system_control = "/usr/bin/systemctl";
};

using PrivilegedNetworkCommandRunner =
    std::function<bool(const std::vector<std::string> &)>;
struct PrivilegedNetworkIniIO {
    std::function<std::optional<std::string>(const std::string &)> read;
    std::function<bool(const std::string &,const std::string &,const std::string &)> write;
};
struct PrivilegedNetworkSavedSetting {
    PrivilegedNetworkMode mode;
    std::string revision;
};
struct PrivilegedNetworkSettingsIO {
    std::function<std::optional<PrivilegedNetworkSavedSetting>()> read;
    std::function<std::optional<std::string>(const std::string &,PrivilegedNetworkMode)> write;
};

[[nodiscard]] std::optional<std::string> read_text_file(
    const std::string &path);
[[nodiscard]] std::optional<std::string> render_privileged_network_ini(
    const std::string &existing, const std::string &value);
[[nodiscard]] std::optional<std::string> read_privileged_network_ini_value(
    const std::string &contents);
[[nodiscard]] PrivilegedNetworkModeParseResult parse_privileged_network_ini_mode(
    const std::string &contents);
[[nodiscard]] bool write_text_file_atomically(
    const std::string &path, const std::string &contents);
[[nodiscard]] bool run_privileged_network_command(
    const std::vector<std::string> &arguments);

class PrivilegedNetworkAdmin {
public:
    explicit PrivilegedNetworkAdmin(
        PrivilegedNetworkAdminPaths paths,
        PrivilegedNetworkCommandRunner runner = run_privileged_network_command,
        PrivilegedNetworkIniIO ini_io = {},
        PrivilegedNetworkSettingsIO settings_io = {});

    [[nodiscard]] PrivilegedNetworkTransactionSnapshot status();
    [[nodiscard]] PrivilegedNetworkTransactionResult apply(
        const std::optional<std::string> &requested_value);

private:
    [[nodiscard]] PrivilegedNetworkTransactionSnapshot snapshot() const;
    [[nodiscard]] bool validate_apache_candidate(const std::string &policy) const;
    std::optional<std::string> read_application_ini() const;
    bool write_application_ini(const std::string &);

    PrivilegedNetworkAdminPaths paths_;
    PrivilegedNetworkCommandRunner runner_;
    PrivilegedNetworkIniIO ini_io_;
    PrivilegedNetworkSettingsIO settings_io_;
    mutable std::mutex mutex_;
};
