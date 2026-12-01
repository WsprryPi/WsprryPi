// SPDX-License-Identifier: MIT
#pragma once

#include "linux_i2c_identity.hpp"
#include <atomic>
#include <bitset>
#include <chrono>
#include <fcntl.h>
#include <functional>
#include <linux/i2c-dev.h>
#include <linux/i2c.h>
#include <map>
#include <memory>
#include <mutex>
#include <stdexcept>
#include <sys/file.h>
#include <sys/ioctl.h>
#include <sys/sysmacros.h>
#include <unistd.h>

namespace linux_i2c_bus {
using Clock = std::chrono::steady_clock;

// Each device uses its own open file description for I2C_SLAVE. A separate
// close-on-exec descriptor owns the cooperating processes' whole-adapter lock.
struct Descriptor {
    int fd = -1;
    Descriptor() = default;
    Descriptor(const Descriptor &) = delete;
    Descriptor &operator=(const Descriptor &) = delete;
    ~Descriptor() { close(); }
    bool close() {
        int old = std::exchange(fd, -1);
        return old < 0 || ::close(old) == 0;
    }
};
struct Adapter {
    explicit Adapter(linux_i2c_identity::Adapter selected) : binding(std::move(selected)) {}
    const linux_i2c_identity::Adapter binding;
    std::mutex claims_mutex;
    std::bitset<128> claims;
    Descriptor lease;
    std::timed_mutex transactions;
    std::atomic<bool> poisoned{false};
};

inline std::shared_ptr<Adapter> registry_entry(dev_t node, const linux_i2c_identity::Adapter &binding) {
    static std::map<dev_t,std::weak_ptr<Adapter>> entries;
    static std::mutex mutex;
    std::lock_guard lock(mutex);
    std::erase_if(entries, [](const auto &entry) { return entry.second.expired(); });
    if (auto existing = entries[node].lock()) {
        if (!(existing->binding == binding)) {
            existing->poisoned.store(true);
            throw std::runtime_error("I²C adapter binding changed while owned.");
        }
        return existing;
    }
    auto entry = std::make_shared<Adapter>(binding);
    entries[node] = entry;
    return entry;
}

class Device {
public:
    using Inventory = std::function<linux_i2c_identity::Inventory()>;
    Device(const std::string &identity, int bus, unsigned address,
           Inventory inventory = [] { return linux_i2c_identity::discover(); })
        : address_(address), identity_(identity), inventory_(std::move(inventory)) {
        if (address > 127) throw std::invalid_argument("Expected a seven-bit I²C address.");
        auto resolved = linux_i2c_identity::resolve(inventory_(), identity, bus);
        if (!resolved.error.empty()) throw std::runtime_error(resolved.error);
        const auto &binding = resolved.adapter;
        device_.fd = ::open(binding.node.c_str(), O_RDWR | O_CLOEXEC);
        struct stat info{};
        if (device_.fd < 0 || ::fstat(device_.fd,&info) || !S_ISCHR(info.st_mode) ||
            major(info.st_rdev) != 89 || minor(info.st_rdev) != static_cast<unsigned>(binding.bus))
            throw std::runtime_error("Selected I²C character device is unavailable.");
        adapter_ = registry_entry(info.st_rdev, binding);
        std::lock_guard claim(adapter_->claims_mutex);
        validate();
        if (adapter_->claims.test(address))
            throw std::runtime_error("I²C address already has a local owner.");
        if (adapter_->lease.fd < 0) {
            // Duplicate this open file description so the first device can
            // close before its siblings without releasing the flock.
            Descriptor lease;
            lease.fd = ::fcntl(device_.fd, F_DUPFD_CLOEXEC, 0);
            if (lease.fd < 0 || ::flock(lease.fd, LOCK_EX | LOCK_NB))
                throw std::runtime_error("Cannot acquire exclusive I²C adapter lease.");
            adapter_->lease.fd = std::exchange(lease.fd, -1);
        }
        unsigned long caps{};
        if (::ioctl(device_.fd, I2C_FUNCS, &caps) < 0 || !(caps & I2C_FUNC_I2C))
            throw std::runtime_error("I²C adapter lacks raw I²C transfer support.");
        if (::ioctl(device_.fd, I2C_SLAVE, address) < 0)
            throw std::runtime_error("I²C address is unavailable or owned by a kernel driver.");
        validate();
        adapter_->claims.set(address);
    }

    Device(const Device &) = delete;
    Device &operator=(const Device &) = delete;
    ~Device() { close(); }
    bool close() {
        if (!adapter_) return device_.close();
        auto adapter = std::move(adapter_);
        std::lock_guard claim(adapter->claims_mutex);
        const bool closed = device_.close();
        if (!closed) adapter->poisoned.store(true);
        adapter->claims.reset(address_);
        return closed;
    }

    template<class F> bool transaction(Clock::time_point deadline, F operation) {
        std::unique_lock<std::timed_mutex> guard(adapter_->transactions, std::defer_lock);
        if (!guard.try_lock_until(deadline)) throw std::runtime_error("I²C adapter transaction deadline elapsed.");
        validate();
        if (Clock::now() >= deadline) throw std::runtime_error("I²C operation missed its dispatch deadline.");
        return operation();
    }
    std::ptrdiff_t write(const std::uint8_t *data, std::size_t size, Clock::time_point deadline = Clock::time_point::max(),
                         const std::atomic<bool> *cancelled = nullptr) {
        validate();
        if ((cancelled && cancelled->load()) || Clock::now() >= deadline)
            throw std::runtime_error("I²C write expired or cancelled before dispatch.");
        const auto result = ::write(device_.fd,data,size);
        if (result != static_cast<std::ptrdiff_t>(size)) adapter_->poisoned.store(true);
        return result;
    }
    std::ptrdiff_t read(std::uint8_t *data, std::size_t size) {
        validate();
        const auto result = ::read(device_.fd,data,size);
        if (result != static_cast<std::ptrdiff_t>(size)) adapter_->poisoned.store(true);
        return result;
    }
    void validate() const {
        const auto &binding = adapter_->binding;
        const auto current = linux_i2c_identity::resolve(inventory_(), identity_, binding.bus);
        struct stat node{};
        if (!current.error.empty() || !(current.adapter == binding) ||
            ::fstat(device_.fd,&node) != 0 || !S_ISCHR(node.st_mode) ||
            major(node.st_rdev) != 89 || minor(node.st_rdev) != static_cast<unsigned>(binding.bus))
            adapter_->poisoned.store(true);
        if (adapter_->poisoned.load()) throw std::runtime_error("I²C binding or transfer state is uncertain. Reinitialize the adapter.");
    }
private:
    unsigned address_;
    std::string identity_;
    const Inventory inventory_;
    Descriptor device_;
    std::shared_ptr<Adapter> adapter_;
};
} // namespace linux_i2c_bus
