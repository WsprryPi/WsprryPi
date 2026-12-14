// SPDX-License-Identifier: MIT
#include "history_udp/server.hpp"

#include "history_udp/ingress.hpp"
#include "history_udp/receipts.hpp"
#include "udp_logging/io.hpp"
#include "udp_logging/network_policy.hpp"
#include "device_management/pico_usb_management_channel.hpp"

#include <arpa/inet.h>
#include <algorithm>
#include <charconv>
#include <cstring>
#include <fcntl.h>
#include <iostream>
#include <mutex>
#include <net/if.h>
#include <openssl/crypto.h>
#include <openssl/hmac.h>
#include <openssl/rand.h>
#include <poll.h>
#include <pwd.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <thread>
#include <unistd.h>

namespace wsprrypi::history_udp {
namespace {

constexpr std::string_view usb_contract = "wsprry-history-enrollment/1";
constexpr auto admin_socket = "/run/wsprrypi-history-ingress/enrollment.sock";
constexpr auto data_directory = "/var/lib/wsprrypi-history";
constexpr auto manifest_path = "/var/lib/wsprrypi-history/incarnation";
constexpr auto logging_policy = "/var/lib/wsprrypi-logging/policy.json";

void require(bool ok) {
    if (!ok)
        throw std::runtime_error("history_authority_unavailable");
}

class Fd {
public:
    explicit Fd(int descriptor = -1) : fd_(descriptor) {}
    ~Fd() { if (fd_ >= 0) close(fd_); }
    Fd(const Fd&) = delete;
    Fd& operator=(const Fd&) = delete;
    int get() const { return fd_; }
private:
    int fd_;
};

sockaddr_un address(const char* pathname) {
    sockaddr_un result{};
    result.sun_family = AF_UNIX;
    require(std::strlen(pathname) < sizeof(result.sun_path));
    std::strcpy(result.sun_path, pathname);
    return result;
}

bool admitted_peer(int fd, uid_t expected) {
    ucred peer{};
    socklen_t len = sizeof(peer);
    return getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &len) == 0 && len == sizeof(peer) &&
           peer.uid == expected;
}

bool socket_ready(int fd, int milliseconds) {
    pollfd waiter{fd, POLLIN, 0};
    return poll(&waiter, 1, milliseconds) == 1 && (waiter.revents & POLLIN);
}

std::string read_frame(int fd, std::size_t limit, int deadline) {
    if (!socket_ready(fd, deadline))
        return {};
    std::string data(limit, '\0');
    const auto size = recv(fd, data.data(), data.size(), MSG_TRUNC | MSG_DONTWAIT);
    if (size <= 0 || static_cast<std::size_t>(size) > limit)
        return {};
    data.resize(size);
    return data;
}

std::string hex(std::span<const unsigned char> value) {
    std::string result;
    constexpr std::string_view digits = "0123456789abcdef";
    result.reserve(value.size() * 2);
    for (auto byte : value) {
        result += digits[byte >> 4];
        result += digits[byte & 15];
    }
    return result;
}

Key random_key() {
    Key result{};
    require(RAND_priv_bytes(result.data(), result.size()) == 1);
    require(std::any_of(result.begin(), result.end(), [](auto n) { return n != 0; }));
    return result;
}
std::string random_id() {
    auto key = random_key();
    auto result = hex(std::span(key).first<16>());
    OPENSSL_cleanse(key.data(), key.size());
    require(id(result));
    return result;
}

bool fixed_hex(std::string_view text, std::size_t size) {
    return text.size() == size && text.find_first_not_of("0123456789abcdef") == text.npos;
}

std::optional<std::uint64_t> number(std::string_view text, int base = 10) {
    if (text.empty())
        return {};
    std::uint64_t result = 0;
    const auto parsed = std::from_chars(text.data(), text.data() + text.size(), result, base);
    if (parsed.ec != std::errc{} || parsed.ptr != text.end())
        return {};
    return result;
}

std::string field(const Json& value) {
    return value.is_string() ? value.get<std::string>() : std::string{};
}

struct Status {
    std::string state, revision, pi, assignment, operation, nonce, record_boot;
    std::uint32_t epoch;
    std::uint64_t generation;
    std::string proof, unsigned_bytes;
};

std::optional<Status> usb_status(UsbManagementClient& usb, const std::string& pico) {
    auto challenge_key = random_key();
    const auto challenge = hex(challenge_key);
    OPENSSL_cleanse(challenge_key.data(), challenge_key.size());
    const auto boot = usb.boot();
    const auto request = Json::array({usb_contract, "status", pico, boot, challenge}).dump();
    const auto result = usb.request("/api/usb/v1/history-enrollment/status", "POST", request, {}, 3000);
    if (result.status != 200 || result.body.size() > 544)
        return {};
    auto j = Json::parse(result.body, nullptr, false);
    if (!j.is_array() || j.size() != 15 || result.body != j.dump() || j[0] != usb_contract ||
        j[1] != "state" || j[2] != pico || j[3] != boot || j[12] != challenge ||
        !fixed_hex(field(j[4]), 16) || !fixed_hex(field(j[10]), 16) ||
        !fixed_hex(field(j[13]), 64) || field(j[13]).find_first_not_of('0') == std::string::npos)
        return {};
    const auto status = field(j[5]);
    const auto generation = number(field(j[10]), 16).value_or(0);
    const auto epoch = number(field(j[8])).value_or(0);
    const auto revision = number(field(j[4]), 16).value_or(0);
    if (status == "blank") {
        if (generation || revision || !j[6].is_null() || !j[7].is_null() || !j[8].is_null() ||
            !j[9].is_null() || !j[11].is_null() || !j[14].is_null())
            return {};
    } else {
        if ((status != "installed" && status != "held" && status != "retiring") ||
            !generation || !revision || !epoch || epoch > UINT32_MAX ||
            field(j[8]) != std::to_string(epoch) || !id(field(j[6])) || !id(field(j[7])) ||
            !id(field(j[9])) || !id(field(j[11])))
            return {};
        if (status == "installed" ? j[11] != boot || !fixed_hex(field(j[14]), 64) : !j[14].is_null())
            return {};
    }
    const auto proof = field(j[14]);
    j.erase(14);
    return Status{status, field(j[4]), field(j[6]), field(j[7]), field(j[9]), field(j[13]),
                  field(j[11]), static_cast<std::uint32_t>(epoch), generation, proof, j.dump()};
}

bool proof(const Status& status, const Candidate& candidate) {
    if (status.state != "installed" || status.pi != candidate.pi ||
        status.assignment != candidate.assignment || status.operation != candidate.operation ||
        status.epoch != candidate.epoch)
        return false;
    std::string input = "wsprry-history-enrollment/1 installed";
    input.push_back('\0');
    input += status.unsigned_bytes;
    Key hash{};
    unsigned size = 0;
    if (!HMAC(EVP_sha256(), candidate.key.data(), candidate.key.size(),
              reinterpret_cast<const unsigned char*>(input.data()), input.size(), hash.data(), &size) ||
        size != hash.size())
        return false;
    const auto expected = hex(hash);
    return status.proof.size() == expected.size() &&
           CRYPTO_memcmp(status.proof.data(), expected.data(), expected.size()) == 0;
}

std::array<unsigned char, 4> ipv4(const std::string& value) {
    std::array<unsigned char, 4> result{};
    require(inet_pton(AF_INET, value.c_str(), result.data()) == 1);
    return result;
}

Route approved_route(const std::string& source) {
    const auto policy = Json::parse(wsprrypi::udp::read_file(logging_policy, 16384, 0));
    const auto& collector = policy.at("collector");
    wsprrypi::udp::settings({{"sender", policy.at("sender")}, {"collector", collector}});
    require(collector.at("enabled") == true);
    const auto interface = collector.at("interface").get<std::string>();
    const auto ip = collector.at("bind_ipv4").get<std::string>();
    const auto ifindex = if_nametoindex(interface.c_str());
    const auto local_address = wsprrypi::udp::interface_address(interface);
    const auto destination = ipv4(ip);
    require(ifindex && local_address && !std::memcmp(destination.data(), &local_address->s_addr, 4));
    const auto& peers = collector.at("peers");
    require(std::any_of(peers.begin(), peers.end(), [&](const auto& peer) {
        return peer.at("ipv4") == source;
    }));
    return {ifindex, ipv4(source), destination, collector.at("port").get<std::uint16_t>()};
}

std::string address_text(const std::array<unsigned char, 4>& data) {
    char result[INET_ADDRSTRLEN]{};
    require(inet_ntop(AF_INET, data.data(), result, sizeof(result)) != nullptr);
    return result;
}

bool commission(Receipts& store, UsbManagementClient& usb, const std::string& pico,
                const std::string& pi, std::string_view operation, const Route& route,
                const std::string& profile, const std::string& ssid) {
    const auto before = usb_status(usb, pico);
    if (!before || before->state == "retiring")
        return false;
    auto candidate = store.pending(pico);
    if (candidate) {
        if (candidate->route != route || candidate->profile != profile || candidate->ssid != ssid)
            return false;
        if (proof(*before, *candidate))
            return store.activate(*candidate, before->record_boot, before->generation);
    } else {
        const bool rotation = operation == "rotate";
        if (rotation ? before->pi != pi || before->epoch == UINT32_MAX
                     : before->state != "blank")
            return false;
        candidate = Candidate{pico, pi, rotation ? before->assignment : random_id(),
                              random_id(), rotation ? before->epoch + 1 : 1, random_key(), route, profile, ssid};
        if (!store.prepare(*candidate))
            return false;
    }
    if (before->state != "blank" && (before->pi != pi || before->assignment != candidate->assignment ||
        before->epoch == UINT32_MAX || before->epoch + 1 != candidate->epoch))
        return false;
    const auto ssid_bytes = std::span(reinterpret_cast<const unsigned char*>(ssid.data()), ssid.size());
    auto request = Json::array({usb_contract, "install", pico, usb.boot(), before->revision, before->nonce,
        candidate->operation, pi, candidate->assignment, std::to_string(candidate->epoch),
        hex(candidate->key), address_text(route.destination), route.destination_port, profile, hex(ssid_bytes)}).dump();
    (void)usb.request("/api/usb/v1/history-enrollment/install", "POST", request, {}, 4000);
    OPENSSL_cleanse(request.data(), request.size());
    const auto after = usb_status(usb, pico);
    return after && proof(*after, *candidate) && store.activate(*candidate, after->record_boot, after->generation);
}

std::optional<std::string> read_incarnation() {
    struct stat file{};
    if (lstat(manifest_path, &file) != 0 && errno == ENOENT)
        return {};
    const auto value = wsprrypi::udp::read_file(manifest_path, 32, 0);
    require(id(value) && S_ISREG(file.st_mode) && (file.st_mode & 07777) == 0600 && file.st_nlink == 1);
    return value;
}

int listen_at(const char* pathname, mode_t mode, gid_t group) {
    const auto local = address(pathname);
    struct stat old{};
    if (lstat(pathname, &old) == 0) {
        require(S_ISSOCK(old.st_mode) && old.st_uid == 0 && old.st_gid == group &&
                (old.st_mode & 07777) == mode && old.st_nlink == 1);
        require(unlink(pathname) == 0);
    } else {
        require(errno == ENOENT);
    }
    const int fd = socket(AF_UNIX, SOCK_SEQPACKET | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    require(fd >= 0);
    if (bind(fd, reinterpret_cast<const sockaddr*>(&local), sizeof(local)) ||
        chown(pathname, 0, group) || chmod(pathname, mode) || listen(fd, 1)) {
        close(fd);
        throw std::runtime_error("history_socket_unavailable");
    }
    return fd;
}

} // namespace

class Server::Impl {
public:
    Impl(std::string pi, std::optional<Receipts::Retention> retention)
        : pi_(std::move(pi)), retention_(std::move(retention)) {
        try {
            require(geteuid() == 0 && id(pi_));
            const auto* worker = getpwnam("wsprrylog");
            const bool ingress = worker && worker->pw_uid != 0;
            worker_uid_ = ingress ? worker->pw_uid : 0;
            const auto worker_group = ingress ? worker->pw_gid : 0;
            const bool created = mkdir(ingress_directory, 0700) == 0;
            require(created || errno == EEXIST);
            directory_ = open(ingress_directory, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC);
            struct stat file{};
            require(directory_ >= 0 && !fstat(directory_, &file) && file.st_uid == 0 &&
                    flock(directory_, LOCK_EX | LOCK_NB) == 0);
            if (created)
                require(!fchown(directory_, 0, worker_group) && !fchmod(directory_, 0750));
            else
                require((!ingress || file.st_gid == worker_group) && (file.st_mode & 07777) == 0750);
            if (const auto incarnation = read_incarnation())
                store_ = open_store(*incarnation,Receipts::Open::Existing);
            else {
                struct stat prior{};
                require(lstat(data_directory,&prior) < 0 && errno == ENOENT);
            }
            admin_ = listen_at(admin_socket, 0600, 0);
            if (ingress) {
                try {
                    data_ = listen_at(ingress_socket,0660,worker_group);
                    worker_ = std::jthread([this](std::stop_token stop) { serve(stop,data_,worker_uid_,false); });
                } catch (...) {
                    // Native History and root-only initialization remain independently available.
                    if (data_ >= 0) { close(data_); unlink(ingress_socket); data_ = -1; }
                }
            }
            control_ = std::jthread([this](std::stop_token stop) { serve(stop, admin_, 0, true); });
        } catch (...) {
            close_endpoints();
            throw;
        }
    }
    ~Impl() { close_endpoints(); }
    void stop() {
        worker_.request_stop();
        control_.request_stop();
        if (worker_.joinable()) worker_.join();
        if (control_.joinable()) control_.join();
    }
    bool when_initialized(std::function<void(std::shared_ptr<Receipts>)> listener) {
        const std::lock_guard lock(store_mutex_);
        initialized_ = std::move(listener);
        if (store_)
            initialized_(store_);
        return bool(store_);
    }
    std::string observe(std::optional<std::string_view> position) {
        Receipts* store;
        {
            const std::lock_guard lock(store_mutex_);
            store = store_.get();
        }
        return store ? store->observation(position) : R"({"state":"unavailable"})";
    }
private:
    std::shared_ptr<Receipts> open_store(const std::string& incarnation, Receipts::Open mode) {
        if (retention_)
            return std::make_shared<Receipts>(data_directory,pi_,incarnation,mode,*retention_);
        return std::make_shared<Receipts>(data_directory,pi_,incarnation,mode);
    }

