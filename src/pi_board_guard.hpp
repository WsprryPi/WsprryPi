// SPDX-License-Identifier: MIT
#pragma once
#include <atomic>
#include <fstream>
#include <string>
#include <string_view>
#ifdef __linux__
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#endif

namespace wsprrypi::board {
enum class State { Normal, Changed, Unconfirmed, Unavailable };
inline std::atomic<State> state{State::Normal};
inline std::string serial, marker;
inline bool held() { return state.load() != State::Normal; }

inline bool valid(std::string_view id) {
    return id.size()==16 && id.find_first_not_of("0123456789abcdef")==id.npos &&
        id!="0000000000000000" && id!="ffffffffffffffff";
}
inline State compare(std::string_view current, std::string_view saved) {
    if (!valid(current)) return State::Unavailable;
    if (!valid(saved)) return State::Unconfirmed;
    return current==saved ? State::Normal : State::Changed;
}
inline bool compatible(int generation, std::string_view backend, int pin, bool present) {
    if (!present || generation<1 || generation>5) return false;
    if (backend=="si5351") return true;
    return (pin==4 || pin==20) && backend==(generation==5 ? "rp1-gpclk" : "gpio");
}
inline const char *status() {
    switch(state.load()) {
    case State::Changed: return "changed";
    case State::Unconfirmed: return "unconfirmed";
    case State::Unavailable: return "unavailable";
    default: return "normal";
    }
}
#ifdef __linux__
inline bool provider_present() {
    struct stat device{};
    return stat("/dev/rp1-route-admin",&device)==0 && S_ISCHR(device.st_mode);
}
inline std::string readSerial() {
    std::ifstream in("/proc/device-tree/serial-number",std::ios::binary);
    char bytes[18]{};
    in.read(bytes,sizeof bytes);
    if (in.bad() || (in.gcount()!=16 && !(in.gcount()==17 && bytes[16]==0))) return {};
    return std::string(bytes,16);
}
// This file belongs to the private, exclusively locked station generation.
// Publish only after the off-state configuration has committed.
inline bool publish(const std::string &path, const std::string &id) {
    if (!valid(id)) return false;
    auto tmp=path+".XXXXXX";
    int fd=mkstemp(tmp.data());
    if (fd<0) return false;
    bool ok=write(fd,id.data(),16)==16 && fsync(fd)==0;
    if (close(fd)!=0 || !ok || rename(tmp.c_str(),path.c_str())!=0) {
        unlink(tmp.c_str());
        return false;
    }
    int dir=open(path.substr(0,path.rfind('/')).c_str(),O_DIRECTORY|O_RDONLY|O_CLOEXEC);
    if (dir<0) return false;
    ok=fsync(dir)==0;
    close(dir);
    return ok;
}
inline void start(const std::string &directory, int generation, bool fresh) {
    marker=directory+"/confirmed-pi-serial";
    struct stat st{};
    const bool missing=lstat(marker.c_str(),&st)!=0 && errno==ENOENT;
    if (generation<1 && missing && access("/proc/device-tree",F_OK)!=0) {
#if !defined(__arm__) && !defined(__aarch64__)
        return;
#endif
    }
    serial=readSerial();
    state=State::Unavailable;
    if (!valid(serial) || generation<1 || generation>5) return;
    if (missing && fresh && publish(marker,serial)) { state=State::Normal;return; }
    std::string saved;
    if (!missing && S_ISREG(st.st_mode) && st.st_uid==geteuid() &&
        st.st_nlink==1 && (st.st_mode&077)==0 && st.st_size==16) {
        std::ifstream in(marker);
        std::getline(in,saved);
    }
    state=compare(serial,saved);
}
inline bool confirm() {
    if (state==State::Unavailable || serial!=readSerial() || !publish(marker,serial)) return false;
    state=State::Normal;
    return true;
}
#else
inline void start(const std::string &,int,bool) {}
inline bool confirm() { return false; }
inline bool provider_present() { return false; }
#endif
}
