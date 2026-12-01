// SPDX-License-Identifier: MIT
// Real file descriptions and advisory locks, with only device identity and
// adapter ioctl responses substituted. No transmitter character node is opened.
#include "WSPR-Transmitter/src/si5351_transport_linux.hpp"
#include "si5351_inventory_process.hpp"
#include "json.hpp"
#include <cassert>
#include <cstdarg>
#include <future>
#include <sys/wait.h>

using namespace std::chrono_literals;
namespace {
std::string root;
unsigned long replacement = 1;
bool fail_capabilities = false;
linux_i2c_identity::Inventory inventory() {
    linux_i2c_identity::Inventory result;
    for (int bus : {71,72}) {
        linux_i2c_identity::Adapter item;
        item.bus=bus;
        item.node=root+"/"+std::to_string(bus);
        item.sysfs_path=item.node;item.sys_inode=replacement;
        item.identity="usb:04d8:1234:serial:"+std::to_string(bus);
        result.adapters.push_back(item);
    }
    return result;
}
template<class F> bool refuses(F f) {
    try { f(); } catch(const std::exception &) { return true; }
    return false;
}
}
extern "C" int __real_fstat(int, struct stat *);
extern "C" int __wrap_fstat(int fd,struct stat *st) {
    if (__real_fstat(fd,st)) return -1;
    for (const auto &item:inventory().adapters) {
        struct stat real{};
        if (::stat(item.node.c_str(),&real)==0 && real.st_ino==st->st_ino && real.st_dev==st->st_dev) {
            st->st_mode=S_IFCHR|0600;st->st_rdev=makedev(89,item.bus);break;
        }
    }
    return 0;
}
extern "C" int __wrap_ioctl(int, unsigned long request, ...) {
    if(request==I2C_FUNCS) {
        va_list args;va_start(args,request);
        *va_arg(args,unsigned long*)=fail_capabilities ? 0 : I2C_FUNC_I2C;
        va_end(args);return 0;
    }
    return request==I2C_SLAVE ? 0 : -1;
}
// The inventory executable links this factory in place of physical discovery.
std::shared_ptr<Si5351Transport> make_si5351_transport(const Si5351Device::Config &cfg) {
    return std::make_shared<linux_i2c_bus::LinuxTransport>(cfg,inventory);
}
int main(int argc,char **argv) {
    using Device=linux_i2c_bus::Device;
    using Clock=linux_i2c_bus::Clock;
    if (argc > 2) {
        root = argv[1];
        // Only this fixture factory is linked. Both adapter descriptors resolve
        // to the temporary ordinary files made by the parent of this process.
        unsetenv("WSPRRYPI_DISABLE_HARDWARE_ACCESS");
        return si5351_inventory_process::helper_main(argc-1,argv+1).value_or(2);
    }
    char tmp[]="/tmp/pi-selector-lease-XXXXXX";
    root=::mkdtemp(tmp);
    for(const auto &item:inventory().adapters) std::ofstream(item.node).write("xx",2);
    {
        Device selector("",71,0x20,inventory), rf(inventory().adapters[0].identity,-1,0x60,inventory);
        assert(refuses([]{Device duplicate("",71,0x20,inventory);}));
        const auto binary = std::filesystem::canonical(argv[0]).string();
        const auto reply = si5351_inventory_process::run(
            {binary,root,"--internal-si5351-inventory","71","25000000","96"});
        assert(reply.error.empty());
        const auto report=nlohmann::json::parse(reply.output);
        assert(report.at("addresses").empty());
        assert(report.at("error").get<std::string>().find("adapter lease")!=std::string::npos);
        std::promise<void> entered,release;
        auto gate=release.get_future();
        auto transfer=std::async(std::launch::async,[&]{
            return rf.transaction(Clock::now()+1s,[&]{
                unsigned char byte=0;
                assert(rf.write(&byte,1)==1);
                entered.set_value();gate.wait();
                return true;
            });
        });
        entered.get_future().wait();
        assert(refuses([&]{selector.transaction(Clock::now()+10ms,[]{return true;});}));
        Device separate("",72,0x20,inventory);
        assert(separate.transaction(Clock::now()+100ms,[]{return true;}));
        release.set_value();assert(transfer.get());
        replacement++;
        assert(refuses([&]{selector.transaction(Clock::now()+100ms,[]{return true;});}));
        replacement--;
        assert(refuses([&]{rf.transaction(Clock::now()+100ms,[]{return true;});}));
    }
    const auto reply=si5351_inventory_process::run({std::filesystem::canonical(argv[0]).string(),
        root,"--internal-si5351-inventory","71","25000000","96"});
    assert(reply.error.empty());
    const auto report=nlohmann::json::parse(reply.output);
    assert(report["error"]=="" && report["addresses"]==nlohmann::json::array({96}));
    fail_capabilities=true;
    assert(refuses([]{Device unsupported("",71,0x20,inventory);}));
    fail_capabilities=false;
    Device recovered("",71,0x20,inventory);
    assert(recovered.close());
    std::filesystem::remove_all(root);
}
