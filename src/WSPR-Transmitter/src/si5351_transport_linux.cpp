// SPDX-License-Identifier: MIT
#include "si5351_transport_linux.hpp"

std::shared_ptr<Si5351Transport> make_si5351_transport(const Si5351Device::Config &config) {
    return std::make_shared<linux_i2c_bus::LinuxTransport>(config, [] { return linux_i2c_identity::discover(); });
}
