#include "pi_output_control.hpp"

#include <mutex>
#include <utility>

namespace {
std::mutex hooks_mutex;
PiOutputControlHooks hooks;
std::function<bool()> management_readiness;
std::function<void()> management_stopping;

template <typename Member> auto copy_hook(Member member) {
    std::lock_guard lock(hooks_mutex);
    return hooks.*member;
}
} // namespace

void set_pi_control_hooks(PiOutputControlHooks replacement) {
    std::lock_guard lock(hooks_mutex);
    hooks = std::move(replacement);
}

void clear_pi_control_hooks() {
    std::lock_guard lock(hooks_mutex);
    hooks = {};
}
bool wsprrypi::pi_external_output_admitted() noexcept {
    try{auto hook=copy_hook(&PiOutputControlHooks::external_output_admitted);return !hook||hook();}
    catch(...){return false;}
}
wsprrypi::ExternalReconcileResult wsprrypi::pi_reconcile_external_output(const ManagedOutput &expected) noexcept {
    try{auto hook=copy_hook(&PiOutputControlHooks::reconcile_external_output);
        return hook?hook(expected):ExternalReconcileResult::NotApplicable;
    }catch(...){return ExternalReconcileResult::Held;}
}
void set_pi_management_readiness(std::function<bool()> check,std::function<void()> stopping) {
    std::lock_guard lock(hooks_mutex);management_readiness=std::move(check);management_stopping=std::move(stopping);
}
void pi_management_stopping() noexcept {
    try{std::function<void()> stop;{std::lock_guard lock(hooks_mutex);stop=management_stopping;}if(stop)stop();}
    catch(...){}
}
bool pi_management_ready() noexcept {
    try{
        std::function<bool()> check;
        {std::lock_guard lock(hooks_mutex);check=management_readiness;}
        return !check||check();
    }catch(...){return false;}
}

bool pi_local_effective() noexcept {
    try {
        auto hook = copy_hook(&PiOutputControlHooks::local_effective);
        return !hook || hook();
    } catch (...) { return false; }
}

bool pi_begin_scheduled() noexcept {
    try {
        if(!pi_management_ready())return false;
        auto hook = copy_hook(&PiOutputControlHooks::begin_scheduled);
        return !hook || hook();
    } catch (...) { return false; }
}

bool pi_begin_test_tone() noexcept {
    try {
        if(!pi_management_ready())return false;
        auto hook = copy_hook(&PiOutputControlHooks::begin_test_tone);
        return !hook || hook();
    } catch (...) { return false; }
}

void pi_end_local(bool output_inactive) noexcept {
    try {
        auto hook = copy_hook(&PiOutputControlHooks::end_local);
        if (hook) hook(output_inactive);
    } catch (...) {}
}

void pi_config_transmit_committed(bool enabled) noexcept {
    try {
        auto hook = copy_hook(&PiOutputControlHooks::config_transmit_committed);
        if (hook) hook(enabled);
    } catch (...) {}
}

void pi_end_scheduled(bool output_inactive) noexcept {
    try {
        auto hook = copy_hook(&PiOutputControlHooks::end_scheduled);
        if (hook) hook(output_inactive);
    } catch (...) {}
}

bool pi_begin_configuration() noexcept {
    try {
        if(!pi_management_ready())return false;
        auto hook = copy_hook(&PiOutputControlHooks::begin_configuration);
        return !hook || hook();
    } catch (...) { return false; }
}

void pi_end_configuration() noexcept {
    try {
        auto hook = copy_hook(&PiOutputControlHooks::end_configuration);
        if (hook) hook();
    } catch (...) {}
}