    void close_endpoints() {
        stop();
        if (data_ >= 0) { close(data_); unlink(ingress_socket); }
        if (admin_ >= 0) { close(admin_); unlink(admin_socket); }
        if (directory_ >= 0) close(directory_);
    }

    bool initialize() {
        const std::lock_guard lock(store_mutex_);
        require(!store_ && !read_incarnation());
        require(mkdir(data_directory, 0700) == 0);
        const auto incarnation = random_id();
        auto created = open_store(incarnation,Receipts::Open::Initialize);
        const Fd file(open(manifest_path, O_CREAT | O_EXCL | O_WRONLY | O_NOFOLLOW | O_CLOEXEC, 0600));
        require(file.get() >= 0 && write(file.get(), incarnation.data(), incarnation.size()) ==
                static_cast<ssize_t>(incarnation.size()) && fsync(file.get()) == 0);
        const Fd dir(open(data_directory, O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
        const Fd parent(open("/var/lib", O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
        require(dir.get() >= 0 && parent.get() >= 0 && fsync(dir.get()) == 0 && fsync(parent.get()) == 0);
        store_ = std::move(created);
        if (initialized_)
            initialized_(store_);
        return true;
    }

    bool administer(std::string_view bytes) {
        const auto j = Json::parse(bytes, nullptr, false);
        if (!j.is_array() || j.empty() || j.dump() != bytes)
            return false;
        if (j == Json::array({"initialize"}))
            return initialize();
        Receipts* store;
        {
            const std::lock_guard lock(store_mutex_);
            store = store_.get();
        }
        if (store && j.size() == 5 && j[0] == "retire-pi") {
            const auto pico = field(j[1]), assignment = field(j[2]), epoch_text = field(j[3]);
            const auto epoch = number(epoch_text).value_or(0);
            return id(pico) && id(assignment) && epoch && epoch <= UINT32_MAX &&
                   epoch_text == std::to_string(epoch) && j[4] == "confirm" &&
                   store->retire(pico, assignment, static_cast<std::uint32_t>(epoch));
        }
        if (!store || j.size() != 10 || !j[0].is_string() ||
            (j[0] != "enroll" && j[0] != "rotate" && j[0] != "retire"))
            return false;
        DeviceConnectionSettings binding;
        binding.transport = "usb";
        binding.device_id = field(j[1]);
        binding.path = field(j[2]);
        binding.usb_serial = field(j[3]);
        binding.vendor_id = static_cast<int>(number(field(j[4])).value_or(0));
        binding.product_id = static_cast<int>(number(field(j[5])).value_or(0));
        if (!id(binding.device_id) || field(j[4]) != std::to_string(binding.vendor_id) ||
            field(j[5]) != std::to_string(binding.product_id) ||
            binding.path.size() > 512 || binding.usb_serial.size() > 128 ||
            !wsprrypi::host_references::stored_usb(binding.path) || binding.usb_serial.empty() ||
            binding.vendor_id <= 0 || binding.vendor_id > 65535 || binding.product_id <= 0 ||
            binding.product_id > 65535)
            return false;
        const auto operation = field(j[0]);
        const auto profile = field(j[7]);
        const auto ssid = field(j[8]);
        if (j[9] != "confirm" || (operation != "retire" &&
            ((profile != "factory" && profile != "field") || ssid.empty() || ssid.size() > 32)))
            return false;
        const auto channel = pico_usb_management_channel(binding, false);
        const std::lock_guard channel_guard(channel->mutex);
        if (!channel->ensure(binding.device_id))
            return false;
        auto& usb = *channel->client;
        if (operation != "retire")
            return commission(*store, usb, binding.device_id, pi_, operation, approved_route(field(j[6])),
                              profile, ssid);
        const auto state = usb_status(usb, binding.device_id);
        if (!state)
            return false;
        const auto pending = store->pending(binding.device_id);
        if (state->state == "blank") {
            const auto previous = store->binding(binding.device_id);
            return previous && store->retire(binding.device_id, previous->assignment, previous->epoch);
        }
        if (state->pi != pi_ || (pending && pending->assignment != state->assignment) ||
            !store->retire(binding.device_id, state->assignment, pending ? pending->epoch : state->epoch))
            return false;
        const auto request = Json::array({usb_contract, "retire", binding.device_id, usb.boot(),
            state->revision, state->nonce, state->state == "retiring" ? state->operation : random_id(),
            pi_, state->assignment, std::to_string(state->epoch)});
        (void)usb.request("/api/usb/v1/history-enrollment/retire", "POST", request.dump(), {}, 4000);
        const auto after = usb_status(usb, binding.device_id);
        return after && after->state == "blank";
    }

    std::string data_reply(std::string_view bytes) {
        std::string response("PHR1\0\0", 6);
        if (bytes.size() < 23 || bytes.size() > 502 || !bytes.starts_with("PHI1"))
            return response;
        const auto* data = reinterpret_cast<const unsigned char*>(bytes.data());
        const auto u16 = [&](unsigned p) { return static_cast<std::uint16_t>(data[p] << 8 | data[p + 1]); };
        const auto size = u16(20);
        if (size != bytes.size() - 22 || !u16(16) || !u16(18))
            return response;
        Route route{0, {}, {}, u16(18)};
        for (unsigned i = 4; i != 8; ++i)
            route.ifindex = route.ifindex << 8 | data[i];
        if (!route.ifindex)
            return response;
        std::copy_n(data + 8, 4, route.source.begin());
        std::copy_n(data + 12, 4, route.destination.begin());
        if (approved_route(address_text(route.source)) != route)
            return response;
        Receipts* store;
        {
            const std::lock_guard lock(store_mutex_);
            store = store_.get();
        }
        if (store) {
            if (const auto ack = store->receive(bytes.substr(22), route)) {
                response[4] = static_cast<char>(ack->size() >> 8);
                response[5] = static_cast<char>(ack->size());
                response += *ack;
            }
        }
        return response;
    }

    void serve(std::stop_token stop, int listener, uid_t uid, bool admin) {
        while (!stop.stop_requested()) {
            if (!socket_ready(listener, 100))
                continue;
            const Fd peer(accept4(listener, nullptr, nullptr, SOCK_CLOEXEC | SOCK_NONBLOCK));
            if (peer.get() < 0 || !admitted_peer(peer.get(), uid))
                continue;
            try {
                const auto bytes = read_frame(peer.get(), admin ? 1024 : 502, admin ? 500 : 900);
                if (bytes.empty())
                    continue;
                const auto response = admin ? (administer(bytes) ? "ok" : "refused") : data_reply(bytes);
                (void)send(peer.get(), response.data(), response.size(), MSG_DONTWAIT | MSG_NOSIGNAL);
            } catch (...) {
                if (admin)
                    (void)send(peer.get(), "unavailable", 11, MSG_DONTWAIT | MSG_NOSIGNAL);
            }
        }
    }

    std::string pi_;
    std::optional<Receipts::Retention> retention_;
    uid_t worker_uid_ = 0;
    int directory_ = -1, data_ = -1, admin_ = -1;
    std::shared_ptr<Receipts> store_;
    std::function<void(std::shared_ptr<Receipts>)> initialized_;
    std::mutex store_mutex_;
    std::jthread worker_, control_;
};

Server::Server(std::string pi) : impl_(std::make_unique<Impl>(std::move(pi),std::nullopt)) {}
Server::Server(std::string pi, Receipts::Retention retention)
    : impl_(std::make_unique<Impl>(std::move(pi),std::move(retention))) {}
Server::~Server() = default;
void Server::stop() { impl_->stop(); }
bool Server::when_initialized(std::function<void(std::shared_ptr<Receipts>)> listener) {
    return impl_->when_initialized(std::move(listener));
}
std::string Server::observe(std::optional<std::string_view> position) {
    return impl_->observe(position);
}

std::optional<int> command(int argc, char* argv[]) {
    if (argc < 2 || std::string_view(argv[1]) != "history-enrollment")
        return {};
    if (geteuid() != 0 || (argc != 3 && argc != 7 && argc != 12)) {
        std::cerr << "Usage: wsprrypi history-enrollment initialize\n"
                  << "       wsprrypi history-enrollment retire-pi PICO_ID ASSIGNMENT EPOCH confirm\n"
                  << "       wsprrypi history-enrollment enroll|rotate|retire PICO_ID TTY USB_SERIAL VID PID PICO_IPV4 PROFILE SSID confirm\n";
        return 2;
    }
    try {
        Json request = Json::array();
        for (int i = 2; i < argc; ++i)
            request.push_back(argv[i]);
        const auto local = address(admin_socket);
        const Fd fd(socket(AF_UNIX, SOCK_SEQPACKET | SOCK_CLOEXEC, 0));
        require(fd.get() >= 0 && connect(fd.get(), reinterpret_cast<const sockaddr*>(&local), sizeof(local)) == 0 &&
                admitted_peer(fd.get(), 0));
        const auto bytes = request.dump();
        require(bytes.size() <= 1024 && send(fd.get(), bytes.data(), bytes.size(), MSG_NOSIGNAL) ==
                static_cast<ssize_t>(bytes.size()));
        require(read_frame(fd.get(), 32, 30'000) == "ok");
        std::cout << "History enrollment operation confirmed.\n";
        return 0;
    } catch (...) {
        std::cerr << "History enrollment operation was refused or could not be confirmed.\n";
        return 2;
    }
}

} // namespace wsprrypi::history_udp
