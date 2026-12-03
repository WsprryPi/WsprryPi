/**
 * @file gpio_output.hpp
 * @brief Safe libgpiod-backed GPIO output helper.
 *
 * This project is is licensed under the MIT License. See LICENSE.md
 * for more information.
 *
 * Copyright © 2023-2026 Lee C. Bussy (@LBussy). All rights reserved.
 *
 * Permission is hereby granted, free of charge, to any person obtaining a copy
 * of this software and associated documentation files (the "Software"), to
 * deal in the Software without restriction, including without limitation the
 * rights to use, copy, modify, merge, publish, distribute, sublicense, and/or
 * sell copies of the Software, and to permit persons to whom the Software is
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

#ifndef GPIO_OUTPUT_HPP
#define GPIO_OUTPUT_HPP

#include <memory>
#include <optional>
#include <string>
#include <vector>

#include "backend_capabilities.hpp"
#if WSPRRYPI_ANCILLARY_GPIO
#include "gpio_include.hpp"
#include "gpio_line_resolver.hpp"
#endif

/**
 * @class GPIOOutput
 * @brief Simple resolver-backed GPIO output controller using libgpiod.
 *
 * This helper acquires one GPIO line, keeps it in a known inactive state
 * when enabled or released, and reports setup failures through
 * `lastError()`. Higher-level policy such as LED behavior, band selection,
 * or per-frequency selector ownership lives elsewhere.
 */
class GPIOOutput
{
public:
    struct TestEvent
    {
        std::string action;
        int pin = -1;
        bool active_high = true;
        bool logical_state = false;
    };

    /**
     * @brief Default constructor.
     *
     * Constructs an inactive GPIOOutput object.
     */
    GPIOOutput();

    /**
     * @brief Destructor.
     *
     * Releases the GPIO pin if it has been enabled.
     */
    ~GPIOOutput();

    /**
     * @brief Configures and enables a BCM GPIO pin for output.
     *
     * Resolves the configured BCM GPIO line at runtime, opens the matching GPIO
     * chip, and requests the resolved line through libgpiod.
     *
     * @param pin The GPIO pin number in BCM numbering.
     * @param active_high True for active-high operation (default), false for sink.
     * @return True if the pin was successfully configured; false otherwise.
     */
    bool enableGPIOPin(int pin, bool active_high = true);

    /**
     * @brief Disables the GPIO pin.
     *
     * Releases the line resource if it is currently in use.
     */
    void stop();

    /**
     * @brief Sets the GPIO output state.
     *
     * For an active-high pin, passing true sets the pin high; for an active-low
     * (sink) pin, the logic is inverted (i.e. passing true sets the pin low).
     *
     * @param state Desired logical state (true for active, false for inactive).
     * @return True if the state was successfully set; false otherwise.
     */
    bool toggleGPIO(bool state);
    bool isEnabled() const noexcept { return enabled_; }

    /**
     * @brief Returns the most recent GPIO setup error, if any.
     */
    const std::string &lastError() const noexcept { return last_error_; }

    static void setTestMode(bool enabled) noexcept;
    static bool testModeEnabled() noexcept;
    static void clearTestEvents() noexcept;
    static std::vector<TestEvent> testEvents();
    static std::optional<bool> testLogicalStateForPin(int pin) noexcept;

private:
    int pin_;
    bool active_high_;
    bool enabled_;
    bool last_logical_state_;
    std::string last_error_;
#if WSPRRYPI_ANCILLARY_GPIO
    ResolvedGPIOLine resolved_line_;

    // Using unique_ptr to manage the libgpiod chip.
    std::unique_ptr<gpiod::chip> chip_;
#if GPIOD_API_MAJOR >= 2
    // v2: request handle (no default ctor) — wrap in optional
    std::optional<gpiod::line_request> request_;
#else
    // v1: store the line by value.
    gpiod::line line_;
#endif
#endif

    // Helper to compute the physical state to write based on active configuration.
    int compute_physical_state(bool logical_state) const;
};

// Global instances for optional transmit-related GPIO outputs.
extern GPIOOutput ledControl;
extern GPIOOutput ampControl;

#endif // GPIO_OUTPUT_HPP
