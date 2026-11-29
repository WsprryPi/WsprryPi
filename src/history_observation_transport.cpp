// SPDX-License-Identifier: MIT
#include "history_observation_transport.hpp"

#ifdef __linux__
#include "history_observation_protocol.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <chrono>
#include <cerrno>
#include <climits>
#include <cstddef>
#include <cstring>
#include <fcntl.h>
#include <poll.h>
#include <sys/eventfd.h>
#include <sys/file.h>
#include <sys/socket.h>
#include <sys/stat.h>
#include <sys/un.h>
#include <sys/xattr.h>
#include <unistd.h>
#include <utility>

namespace wsprrypi::history {
namespace {
constexpr std::string_view reader_name = "wsprry-history-reader";
constexpr std::string_view forwarder_name = "wsprry-history-forwarder";
constexpr std::string_view observer_group = "wsprry-history-observe";

class Fd {
public:
    explicit Fd(int fd = -1) noexcept : fd_(fd) {}
    ~Fd() { reset(); }
    Fd(Fd &&other) noexcept : fd_(std::exchange(other.fd_, -1)) {}
    Fd &operator=(Fd &&other) noexcept
    {
        reset(std::exchange(other.fd_, -1));
        return *this;
    }
    explicit operator bool() const noexcept { return fd_ >= 0; }
    int get() const noexcept { return fd_; }
    void reset(int replacement = -1) noexcept
    {
        if (fd_ >= 0)
            ::close(fd_);
        fd_ = replacement;
    }
private:
    int fd_;
};

[[noreturn]] void unsafe() { throw StartupError("unsafe_path"); }
[[noreturn]] void conflict() { throw StartupError("principal_conflict"); }

bool acl_absent(ssize_t result) noexcept
{
    return result < 0 && (errno == ENODATA || errno == EOPNOTSUPP);
}

bool safe_acl(int fd) noexcept
{
    return acl_absent(::fgetxattr(fd, "system.posix_acl_access", nullptr, 0)) &&
           acl_absent(::fgetxattr(fd, "system.posix_acl_default", nullptr, 0));
}

struct stat metadata(int fd)
{
    struct stat value{};
    if (::fstat(fd, &value))
        unsafe();
    return value;
}

bool same_inode(const struct stat &first, const struct stat &second) noexcept
{
    return first.st_dev == second.st_dev && first.st_ino == second.st_ino;
}

void verify_ancestor(int fd)
{
    const auto value = metadata(fd);
    if (value.st_uid != 0 || (value.st_mode & 0022) || !(value.st_mode & S_IXOTH) || !safe_acl(fd))
        unsafe();
}

Fd open_ancestors(std::string_view path)
{
    if (!path.starts_with('/') || path.find('\0') != path.npos)
        unsafe();
    Fd dir(::open("/", O_RDONLY | O_DIRECTORY | O_CLOEXEC));
    verify_ancestor(dir.get());
    path.remove_prefix(1);
    while (!path.empty())
    {
        const auto end = path.find('/');
        const auto part = path.substr(0, end);
        if (part.empty() || part == "." || part == "..")
            unsafe();
        dir.reset(::openat(dir.get(), std::string(part).c_str(),
                           O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
        verify_ancestor(dir.get());
        if (end == path.npos)
            break;
        path.remove_prefix(end + 1);
    }
    return dir;
}

std::string read_bounded(int fd, std::size_t limit)
{
    std::string result;
    std::array<char, 4096> buffer;
    for (;;)
    {
        const auto count = ::read(fd, buffer.data(), buffer.size());
        if (count < 0)
        {
            if (errno == EINTR)
                continue;
            unsafe();
        }
        if (!count)
            return result;
        if (static_cast<std::size_t>(count) > limit - result.size())
            unsafe();
        result.append(buffer.data(), static_cast<std::size_t>(count));
    }
}

std::string account_file(int dir, const char *name)
{
    Fd file(::openat(dir, name, O_RDONLY | O_NONBLOCK | O_NOFOLLOW | O_CLOEXEC));
    if (!file && errno == ENOENT)
        throw StartupError("missing_identity");
    const auto before = metadata(file.get());
    constexpr std::size_t limit = 1024 * 1024;
    if (!S_ISREG(before.st_mode) || before.st_uid || (before.st_mode & 0022) || before.st_nlink != 1 ||
        before.st_size < 0 || static_cast<std::uint64_t>(before.st_size) > limit)
        unsafe();
    const auto result = read_bounded(file.get(), limit);
    const auto after = metadata(file.get());
    if (static_cast<std::uint64_t>(after.st_size) != result.size() ||
        before.st_mtim.tv_sec != after.st_mtim.tv_sec || before.st_mtim.tv_nsec != after.st_mtim.tv_nsec)
        unsafe();
    return result;
}

template <std::size_t Count, typename Read>
void rows(std::string_view data, Read read)
{
    if ((!data.empty() && !data.ends_with('\n')) || data.find('\0') != data.npos)
        conflict();
    unsigned count = 0;
    while (!data.empty())
    {
        if (++count > 4096)
            conflict();
        const auto newline = data.find('\n');
        auto row = data.substr(0, newline);
        data.remove_prefix(newline + 1);
        if (row.empty() || row.starts_with('#'))
            continue;
        std::array<std::string_view, Count> fields;
        for (std::size_t i = 0; i < Count; ++i)
        {
            const auto end = row.find(':');
            if ((end == row.npos) != (i + 1 == Count))
                conflict();
            fields[i] = row.substr(0, end);
            if (end != row.npos)
                row.remove_prefix(end + 1);
        }
        if (fields[0].empty() || fields[0].starts_with('+') || fields[0].starts_with('-'))
            conflict();
        read(fields);
    }
}

template <typename T>
T id(std::string_view value)
{
    T result{};
    const auto end = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), end, result);
    if (parsed.ec != std::errc{} || parsed.ptr != end || result == static_cast<T>(-1))
        conflict();
    return result;
}

bool member(std::string_view names, std::string_view expected)
{
    while (!names.empty())
    {
        const auto comma = names.find(',');
        if (names.substr(0, comma) == expected)
            return true;
        if (comma == names.npos)
            break;
        names.remove_prefix(comma + 1);
    }
    return false;
}

struct Principal { uid_t uid; gid_t group; };
Principal resolve_principal(const std::string &path)
{
    const auto etc = open_ancestors(path);
    const auto passwd = account_file(etc.get(), "passwd");
    const auto groups = account_file(etc.get(), "group");
    struct Account { uid_t uid; gid_t group; };
    std::optional<Account> reader, forwarder;
    rows<7>(passwd, [&](const auto &fields) {
        auto *account = fields[0] == reader_name ? &reader : fields[0] == forwarder_name ? &forwarder : nullptr;
        if (!account)
            return;
        const auto uid = id<uid_t>(fields[2]);
        const auto gid = id<gid_t>(fields[3]);
        if (*account || !uid || !gid ||
            (fields[6] != "/usr/sbin/nologin" && fields[6] != "/sbin/nologin"))
            conflict();
        *account = Account{uid, gid};
    });
    std::optional<gid_t> observer, journal;
    bool private_group = false;
    if (!reader || !forwarder)
        throw StartupError("missing_identity");
    if (reader->uid == forwarder->uid || reader->group == forwarder->group)
        conflict();

    rows<4>(groups, [&](const auto &fields) {
        if (fields[0] == observer_group || fields[0] == "systemd-journal")
        {
            auto &group = fields[0] == observer_group ? observer : journal;
            if (group)
                conflict();
            group = id<gid_t>(fields[2]);
        }
        if (fields[0] == reader_name)
        {
            if (private_group || id<gid_t>(fields[2]) != reader->group ||
                (!fields[3].empty() && fields[3] != reader_name))
                conflict();
            private_group = true;
        }
    });
    if (!observer || !private_group)
        throw StartupError("missing_identity");
    if (!*observer || *observer == reader->group || *observer == forwarder->group ||
        (journal && (!*journal || *journal == *observer || *journal == reader->group ||
                     *journal == forwarder->group)))
        conflict();

    rows<7>(passwd, [&](const auto &fields) {
        const auto uid = id<uid_t>(fields[2]);
        const auto gid = id<gid_t>(fields[3]);
        if ((uid == reader->uid && fields[0] != reader_name) ||
            (uid == forwarder->uid && fields[0] != forwarder_name) ||
            (gid == reader->group && fields[0] != reader_name))
            conflict();
    });
    bool enrolled = false;
    rows<4>(groups, [&](const auto &fields) {
        const auto gid = id<gid_t>(fields[2]);
        if ((gid == *observer && fields[0] != observer_group) ||
            (gid == reader->group && fields[0] != reader_name) ||
            (journal && gid == *journal && fields[0] != "systemd-journal"))
            conflict();
        const bool includes_reader = member(fields[3], reader_name);
        if (fields[0] == observer_group)
        {
            enrolled = includes_reader;
            if (member(fields[3], forwarder_name))
                conflict();
        }
        else if (fields[0] == "systemd-journal" && member(fields[3], forwarder_name))
            conflict();
        else if (includes_reader && fields[0] != reader_name && fields[0] != "systemd-journal")
            conflict();
    });
    if (!enrolled)
        conflict();
    return {reader->uid, *observer};
}

void verify_umask()
{
    Fd status(::open("/proc/self/status", O_RDONLY | O_CLOEXEC));
    const auto data = read_bounded(status.get(), 16 * 1024);
    if (data.find("\nUmask:\t0077\n") == data.npos)
        unsafe();
}

Fd unix_socket()
{
    Fd fd(::socket(AF_UNIX, SOCK_STREAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0));
    if (!fd)
        throw StartupError("initialization_failed");
    return fd;
}

struct Address {
    sockaddr_un value{};
    socklen_t length;
    explicit Address(std::string_view path)
    {
        if (path.size() >= sizeof value.sun_path)
            unsafe();
        value.sun_family = AF_UNIX;
        std::copy(path.begin(), path.end(), value.sun_path);
        length = static_cast<socklen_t>(offsetof(sockaddr_un, sun_path) + path.size() + 1);
    }
    const sockaddr *address() const { return reinterpret_cast<const sockaddr *>(&value); }
};

bool peer_is(int fd, uid_t uid) noexcept
{
    ucred peer{};
    socklen_t length = sizeof peer;
    return ::getsockopt(fd, SOL_SOCKET, SO_PEERCRED, &peer, &length) == 0 &&
           length == sizeof peer && peer.uid == uid;
}

constexpr int receive_buffer = 8 * 1024;
constexpr int send_buffer = 32 * 1024;
bool bound_buffers(int fd) noexcept
{
    return ::setsockopt(fd, SOL_SOCKET, SO_RCVBUF, &receive_buffer, sizeof receive_buffer) == 0 &&
           ::setsockopt(fd, SOL_SOCKET, SO_SNDBUF, &send_buffer, sizeof send_buffer) == 0;
}

using Clock = std::chrono::steady_clock;
using Deadline = Clock::time_point;
} // namespace

class ObservationServer::Impl {
public:
    explicit Impl(Store &store, wire::PicoReader pico) : store_(store), pico_(std::move(pico)) {}
    ~Impl() { stop(); }

