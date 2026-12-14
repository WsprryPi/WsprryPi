/**
 * @file si5351_device.cpp
 * @brief Portable register access helper for Si5351 devices.
 *
 * Copyright © 2025 - 2026 Lee C. Bussy (@LBussy). All rights reserved.
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to deal
 * in the Software without restriction, including without limitation the rights
 * to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
 * copies of the Software, and to permit persons to whom the Software is
 * furnished to do so, subject to the following conditions:
 *
 * The above copyright notice and this permission notice shall be included in
 * all copies or substantial portions of the Software.
 *
 * THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
 * IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
 * FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
 * AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
 * LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
 * OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
 * SOFTWARE.
 */

#include "si5351_device.hpp"


#include <cerrno>
#include <cstring>
#include <mutex>
#include <sstream>
#include <string>
#include <utility>


namespace
{
    static constexpr std::uint8_t kOutputEnableRegister = 3;
    static constexpr std::uint8_t kClkControlBaseRegister = 16;
    static constexpr std::uint8_t kOutputDisableAll = 0xff;
    static constexpr std::uint8_t kDriveStrengthMask = 0x03;
    static constexpr std::uint8_t kCrystalLoadRegister = 183;

    static bool crystal_load_register_value(int capacitance_pf, std::uint8_t& value)
    {
        switch (capacitance_pf)
        {
            case 6: value = 0x52; return true;
            case 8: value = 0x92; return true;
            case 10: value = 0xD2; return true;
        }
        return false;
    }

    static bool output_index(
        Si5351Device::Output output,
        std::uint8_t& index)
    {
        switch (output)
        {
            case Si5351Device::Output::CLK0:
                index = 0;
                return true;
            case Si5351Device::Output::CLK1:
                index = 1;
                return true;
            case Si5351Device::Output::CLK2:
                index = 2;
                return true;
        }

        return false;
    }

    static bool drive_strength_bits(
        Si5351Device::DriveStrength strength,
        std::uint8_t& bits)
    {
        switch (strength)
        {
            case Si5351Device::DriveStrength::MA_2:
                bits = 0x00;
                return true;
            case Si5351Device::DriveStrength::MA_4:
                bits = 0x01;
                return true;
            case Si5351Device::DriveStrength::MA_6:
                bits = 0x02;
                return true;
            case Si5351Device::DriveStrength::MA_8:
                bits = 0x03;
                return true;
        }

        return false;
    }



}

/**
 * @brief Construct a device wrapper
 *
 * @param config Device access and reference configuration
 */
Si5351Device::Si5351Device(
    const Config& config,
    std::shared_ptr<Si5351Transport> adapter)
    : config_(config),
      adapter_(adapter ? std::move(adapter) : make_si5351_transport(config)),
      last_error_(),
      cache_valid_(256, false),
      cache_values_(256, 0)
{
    adapter_->configure(config.i2c_bus, config.i2c_address);
}

/**
 * @brief Destroy the device wrapper
 */
Si5351Device::~Si5351Device()
{
    close();
}

bool Si5351Device::open()
{
    std::lock_guard lock(device_mutex_);
    if (isOpen())
    {
        last_error_.clear();
        return true;
    }

    clearRegisterCacheLocked();

    if (!adapter_->open()) {
        setLastError("Open Si5351 transport failed.");
        return false;
    }
    open_ = true;

    last_error_.clear();
    return true;
}

bool Si5351Device::close()
{
    std::lock_guard lock(device_mutex_);
    const bool was_open = open_.exchange(false);
    clearRegisterCacheLocked();
    if (was_open && !adapter_->close()) {
        last_error_ += std::string(last_error_.empty() ? "" : "; ") + "Close Si5351 transport failed: " + adapter_->diagnostic() +
            "; cleanup failed; output state is unconfirmed.";
        return false;
    }
    return true;
}

bool Si5351Device::isOpen() const noexcept
{
    return open_;
}

bool Si5351Device::probe()
{
    std::uint8_t value = 0;
    return readRegister(kOutputEnableRegister, value);
}

bool Si5351Device::transaction(const std::function<bool()> &operation)
{
    std::lock_guard lock(device_mutex_);
    last_error_.clear();
    if (adapter_->transaction(operation)) return true;
    if (last_error_.empty()) setLastError("Si5351 adapter transaction refused.");
    return false;
}

