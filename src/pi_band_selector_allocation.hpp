// SPDX-License-Identifier: MIT
#pragma once
#include "config_types.hpp"
#include "pi_band_selector_profile.hpp"
#if defined(__linux__)
#include "WSPR-Transmitter/src/linux_i2c_identity.hpp"
#include <fstream>
#include <algorithm>
#endif

namespace wsprrypi::pi_selector {
#if defined(__linux__)
// Device tree integers are big-endian cells, including phandles and GPIO IDs.
inline std::vector<std::uint32_t> property_cells(const std::filesystem::path &path) {
    std::ifstream file(path, std::ios::binary);
    if (!file) return {};
    std::vector<std::uint32_t> values;
    unsigned char bytes[4];
    while (file.read(reinterpret_cast<char *>(bytes),sizeof(bytes))) {
        require(values.size() < 256, "Unexpected I²C pin-control metadata length.");
        values.push_back((std::uint32_t(bytes[0]) << 24) | (std::uint32_t(bytes[1]) << 16) |
                         (std::uint32_t(bytes[2]) << 8) | bytes[3]);
    }
    require(file.eof() && file.gcount() == 0,"Incomplete I²C device-tree property.");
    return values;
}
inline void check_adapter_node(const std::filesystem::path &node, const std::filesystem::path &tree,
                               const ArgParserConfig &cfg) {
    const auto clocks = property_cells(node/"clock-frequency");
    if (!clocks.empty()) require(clocks.size()==1 && clocks.front()>0 && clocks.front()<=100000,
                                  "The selected adapter's configured clock exceeds the PCF8574 bus limit.");
    const auto handles = property_cells(node/"pinctrl-0");
    if (handles.empty()) return;
    std::error_code error;
    std::filesystem::recursive_directory_iterator iter(tree,std::filesystem::directory_options::skip_permission_denied,error), end;
    for (; !error && iter != end; iter.increment(error)) {
        if (iter->path().filename() != "phandle") continue;
        const auto id = property_cells(iter->path());
        if (id.size()!=1 || std::find(handles.begin(),handles.end(),id.front()) == handles.end()) continue;
        const auto group = iter->path().parent_path();
        auto pins = property_cells(group/"brcm,pins");
        // Newer pin controllers use generic NUL-separated pin names.
        std::ifstream names(group/"pins",std::ios::binary);
        for (std::string name; std::getline(names,name,'\0');) {
            if (!name.starts_with("gpio")) continue;
            std::uint32_t pin{};
            const auto end = name.data()+name.size();
            const auto parsed = std::from_chars(name.data()+4,end,pin);
            if (parsed.ec == std::errc{} && parsed.ptr == end) pins.push_back(pin);
        }
        for (const auto pin : pins) {
            const auto used = [pin](bool enabled,int assigned){return enabled && assigned >= 0 && unsigned(assigned)==pin;};
            require(!used(cfg.use_amp,cfg.amp_pin) && !used(cfg.use_led,cfg.led_pin) &&
                    !used(cfg.use_shutdown,cfg.shutdown_pin) &&
                    !used(cfg.transmit_backend==TransmitBackendKind::GPIO || cfg.transmit_backend==TransmitBackendKind::RP1_GPCLK,cfg.gpio_tx_pin),
                    "GPIO" + std::to_string(pin) + " is used by the selected I²C adapter.");
        }
    }
}
#endif
inline void check_allocation(const Json &selector, const Json &ptt, const ArgParserConfig &cfg) {
    const auto profile = decode(selector,ptt);
    if (profile.route != Route::I2c) return;
#if defined(__linux__)
    const auto inventory = linux_i2c_identity::discover();
    const auto resolved = linux_i2c_identity::resolve(inventory,profile.identity,profile.bus.value_or(-1));
    if (!resolved.error.empty()) {
        // A physically absent adapter permits offline editing. A known adapter
        // that cannot be uniquely or durably selected is an invalid candidate.
        const bool present = std::any_of(inventory.adapters.begin(),inventory.adapters.end(),[&](const auto &item) {
            return profile.identity.empty() ? item.bus == profile.bus : item.identity == profile.identity;
        });
        require(!present,resolved.error);
        return;
    }
    if (!resolved.adapter.usb_path.empty()) return;
    for (const auto &parent : {resolved.adapter.sysfs_path/"device",resolved.adapter.sysfs_path/"device"/"device"}) {
        std::error_code error;
        const auto node = std::filesystem::canonical(parent/"of_node",error);
        if (!error) {
            check_adapter_node(node,"/sys/firmware/devicetree/base",cfg);
            return;
        }
    }
#else
    (void)cfg;
#endif
}
} // namespace wsprrypi::pi_selector