    void start(const ObservationPaths &paths)
    {
        if (::geteuid() != 0)
            conflict();
        verify_umask();
        principal_ = resolve_principal(paths.accounts);
        run_ = open_ancestors(paths.run);
        const bool created = ::mkdirat(run_.get(), observation_directory, 0700) == 0;
        if (!created && errno != EEXIST)
            unsafe();
        directory_.reset(::openat(run_.get(), observation_directory,
                                  O_RDONLY | O_DIRECTORY | O_NOFOLLOW | O_CLOEXEC));
        const auto first = metadata(directory_.get());
        if (first.st_uid != 0 || !safe_acl(directory_.get()) ||
            (created && (first.st_mode & 07777) != 0700))
            unsafe();
        if (::flock(directory_.get(), LOCK_EX | LOCK_NB))
        {
            if (errno == EWOULDBLOCK)
                throw StartupError("active_listener");
            unsafe();
        }
        if (created && (::fchown(directory_.get(), 0, principal_.group) || ::fchmod(directory_.get(), 0750)))
            unsafe();
        const auto checked = metadata(directory_.get());
        if (!safe_directory())
            unsafe();
        path_ = "/proc/self/fd/" + std::to_string(directory_.get()) + '/' + observation_socket;
        const Address endpoint(path_);
        remove_stale(endpoint);

        listener_ = unix_socket();
        if (!bound_buffers(listener_.get()))
            throw StartupError("initialization_failed");
        if (::bind(listener_.get(), endpoint.address(), endpoint.length))
        {
            if (errno == EADDRINUSE)
                throw StartupError("active_listener");
            unsafe();
        }
        own_ = endpoint_stat();
        if (!own_ || !S_ISSOCK(own_->st_mode) || own_->st_uid != 0 || own_->st_nlink != 1 ||
            (own_->st_mode & 0077))
            unsafe();
        if (::fchownat(directory_.get(), observation_socket, 0, principal_.group, AT_SYMLINK_NOFOLLOW) ||
            ::fchmodat(directory_.get(), observation_socket, 0660, 0))
            unsafe();
        const auto visible = endpoint_stat();
        const auto current_run = open_ancestors(paths.run);
        struct stat current_dir{};
        if (!visible || !safe_socket(*visible) || !same_inode(*own_, *visible) ||
            !same_inode(metadata(run_.get()), metadata(current_run.get())) ||
            ::fstatat(current_run.get(), observation_directory, &current_dir, AT_SYMLINK_NOFOLLOW) ||
            !same_inode(checked, current_dir))
            unsafe();
        published_ = true;

        cancel_.reset(::eventfd(0, EFD_CLOEXEC | EFD_NONBLOCK));
        if (!cancel_ || ::listen(listener_.get(), 1))
            throw StartupError("initialization_failed");
        pthread_attr_t attr;
        if (::pthread_attr_init(&attr))
            throw StartupError("initialization_failed");
        int error = ::pthread_attr_setstacksize(&attr, Store::publisher_stack_bytes);
        if (!error)
            error = ::pthread_create(&thread_, &attr, [](void *self) -> void * {
                static_cast<Impl *>(self)->serve();
                return nullptr;
            }, this);
        ::pthread_attr_destroy(&attr);
        if (error)
            throw StartupError("initialization_failed");
        running_ = true;
    }