bool Si5351Device::initialize()
{
    return transaction([&] {
        if (!isOpen())
        {
            setLastError("Cannot initialize Si5351 because I2C device is closed.");
            return false;
        }

        clearRegisterCacheLocked();

        std::uint8_t crystal_register_value = 0;
        if (config_.reference_source == ReferenceSource::CRYSTAL &&
            !crystal_load_register_value(
                config_.crystal_load_capacitance_pf, crystal_register_value))
        {
            setLastError("Si5351 crystal load capacitance must be 6, 8, or 10 pF.");
            return false;
        }

        if (!writeRegisterLocked(kOutputEnableRegister, kOutputDisableAll))
            return false;

        if (config_.reference_source == ReferenceSource::CRYSTAL &&
            !writeRegisterLocked(kCrystalLoadRegister, crystal_register_value))
            return false;

        last_error_.clear();
        return true;
    });
}

bool Si5351Device::disableAllOutputs()
{
    return writeRegister(kOutputEnableRegister, kOutputDisableAll);
}

bool Si5351Device::enableOutput(Output output)
{
    return transaction([&] {
        std::uint8_t index = 0;
        if (!output_index(output, index))
        {
            setLastError("Cannot enable unknown Si5351 output.");
            return false;
        }

        std::uint8_t value = 0;
        if (!readRegisterLocked(kOutputEnableRegister, value))
            return false;

        value &= static_cast<std::uint8_t>(~(1u << index));
        return writeRegisterLocked(kOutputEnableRegister, value);
    });
}

bool Si5351Device::disableOutput(Output output)
{
    return transaction([&] {
        std::uint8_t index = 0;
        if (!output_index(output, index))
        {
            setLastError("Cannot disable unknown Si5351 output.");
            return false;
        }

        std::uint8_t value = 0;
        if (!readRegisterLocked(kOutputEnableRegister, value))
            return false;

        value |= static_cast<std::uint8_t>(1u << index);
        return writeRegisterLocked(kOutputEnableRegister, value);
    });
}

bool Si5351Device::setDriveStrength(
    Output output,
    DriveStrength strength)
{
    return transaction([&] {
        std::uint8_t index = 0;
        if (!output_index(output, index))
        {
            setLastError("Cannot set drive strength for unknown Si5351 output.");
            return false;
        }

        std::uint8_t bits = 0;
        if (!drive_strength_bits(strength, bits))
        {
            setLastError("Cannot set unknown Si5351 drive strength.");
            return false;
        }

        const std::uint8_t address =
            static_cast<std::uint8_t>(kClkControlBaseRegister + index);

        std::uint8_t value = 0;
        if (!readRegisterLocked(address, value))
            return false;

        value = static_cast<std::uint8_t>(
            (value & static_cast<std::uint8_t>(~kDriveStrengthMask)) | bits);
        return writeRegisterLocked(address, value);
    });
}

bool Si5351Device::writeRegister(std::uint8_t address, std::uint8_t value)
{
    return transaction([&] { return writeRegisterLocked(address, value); });
}

bool Si5351Device::writeRegisterLocked(std::uint8_t address, std::uint8_t value)
{
    if (!isOpen())
    {
        setLastError("Cannot write Si5351 register because I2C device is "
                     "closed.");
        return false;
    }

    // Only stable clock controls may be elided. Reset and output-enable writes
    // are commands/safety operations and always reach the bus.
    if (config_.optimize_register_writes && config_.enable_register_cache &&
        address >= 16 && address <= 18 && cache_valid_[address] &&
        cache_values_[address] == value)
    {
        last_error_.clear();
        return true;
    }
    const std::uint8_t buffer[2] = {address, value};
    const auto written = adapter_->write(buffer, sizeof(buffer));
    if (written != static_cast<std::ptrdiff_t>(sizeof(buffer)))
    {
        std::ostringstream stream;
        stream << "Write Si5351 register 0x" << std::hex
               << static_cast<unsigned>(address) << " failed";
        if (written < 0)
            stream << ": " << std::strerror(errno);
        else
            stream << ": Short write.";
        setLastError(stream.str());
        return false;
    }

    updateRegisterCache(address, value);
    last_error_.clear();
    return true;
}

