#include "native_execution/inhibited_rf_engine.hpp"
#include "native_execution/job_service.hpp"

#include <cstdint>
#include <stdexcept>
#include <string>

using namespace wsprrypico::native_execution;

namespace {
class TestClock final : public Clock {
public:
    ClockSnapshot now{ClockState::Synchronized, 1'000'000'000'000ULL,
                      10'000'000'000ULL, 1000, 0, LeapState::Normal,
                      std::nullopt};
    ClockSnapshot snapshot() const override { return now; }
};

class TestIdentity final : public IdentitySource {
public:
    std::string new_boot_id() override { return std::string(32, 'a'); }
};

void require(bool condition, const char* message) {
    if (!condition) throw std::runtime_error(message);
}

} // namespace

int main() {
    TestClock clock;
    TestIdentity ids;
    InhibitedRfEngine engine;
    JobService service(clock, engine, ids);
    require(!service.status().output_active, "startup must inhibit output");
    service.poll();
    require(service.local_abort().ok, "local safety abort must succeed");
    require(service.local_abort().ok, "repeated local abort must remain safe");
    require(!service.status().output_active && !service.status().owner_id.has_value(),
            "local abort must leave inactive and unowned output");
}