    void stop() noexcept
    {
        if (running_)
        {
            const std::uint64_t stop = 1;
            while (::write(cancel_.get(), &stop, sizeof stop) < 0 && errno == EINTR) {}
            ::pthread_join(thread_, nullptr);
            running_ = false;
        }
        listener_.reset();
        cancel_.reset();
        if (own_)
        {
            struct stat current{};
            if (safe_directory() &&
                ::fstatat(directory_.get(), observation_socket, &current, AT_SYMLINK_NOFOLLOW) == 0 &&
                same_inode(*own_, current) && S_ISSOCK(current.st_mode) && current.st_uid == 0 &&
                current.st_nlink == 1 && (!published_ || safe_socket(current)))
                ::unlinkat(directory_.get(), observation_socket, 0);
            own_.reset();
        }
        directory_.reset();
        run_.reset();
    }

private:
    bool safe_directory() const noexcept
    {
        struct stat pinned{}, visible{};
        return ::fstat(directory_.get(), &pinned) == 0 &&
               ::fstatat(run_.get(), observation_directory, &visible, AT_SYMLINK_NOFOLLOW) == 0 &&
               same_inode(pinned, visible) && pinned.st_uid == 0 &&
               pinned.st_gid == principal_.group && (pinned.st_mode & 07777) == 0750 &&
               safe_acl(directory_.get());
    }

