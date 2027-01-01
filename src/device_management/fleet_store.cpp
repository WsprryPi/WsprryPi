// SPDX-License-Identifier: MIT
#include "firmware_mutation.hpp"
#include "fleet_store.hpp"
#include "fleet_limits.hpp"
#include "fleet_schedule.hpp"
#include "catalog.hpp"
#include "device_connection_json.hpp"
#include <array>
#include <charconv>
#include <cerrno>
#include <filesystem>
#ifdef _WIN32
#include "pi_management_journal.hpp"
#else
#include <fcntl.h>
#include <sys/stat.h>
#include <unistd.h>
#endif
#include <set>
#include <stdexcept>
#include <optional>
namespace wsprrypi {
namespace {
std::optional<std::string> private_bytes(const std::string &path,std::size_t limit){
#ifdef _WIN32
    const auto record=PiManagementJournal::read_private_record(path);
    if(!record)return {};
    if(record->bytes.size()>limit)throw std::runtime_error("Fleet assignments exceed size limit");
    return record->bytes;
#else
    const int fd = open(path.c_str(), O_RDONLY | O_NOFOLLOW | O_CLOEXEC | O_NONBLOCK);
    if (fd < 0) {
        if (errno != ENOENT) throw std::runtime_error("Cannot read fleet assignments");
        return std::nullopt;
    }
    struct Guard { int fd; ~Guard() { close(fd); } } guard{fd};
    struct stat info{};
    if (fstat(fd,&info) != 0 || !S_ISREG(info.st_mode) || info.st_uid != geteuid() ||
        (info.st_mode & 0077) != 0 || info.st_size > static_cast<off_t>(limit))
        throw std::runtime_error("Fleet assignments must be a private host-owned regular file within the Fleet size limit");
    std::string bytes;
    std::array<char,4096> buffer{};
    for (;;) {
        const auto n = read(fd,buffer.data(),buffer.size());
        if (n == 0) break;
        if (n < 0) { if (errno == EINTR) continue; throw std::runtime_error("Fleet assignment read failed"); }
        bytes.append(buffer.data(),static_cast<std::size_t>(n));
        if (bytes.size() > limit) throw std::runtime_error("Fleet assignments exceed size limit");
    }
    return bytes;
#endif
}
std::optional<nlohmann::json> load_private_json(const std::string& path,std::size_t limit) {
    const auto saved=private_bytes(path,limit);if(!saved)return {};
    const auto &bytes=*saved;
    std::vector<std::set<std::string>> keys;
    auto data = nlohmann::json::parse(bytes,[&](int, nlohmann::json::parse_event_t e,nlohmann::json& v) {
        if (e == nlohmann::json::parse_event_t::object_start) keys.emplace_back();
        if (e == nlohmann::json::parse_event_t::key && !keys.back().insert(v.get<std::string>()).second)
            throw std::runtime_error("Duplicate fleet assignment key");
        if (e == nlohmann::json::parse_event_t::object_end) keys.pop_back();
        return true;
    });
    return data;
}
void save_private_json(const std::string& path,const nlohmann::json& data,std::size_t limit) {
    const auto bytes = data.dump(2) + "\n";
    if (bytes.size() > limit)
        throw std::runtime_error("Fleet assignments exceed size limit");
#ifdef _WIN32
    const auto before=PiManagementJournal::read_private_record(path);
    (void)PiManagementJournal::publish_private_record(path,before,bytes);
#else
    std::string pattern = path + ".tmp.XXXXXX";
    std::vector<char> filename(pattern.begin(),pattern.end()); filename.push_back(0);
    int fd = mkstemp(filename.data());
    if (fd < 0) throw std::runtime_error("Cannot create fleet assignment file");
    try {
        std::size_t offset = 0;
        while (offset < bytes.size()) {
            const auto n = write(fd,bytes.data()+offset,bytes.size()-offset);
            if (n < 0 && errno == EINTR) continue;
            if (n <= 0) throw std::runtime_error("Cannot write fleet assignments");
            offset += static_cast<std::size_t>(n);
        }
        if (fsync(fd) != 0) throw std::runtime_error("Cannot sync fleet assignments");
        const int closed = close(fd); fd = -1;
        if (closed != 0 || rename(filename.data(),path.c_str()) != 0)
            throw std::runtime_error("Cannot publish fleet assignments");
        auto directory = std::filesystem::path(path).parent_path();
        if (directory.empty()) directory = ".";
        const int dir = open(directory.c_str(),O_RDONLY|O_DIRECTORY|O_NOFOLLOW);
        if (dir < 0) throw std::runtime_error("Cannot open fleet state directory");
        const int synced = fsync(dir); close(dir);
        if (synced != 0) throw std::runtime_error("Cannot sync fleet state directory");
    } catch (...) {
        if (fd >= 0) close(fd);
        unlink(filename.data());
        // Rename may already have succeeded. Reload authoritative disk contents
        // on the next request; the failed caller must never dispatch work.
        throw;
    }
#endif
}
} // namespace
std::uint64_t fleet_decimal(const nlohmann::json& value) {
    const auto text = value.get<std::string>();
    std::uint64_t result{};
    const auto parsed = std::from_chars(text.data(), text.data()+text.size(), result);
    if (text.empty() || (text.size() > 1 && text.front() == '0') || parsed.ec != std::errc{} ||
        parsed.ptr != text.data()+text.size()) throw std::runtime_error("Invalid fleet decimal integer");
    return result;
}
FleetStore::FleetStore(std::string path, std::string self_id)
    : path_(std::move(path)), self_id_(std::move(self_id)) {}
void FleetStore::validate(const nlohmann::json& data, const std::string& self_id) {
    if (!data.is_object() || data.size() != 3 || data.at("version") != 1 ||
        !data.at("assignments").is_array() || data.at("assignments").size() > kMaximumFleetOutputs ||
        !data.at("removals").is_array() || data.at("removals").size() > 32)
        throw std::runtime_error("Invalid fleet assignment document");
    std::set<std::string> identities;
    for (const auto& row : data.at("assignments")) {
        if (!row.is_object() || row.size() != 10) throw std::runtime_error("Invalid output assignment fields");
        const auto settings = parse_device_connection_settings(row.at("settings"), true);
        const auto id = row.at("device_id").get<std::string>();
        const auto name = row.at("name").get<std::string>();
        if (id.size() != 32 || id != settings.device_id || id == self_id ||
            !identities.insert(id).second || name.empty() || name.size() > 80 ||
            std::any_of(name.begin(), name.end(), [](unsigned char c) { return c < 32 || c == 127; }))
            throw std::runtime_error("Duplicate, self, or invalid fleet identity/name");
        const auto product = row.at("product").get<std::string>();
        if (product != "WsprryPi" && product != "WsprryPico")
            throw std::runtime_error("Unsupported fleet target product");
        if (!row.at("management_port").is_number_integer())
            throw std::runtime_error("Management port must be an integer");
        const auto port = row.at("management_port").get<std::int64_t>();
        if (port <= 0 || port > 65535 || !row.at("enabled").is_boolean() ||
            !row.at("in_flight").is_boolean()) throw std::runtime_error("Invalid fleet enable or management port");
        if (product == "WsprryPi") {
            if (settings.transport != "network_plain")
                throw std::runtime_error("Pi fleet revocation currently requires explicit Plain LAN");
            (void)fleet_decimal(row.at("revocation_generation"));
        } else if (!row.at("revocation_generation").is_null())
            throw std::runtime_error("Unexpected Pico revocation generation");
        (void)fleet_decimal(row.at("last_start_ns"));
        validate_fleet_schedule(row.at("schedule"));
    }
    for (const auto& notice : data.at("removals")) {
        if (!notice.is_object() || notice.size() != 2 ||
            notice.at("device_id").get<std::string>().size() != 32)
            throw std::runtime_error("Invalid fleet removal record");
        (void)fleet_decimal(notice.at("revocation_generation"));
    }
}
void FleetStore::load() {
    if (loaded_) return;
    data_=load_private_json(path_,kMaximumFleetFileBytes).value_or(nlohmann::json{
        {"version",1},{"assignments",nlohmann::json::array()},{"removals",nlohmann::json::array()}});
    validate(data_, self_id_);
    loaded_ = true;
}
void FleetStore::save(const nlohmann::json& data) {
    try { save_private_json(path_,data,kMaximumFleetFileBytes); }
    catch(...) {loaded_=false;throw;}
}

std::pair<nlohmann::json,std::string> FleetStore::snapshot() {
    std::lock_guard lock(mutex_); load(); return {data_,device_catalog_revision(data_)};
}
std::pair<nlohmann::json,std::string> FleetStore::reload(){
    std::lock_guard lock(mutex_);loaded_=false;load();return {data_,device_catalog_revision(data_)};
}
std::pair<nlohmann::json,std::string> FleetStore::update(const std::string& revision,
    const std::function<void(nlohmann::json&)>& mutation) {
    std::lock_guard lock(mutex_); load();
    if (!revision.empty() && revision != device_catalog_revision(data_)) throw std::runtime_error("revision_conflict");
    auto candidate = data_; mutation(candidate); validate(candidate,self_id_);
    if(candidate != data_) {FirmwareMutation::check();save(candidate); data_=std::move(candidate);}
    return {data_,device_catalog_revision(data_)};
}
void FleetStore::revoke(const std::string& id,const std::string& generation) {
    update({},[&](nlohmann::json& data) {
        auto& rows=data["assignments"];
        auto row=std::find_if(rows.begin(),rows.end(),[&](const auto& r){return r.at("device_id")==id;});
        if (row==rows.end()) return;
        rows.erase(row);
        auto& notices=data["removals"];
        if (notices.size()==32) notices.erase(notices.begin());
        notices.push_back({{"device_id",id},{"revocation_generation",generation}});
    });
}
FleetJournal::FleetJournal(std::string path,std::string self_id)
    :path_(std::move(path)),self_id_(std::move(self_id)){}
void FleetJournal::load() {
    if(loaded_)return;
    auto candidate=load_private_json(path_,1024*1024).value_or(nlohmann::json{
        {"version",1},{"contexts",nlohmann::json::array()}});
    validate(candidate);
    data_=std::move(candidate);loaded_=true;
}
void FleetJournal::validate(const nlohmann::json& candidate) const {
    if(!candidate.is_object() || candidate.size()!=2 || !candidate.at("version").is_number_integer() ||
       candidate.at("version")!=1 || !candidate.at("contexts").is_array() || candidate.at("contexts").size()>32)
        throw std::runtime_error("Invalid pending-cleanup journal");
    std::set<std::string> ids,retirements;
    for(const auto& e:candidate.at("contexts")) {
        if(!e.is_object() || e.size()!=8 || !e.at("retirement_id").is_string() ||
           e.at("retirement_id").get<std::string>().size()!=32 || !e.at("source_etag").is_string() ||
           !e.at("unresolved").is_boolean() || !e.at("unresolved").get<bool>() ||
           (e.at("kind")!="operator_remove" && e.at("kind")!="takeover") ||
           (e.at("disposition")!="pending" && e.at("disposition")!="removed" && e.at("disposition")!="retain_paused") ||
           !(e.at("last_boot").is_null() || e.at("last_boot").is_string()) ||
           !(e.at("last_job").is_null() || e.at("last_job").is_string()))
            throw std::runtime_error("Invalid retained context fields");
        FleetStore::validate({{"version",1},{"assignments",nlohmann::json::array({e.at("assignment")})},
            {"removals",nlohmann::json::array()}},self_id_);
        if(!ids.insert(e.at("assignment").at("device_id").get<std::string>()).second ||
           !retirements.insert(e.at("retirement_id").get<std::string>()).second)
            throw std::runtime_error("Duplicate retained context");
    }
    const auto identifier=[](const nlohmann::json& value){
        if(!value.is_string())return false;
        const auto text=value.get<std::string>();return text.size()==32 && text.find_first_not_of("0123456789abcdef")==std::string::npos;
    };
    for(const auto& e:candidate.at("contexts"))
        if(!identifier(e.at("retirement_id")) || (!e.at("last_boot").is_null() && !identifier(e.at("last_boot"))) ||
           (!e.at("last_job").is_null() && !identifier(e.at("last_job"))) || e.at("source_etag").get<std::string>().size()>128)
            throw std::runtime_error("Invalid retained recovery binding");
}
nlohmann::json FleetJournal::snapshot(){std::lock_guard lock(mutex_);load();return data_;}
void FleetJournal::put(const nlohmann::json& entry) {
    std::lock_guard lock(mutex_);load();auto candidate=data_;
    auto& entries=candidate["contexts"];
    auto found=std::find_if(entries.begin(),entries.end(),[&](const auto& e){return e.at("retirement_id")==entry.at("retirement_id");});
    if(found==entries.end())entries.push_back(entry);
    else {
        auto old_binding=*found,new_binding=entry;
        old_binding.erase("disposition");new_binding.erase("disposition");
        old_binding.erase("kind");new_binding.erase("kind");
        if(old_binding!=new_binding || (found->at("kind")!=entry.at("kind") &&
           !(found->at("kind")=="operator_remove" && entry.at("kind")=="takeover")))
            throw std::runtime_error("Retirement identity cannot replace its frozen binding");
        *found=entry;
    }
    validate(candidate);
    try {save_private_json(path_,candidate,1024*1024);data_=std::move(candidate);}
    catch(...){loaded_=false;throw;}
}
void FleetJournal::erase(const std::string& id) {
    std::lock_guard lock(mutex_);load();auto candidate=data_;
    auto& entries=candidate["contexts"];
    for(auto it=entries.begin();it!=entries.end();++it)if(it->at("retirement_id")==id){entries.erase(it);break;}
    try {save_private_json(path_,candidate,1024*1024);data_=std::move(candidate);}
    catch(...){loaded_=false;throw;}
}

}
