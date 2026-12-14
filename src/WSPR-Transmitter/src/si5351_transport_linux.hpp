// SPDX-License-Identifier: MIT
#pragma once
#include "si5351_device.hpp"
#include "linux_i2c_bus.hpp"

namespace linux_i2c_bus {
class LinuxTransport final : public Si5351Transport {
public:
    LinuxTransport(Si5351Device::Config config, Device::Inventory inventory)
        : config_(std::move(config)), inventory_(std::move(inventory)) {}
    bool open() override {
        try {
            device_ = std::make_unique<linux_i2c_bus::Device>(config_.adapter_identity,config_.i2c_bus,config_.i2c_address,inventory_);
            diagnostic_ = "linux-i2c adapter " + (config_.adapter_identity.empty()
                ? "explicit bus " + std::to_string(config_.i2c_bus) : config_.adapter_identity);
            return true;
        } catch (const std::exception &error) { diagnostic_ = error.what(); return false; }
    }
    bool close() override {
        auto device = std::move(device_);
        return !device || device->close();
    }
    bool transaction(const std::function<bool()> &operation) override {
        if (!device_) { diagnostic_ = "I²C adapter is closed."; return false; }
        try {
            return device_->transaction(linux_i2c_bus::Clock::now() + std::chrono::milliseconds(100), operation);
        } catch (const std::exception &error) { diagnostic_ = error.what(); return false; }
    }
    std::ptrdiff_t write(const std::uint8_t *data, std::size_t size) override { return device_->write(data,size); }
    std::ptrdiff_t read(std::uint8_t *data, std::size_t size) override { return device_->read(data,size); }
    std::string diagnostic() const override { return diagnostic_; }
private:
    Si5351Device::Config config_;
    Device::Inventory inventory_;
    std::unique_ptr<Device> device_;
    std::string diagnostic_;
};
}