    std::optional<struct stat> endpoint_stat() const
    {
        struct stat value{};
        if (::fstatat(directory_.get(), observation_socket, &value, AT_SYMLINK_NOFOLLOW) == 0)
            return value;
        if (errno == ENOENT)
            return {};
        unsafe();
    }

    bool safe_socket(const struct stat &value) const noexcept
    {
        return S_ISSOCK(value.st_mode) && value.st_uid == 0 && value.st_gid == principal_.group &&
               value.st_nlink == 1 && (value.st_mode & 07777) == 0660 &&
               acl_absent(::lgetxattr(path_.c_str(), "system.posix_acl_access", nullptr, 0));
    }

    void remove_stale(const Address &endpoint)
    {
        const auto old = endpoint_stat();
        if (!old)
            return;
        if (!safe_socket(*old))
            unsafe();
        const auto probe = unix_socket();
        if (::connect(probe.get(), endpoint.address(), endpoint.length) == 0)
            throw StartupError("active_listener");
        if (errno != ECONNREFUSED)
            throw StartupError("active_listener");
        const auto current = endpoint_stat();
        if (!current || !same_inode(*old, *current) || !safe_socket(*current) ||
            ::unlinkat(directory_.get(), observation_socket, 0))
            unsafe();
    }

    void refuse_waiting() noexcept
    {
        for (unsigned i = 0; i < 4; ++i)
        {
            Fd extra(::accept4(listener_.get(), nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC));
            if (!extra)
                return;
        }
    }