bool Si5351Device::readRegister(std::uint8_t address, std::uint8_t &value)
{
    return transaction([&] { return readRegisterLocked(address, value); });
}

bool Si5351Device::readRegisterLocked(std::uint8_t address, std::uint8_t &value)
{
    if (!isOpen())
    {
        setLastError("Cannot read Si5351 register because I2C device is "
                     "closed.");
        return false;
    }

    const auto address_written =
        adapter_->write(&address, sizeof(address));
    if (address_written != static_cast<std::ptrdiff_t>(sizeof(address)))
    {
        std::ostringstream stream;
        stream << "Select Si5351 register 0x" << std::hex
               << static_cast<unsigned>(address) << " failed";
        if (address_written < 0)
            stream << ": " << std::strerror(errno);
        else
            stream << ": Short write.";
        setLastError(stream.str());
        return false;
    }

    const auto bytes_read = adapter_->read(&value, sizeof(value));
    if (bytes_read != static_cast<std::ptrdiff_t>(sizeof(value)))
    {
        std::ostringstream stream;
        stream << "Read Si5351 register 0x" << std::hex
               << static_cast<unsigned>(address) << " failed";
        if (bytes_read < 0)
            stream << ": " << std::strerror(errno);
        else
            stream << ": Short read.";
        setLastError(stream.str());
        return false;
    }

    updateRegisterCache(address, value);
    last_error_.clear();
    return true;
}

std::size_t Si5351Device::writeGroupEnd(
    const std::vector<RegisterWrite>& writes, std::size_t begin)
{
    if (begin >= writes.size()) return writes.size();
    const auto address = writes[begin].address;
    // PLLA/B and MultiSynth0/1/2 each have eight contiguous parameter bytes.
    if (address < 26 || address > 65) return begin + 1;
    const unsigned block_end = 26 + ((address - 26) / 8 + 1) * 8;
    std::size_t end = begin + 1;
    while (end < writes.size() && writes[end].address == address + end - begin &&
        writes[end].address < block_end) ++end;
    return end;
}

bool Si5351Device::writeRegisters(const std::vector<RegisterWrite>& writes)
{
    return transaction([&] {
        for (std::size_t begin = 0; begin < writes.size();)
        {
            const std::size_t end = config_.optimize_register_writes
                ? writeGroupEnd(writes, begin) : begin + 1;
            if (end == begin + 1)
            {
                if (!writeRegisterLocked(writes[begin].address, writes[begin].value)) return false;
            }
            else
            {
                if (!isOpen()) { setLastError("Cannot write Si5351 block: device closed."); return false; }
                std::uint8_t buffer[9] = {writes[begin].address};
                for (std::size_t i = begin; i < end; ++i) buffer[i - begin + 1] = writes[i].value;
                const std::size_t size = end - begin + 1;
                const auto written = adapter_->write(buffer, size);
                if (written != static_cast<std::ptrdiff_t>(size))
                {
                    // Some bytes may have reached silicon. Never retry or trust cache.
                    setLastError("Si5351 parameter block write failed or was short.");
                    return false;
                }
                for (std::size_t i = begin; i < end; ++i)
                    updateRegisterCache(writes[i].address, writes[i].value);
            }
            begin = end;
        }
        last_error_.clear();
        return true;
    });
}

const Si5351Device::Config& Si5351Device::getConfig() const noexcept
{
    return config_;
}

void Si5351Device::clearRegisterCache()
{
    std::lock_guard lock(device_mutex_);
    clearRegisterCacheLocked();
}

void Si5351Device::clearRegisterCacheLocked()
{
    for (std::size_t i = 0; i < cache_valid_.size(); ++i)
    {
        cache_valid_[i] = false;
        cache_values_[i] = 0;
    }
}

std::string Si5351Device::getLastError() const
{
    std::lock_guard lock(device_mutex_);
    return last_error_;
}

void Si5351Device::updateRegisterCache(
    std::uint8_t address,
    std::uint8_t value)
{
    if (!config_.enable_register_cache)
        return;

    cache_valid_[address] = true;
    cache_values_[address] = value;
}

void Si5351Device::setLastError(const std::string& message)
{
    clearRegisterCacheLocked();
    last_error_ = message;
    const auto detail = adapter_->diagnostic();
    if (!detail.empty()) last_error_ += " " + detail;
}