    bool ready(int client, short events, Deadline deadline) noexcept
    {
        for (;;)
        {
            const auto now = Clock::now();
            if (now >= deadline)
                return false;
            const auto remaining = std::chrono::ceil<std::chrono::milliseconds>(deadline - now).count();
            pollfd fds[]{{cancel_.get(), POLLIN, 0}, {listener_.get(), POLLIN, 0}, {client, events, 0}};
            const auto result = ::poll(fds, 3, static_cast<int>(remaining));
            if (result < 0 && errno == EINTR)
                continue;
            if (result <= 0 || fds[0].revents || Clock::now() >= deadline)
                return false;
            if (fds[1].revents & POLLIN)
                refuse_waiting();
            if (fds[2].revents & (events | POLLHUP))
                return true;
            if (fds[2].revents || (fds[1].revents & (POLLERR | POLLNVAL)))
                return false;
        }
    }

    bool transfer(int fd, const char *out, char *in, std::size_t size, Deadline deadline) noexcept
    {
        while (size)
        {
            if (!ready(fd, out ? POLLOUT : POLLIN, deadline))
                return false;
            const auto count = out ? ::send(fd, out, size, MSG_NOSIGNAL) : ::recv(fd, in, size, 0);
            if (count < 0 && (errno == EINTR || errno == EAGAIN))
                continue;
            if (count <= 0)
                return false;
            size -= static_cast<std::size_t>(count);
            if (out)
                out += count;
            else
                in += count;
        }
        return true;
    }

    void reply(int fd, std::string body, Deadline deadline) noexcept
    {
        if (body.size() > wire::response_wire_bytes - wire::header_bytes)
            return;
        const auto size = body.size();
        const char header[]{static_cast<char>(size >> 24), static_cast<char>(size >> 16),
                            static_cast<char>(size >> 8), static_cast<char>(size)};
        if (transfer(fd, header, nullptr, sizeof header, deadline))
            transfer(fd, body.data(), nullptr, size, deadline);
    }

    void request(int fd, Deadline deadline)
    {
        std::array<char, wire::request_wire_bytes - wire::header_bytes> body;
        char header[wire::header_bytes];
        if (!transfer(fd, nullptr, header, sizeof header, deadline))
        {
            reply(fd, wire::error("malformed_frame"), deadline);
            return;
        }
        std::uint32_t size = 0;
        for (unsigned char byte : header)
            size = (size << 8) | byte;
        if (!size || size > body.size() || !transfer(fd, nullptr, body.data(), size, deadline))
        {
            reply(fd, wire::error("malformed_frame"), deadline);
            return;
        }
        for (;;)
        {
            if (!ready(fd, POLLIN, deadline))
                return;
            char extra;
            const auto count = ::recv(fd, &extra, 1, 0);
            if (count == 0)
                break;
            if (count < 0 && (errno == EINTR || errno == EAGAIN))
                continue;
            if (count > 0)
                reply(fd, wire::error("malformed_frame"), deadline);
            return;
        }
        reply(fd, wire::dispatch(store_, {body.data(), size}, pico_), deadline);
    }

    void serve() noexcept
    {
        for (;;)
        {
            pollfd fds[]{{cancel_.get(), POLLIN, 0}, {listener_.get(), POLLIN, 0}};
            const auto result = ::poll(fds, 2, -1);
            if (result < 0 && errno == EINTR)
                continue;
            if (result <= 0 || fds[0].revents || !(fds[1].revents & POLLIN))
                return;
            Fd client(::accept4(listener_.get(), nullptr, nullptr, SOCK_NONBLOCK | SOCK_CLOEXEC));
            if (!client)
            {
                if (errno == EINTR || errno == EAGAIN || errno == ECONNABORTED)
                    continue;
                return;
            }
            const auto deadline = Clock::now() + std::chrono::milliseconds(wire::deadline_ms);
            if (!peer_is(client.get(), principal_.uid) || !bound_buffers(client.get()))
                continue;
            try
            {
                const auto live = endpoint_stat();
                if (safe_directory() && live && same_inode(*live, *own_) && safe_socket(*live))
                    request(client.get(), deadline);
            }
            catch (const std::exception &) { /* Close this request without exposing internal details. */ }
        }
    }

    Store &store_;
    wire::PicoReader pico_;
    Principal principal_{};
    Fd run_, directory_, listener_, cancel_;
    std::string path_;
    std::optional<struct stat> own_;
    pthread_t thread_{};
    bool running_{}, published_{};
};

ObservationServer::ObservationServer(Store &store, const ObservationPaths &paths, wire::PicoReader pico)
    : impl_(std::make_unique<Impl>(store, std::move(pico)))
{
    impl_->start(paths);
}
ObservationServer::~ObservationServer() = default;
void ObservationServer::stop() noexcept { impl_->stop(); }
} // namespace wsprrypi::history
#endif
