// SPDX-License-Identifier: MIT
#include "history_udp/wire.hpp"

#include "../WSPR-Reference/src/wspr/wspr_ref_encoder.hpp"

#include <algorithm>
#include <bit>
#include <regex>
#include <charconv>
#include <limits>
#include <openssl/crypto.h>
#include <openssl/evp.h>
#include <openssl/hmac.h>

namespace wsprrypi::history_udp {
namespace {

bool lower_hex(std::string_view value, std::size_t size) {
    return value.size() == size && std::all_of(value.begin(), value.end(), [](char c) {
        return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
    });
}

std::string hex(std::span<const unsigned char> bytes) {
    constexpr std::string_view digits = "0123456789abcdef";
    std::string result(bytes.size() * 2, '\0');
    for (std::size_t i = 0; i < bytes.size(); ++i) {
        result[2 * i] = digits[bytes[i] >> 4];
        result[2 * i + 1] = digits[bytes[i] & 15];
    }
    return result;
}

std::string_view text(const Json& value) {
    if (const auto* string = value.get_ptr<const std::string*>())
        return *string;
    return {};
}

std::uint64_t positive(std::string_view value, int base = 10) {
    if (value.empty() || (base == 10 && value.front() == '0'))
        return 0;
    std::uint64_t result = 0;
    const auto converted = std::from_chars(value.data(), value.data() + value.size(), result, base);
    return converted.ec == std::errc{} && converted.ptr == value.data() + value.size() ? result : 0;
}

bool tuple(const Json& value, std::size_t size) {
    return value.is_array() && value.size() == size;
}

bool small(const Json& value) {
    return value.is_number_unsigned() && (value == 1 || value == 2);
}

// Native Pico frame projection. Validate the accepted station data and the actual
// 50-bit payload together before the backend can acknowledge the datagram.
std::uint64_t hex_number(std::string_view input) {
    std::uint64_t value = 0;
    std::from_chars(input.data(), input.data() + input.size(), value, 16);
    return value;
}

std::optional<std::uint64_t> reference_payload(const std::string& call, const std::string& grid, int power) {
    std::array<std::uint8_t, wspr::WSPR_PAYLOAD_BIT_COUNT> bits{};
    wspr::WsprRefEncoder encoder;
    if (!encoder.debug_get_payload_bits(call.c_str(), grid.c_str(), static_cast<std::int8_t>(power), bits.data()))
        return {};
    std::uint64_t payload = 0;
    // The other 31 bits terminate the convolutional encoder.
    for (auto bit : std::span(bits).first<50>())
        payload = (payload << 1) | bit;
    return payload;
}

bool native_call(std::string_view call) {
    static const std::regex base("[A-Z0-9]{1,2}[0-9][A-Z]{1,3}");
    return call != "N0CALL" && std::regex_match(call.begin(), call.end(), base) &&
           (call.size() < 6 || (call[2] >= '0' && call[2] <= '9'));
}

struct CallParts {
    std::string base, extension;
    unsigned code{};
    bool suffix{};
};

std::optional<CallParts> compound_call(const std::string& call) {
    const auto slash = call.find('/');
    if (slash == call.npos) return {};
    auto left = call.substr(0,slash), right = call.substr(slash+1);
    const auto code = [](char c) { return static_cast<unsigned>(c <= '9' ? c-'0' : c-'A'+10); };
    if (native_call(left) && right.size() == 1 && code(right[0]) < 36)
        return CallParts{left,right,60000+code(right[0]),true};
    if (native_call(left) && right.size() == 2 && right.find_first_not_of("0123456789") == right.npos)
        return CallParts{left,right,60026+10*code(right[0])+code(right[1]),true};
    if (left.empty() || left.size()>3 || !native_call(right)) return {};
    unsigned extension = 0;
    for (unsigned i=left.size(); i<3; ++i) extension = extension*37+36;
    for (char c : left) extension = extension*37+code(c);
    return CallParts{right,left,extension,false};
}

std::optional<Json> rf_correction(std::string_view code) {
    Json result = {{"backend",nullptr},{"source",nullptr},{"effective_ppb",nullptr},{"manual_ppb",nullptr}};
    if (code == "u") return result;
    if (code.empty()) return {};
    const char mode = code.front();
    const bool pps = mode == 'p' || mode == 'P';
    const bool manual = mode == 'm' || mode == 'M';
    if ((!pps && !manual && mode != 'e' && mode != 'E') || code.size() != (pps ? 11u : 6u))
        return {};
    const auto ppb = [](std::string_view word) -> std::optional<int> {
        if (!lower_hex(word, 5)) return {};
        const auto value = hex_number(word);
        if (value > 200000) return {};
        return static_cast<int>(value) - 100000;
    };
    const auto effective = ppb(code.substr(1,5));
    if (!effective) return {};
    result["backend"] = mode >= 'a' ? "direct" : "si5351";
    result["effective_ppb"] = *effective;
    if (manual) {
        result["source"] = "manual";
        result["manual_ppb"] = *effective;
    } else if (pps) {
        const auto trim = ppb(code.substr(6,5));
        if (!trim) return {};
        result["source"] = "pps";
        result["manual_ppb"] = *trim;
    }
    return result;
}

Json wspr_completion(const Json& b) {
    if (!tuple(b,16) || b[0] != "wspr" || !b[14].is_number_unsigned()) return nullptr;
    const auto correction = rf_correction(text(b[15]));
    if (!correction) return nullptr;
    const auto selection = b[14].get<std::uint64_t>();
    if (selection > 6 && (selection < 256 || selection > 511)) return nullptr;
    const auto occ = text(b[1]), slot = text(b[2]), start = text(b[3]), end = text(b[4]);
    if (!lower_hex(occ,16) || !hex_number(occ) || !lower_hex(slot,16) || !hex_number(slot) ||
        !lower_hex(end,16) || !hex_number(end) ||
        (!b[3].is_null() && (!lower_hex(start,16) || !hex_number(start) || start > end)) ||
        !b[5].is_number_unsigned() || b[5]<1 || b[5]>3 || !small(b[6]) || !small(b[7]) ||
        !b[10].is_number_unsigned() || b[10]>60 || !lower_hex(text(b[11]),13) ||
        text(b[11]).front()>'3' || !b[12].is_number_unsigned() || b[12]<6503 || b[12]>159998496 ||
        (!b[13].is_null() && !lower_hex(text(b[13]),16))) return nullptr;
    const auto call = std::string(text(b[8])), grid = std::string(text(b[9]));
    static const std::regex locator("[A-R]{2}[0-9]{2}([A-X]{2})?");
    if (call.size()<3 || call.size()>12 || grid.size()>6 || !std::regex_match(grid,locator)) return nullptr;
    const bool bracket = call.front()=='<' && call.back()=='>';
    const auto inner = bracket ? call.substr(1,call.size()-2) : call;
    if (inner.find_first_not_of("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789/") != inner.npos ||
        std::count(inner.begin(),inner.end(),'/')>1) return nullptr;
    const auto compound = compound_call(inner);
    if (!compound && !native_call(inner)) return nullptr;
    const int power = b[10].get<int>();
    if (power%10!=0 && power%10!=3 && power%10!=7) return nullptr;
    const int type=b[5], index=b[6], count=b[7];
    const bool pair = !bracket && compound && grid.size()==6;
    if (count!=(pair ? 2 : 1) || index>count ||
        type!=((bracket || index==2) ? 3 : compound ? 2 : 1) || (type==3 && grid.size()!=6))
        return nullptr;
    const auto encoded_call = type == 3 ? "<" + inner + ">" : call;
    const auto expected = reference_payload(encoded_call, type == 3 ? grid : grid.substr(0, 4), power);
    if (!expected || hex_number(text(b[11])) != *expected)
        return nullptr;
    Json alt=nullptr, hash=nullptr;
    if (type == 2 && compound->suffix && compound->code >= 60026 && compound->code <= 60035) {
        const auto delta = compound->code - 60026;
        alt = compound->base + "/" + (compound->extension.size() == 1 ?
            "0" + std::to_string(delta) : std::string(1, static_cast<char>('Q' + delta)));
    } else if (type == 3) {
        hash = (*expected >> 7) & 32767;
    }
    const auto planned=hex_number(slot);
    const auto delta=index==2 ? 120000000000ULL : 0ULL;
    if (planned<=delta) return nullptr;
    const auto placement=b[13].is_null() ? 0 : std::bit_cast<std::int64_t>(hex_number(text(b[13])));
    const std::int64_t base=(b[12].get<std::int64_t>()+1500)*1000000000LL;
    if (placement<=-base || placement>INT64_MAX-base) return nullptr;
    const auto center=base+placement;
    if (center<=2197265625LL) return nullptr;
    Json selector = {{"state", b[14] == 6 ? "none" : "unknown"}};
    if (b[14] > 0 && b[14] < 6)
        selector = {{"state","selected"},{"filter_id",b[14]}};
    else if (selection >= 256)
        selector = {{"state","selected"},{"i2c_pattern",selection - 256}};
    Json frame={{"rf_correction",*correction},{"selector",std::move(selector)},{"index",index},{"count",count},{"first_planned_utc_ns",std::to_string(planned-delta)},
        {"period_ns","120000000000"},{"type",type},{"station_call",call},{"station_grid",grid},
        {"advertised_dbm",power},{"payload50",b[11]},{"encoded_call",type==3 ? Json(nullptr) : Json(call)},
        {"encoded_grid",type==2 ? Json(nullptr) : Json(type==1 ? grid.substr(0,4) : grid)},
        {"alternate_call",alt},{"call_hash",hash},{"hash_input",type==3 ? Json(inner) : Json(nullptr)},
        {"dial_hz",b[12]},{"placement_nhz",b[13].is_null() ? Json(nullptr) : Json(std::to_string(placement))},
        {"nominal_center_nhz",std::to_string(center)}};
    return {{"mode","wspr"},{"job","eeeeeeeeeeeeeeee"+std::string(slot)},{"occurrence",std::to_string(hex_number(occ))},
        {"planned_start_utc_ns",std::to_string(planned)},{"start_monotonic_ns",b[3].is_null() ? Json(nullptr) : Json(std::to_string(hex_number(start)))},
        {"end_monotonic_ns",std::to_string(hex_number(end))},{"duration_ns","110592000000"},{"frame",std::move(frame)},
        {"cleanup","device_confirmed_inactive"}};
}

Json project_completion(const Json& body) {
    if (body.is_array() && !body.empty() && body[0] == "wspr") return wspr_completion(body);
    if (!tuple(body, 8))
        return nullptr;
    const auto job = text(body[0]);
    const auto mode = text(body[2]);
    const auto planned = positive(text(body[3]));
    const auto start = positive(text(body[4]));
    const auto end = positive(text(body[5]));
    const auto duration = positive(text(body[6]));
    if (!id(job) || !positive(text(body[1])) || !planned || !end || !duration ||
        (!body[4].is_null() && (!start || start > end)))
        return nullptr;
    if (job.substr(0, 16) != "dddddddddddddddd" ||
        positive(job.substr(16), 16) != planned)
        return nullptr;
    if ((mode != "qrss" && mode != "fskcw" && mode != "dfcw") || duration > 3600000000000ULL || !body[7].is_null())
        return nullptr;
    return {{"job",body[0]},{"occurrence",body[1]},{"mode",body[2]},{"planned_start_utc_ns",body[3]},
        {"start_monotonic_ns",body[4]},{"end_monotonic_ns",body[5]},{"duration_ns",body[6]},
        {"frame",nullptr},{"cleanup","device_confirmed_inactive"}};
}

bool gap(const Json& body) {
    if (!tuple(body, 3))
        return false;
    constexpr std::array reasons{"overflow", "capture_loss", "evidence_unavailable", "multiple_losses",
                                 "sequence_exhausted"};
    if (std::find(reasons.begin(), reasons.end(), text(body[0])) == reasons.end())
        return false;
    if (body[1].is_null() && body[2].is_null())
        return true;
    const auto first = positive(text(body[1]));
    return text(body[0]) != "multiple_losses" && text(body[0]) != "sequence_exhausted" &&
           first && first <= positive(text(body[2]));
}

bool ack(const Json& body) {
    return tuple(body, 2) && (body[0] == "completion" || body[0] == "gap") &&
           lower_hex(text(body[1]), 64);
}

} // namespace

std::string digest(std::string_view bytes) {
    Key hash{};
    unsigned length = 0;
    if (!EVP_Digest(bytes.data(), bytes.size(), hash.data(), &length, EVP_sha256(), nullptr) ||
        length != hash.size())
        return {};
    return hex(hash);
}

namespace {
std::string sign(Kind kind, std::string_view bytes, std::span<const unsigned char, 32> key) {
    std::string message = kind == Kind::Ack ? "wsprry-history-udp/1 pi-to-pico"
                                           : "wsprry-history-udp/1 pico-to-pi";
    message.push_back('\0');
    message += bytes;
    Key tag{};
    unsigned length = 0;
    if (!HMAC(EVP_sha256(), key.data(), key.size(), reinterpret_cast<const unsigned char*>(message.data()),
              message.size(), tag.data(), &length) || length != tag.size())
        return {};
    return hex(tag);
}

} // namespace

bool id(std::string_view value) {
    return lower_hex(value, 32) && value.find_first_not_of('0') != std::string_view::npos;
}

const char* name(Kind kind) {
    switch (kind) {
        case Kind::Completion: return "completion";
        case Kind::Gap: return "gap";
        case Kind::Ack: return "ack";
    }
    return "";
}

static std::optional<Record> decode_record(std::string_view bytes, bool stored) {
    if (bytes.size() > datagram_limit || !bytes.starts_with(prefix))
        return {};
    unsigned nesting = 0;
    for (const auto c : bytes) {
        // The format uses only unescaped strings in closed tuples. Bound
        // parser depth before invoking the general-purpose JSON decoder.
        if (c < 0x20 || c > 0x7e || c == '\\' || c == '{' || c == '}' ||
            (c == '[' && ++nesting > 3))
            return {};
        if (c == ']') {
            if (!nesting)
                return {};
            --nesting;
        }
    }
    auto j = Json::parse(bytes.begin(), bytes.end(), nullptr, false);
    if (!tuple(j, 11) || j[0] != version || j.dump() != bytes)
        return {};
    Kind kind;
    Json projection;
    if (j[1] == "completion") {
        if ((tuple(j[9], 15) || (stored && tuple(j[9], 14))) && j[9][0] == "wspr") {
            // Project previously committed bytes without changing their digest or receipt identity.
            auto body = j[9];
            if (body.size() == 14) body.push_back(0u);
            body.push_back("u");
            projection = project_completion(body);
            // Previously forwarded pages must replay with their original evidence bytes.
            if (!projection.is_null()) projection.at("frame").erase("rf_correction");
        } else {
            projection = project_completion(j[9]);
        }
    }
    if (!projection.is_null())
        kind = Kind::Completion;
    else if (j[1] == "gap" && gap(j[9]))
        kind = Kind::Gap;
    else if (j[1] == "ack" && ack(j[9]))
        kind = Kind::Ack;
    else
        return {};
    for (std::size_t index = 2; index <= 5; ++index)
        if (!id(text(j[index])))
            return {};
    const auto generation = text(j[6]);
    const auto epoch = positive(text(j[7]));
    const auto sequence = positive(text(j[8]));
    if (!lower_hex(generation, 16) || !positive(generation, 16) || !epoch || epoch > UINT32_MAX ||
        !sequence || !lower_hex(text(j[10]), 64))
        return {};
    const std::string tag(text(j[10]));
    j.erase(10);
    const auto unsigned_bytes = j.dump();
    auto hash = digest(unsigned_bytes);
    if (hash.empty())
        return {};
    return Record{kind, std::string(text(j[2])), std::string(text(j[3])), std::string(text(j[4])),
                  std::string(text(j[5])), positive(generation, 16), static_cast<std::uint32_t>(epoch),
                  sequence, std::move(j[9]), std::move(projection), unsigned_bytes, std::move(hash), tag};
}

std::optional<Record> decode(std::string_view bytes) {
    return decode_record(bytes, false);
}

std::optional<Record> decode_stored(std::string_view bytes) {
    return decode_record(bytes, true);
}

bool authenticate(const Record& record, std::span<const unsigned char, 32> key) {
    const auto tag = sign(record.kind, record.unsigned_bytes, key);
    return tag.size() == 64 && record.tag.size() == 64 &&
           CRYPTO_memcmp(tag.data(), record.tag.data(), tag.size()) == 0;
}

std::optional<std::string> acknowledgment(const Record& record, std::span<const unsigned char, 32> key) {
    if (record.kind == Kind::Ack)
        return {};
    auto j = Json::parse(record.unsigned_bytes);
    j[1] = "ack";
    j[9] = Json::array({name(record.kind), record.digest});
    auto tag = sign(Kind::Ack, j.dump(), key);
    if (tag.empty())
        return {};
    j.push_back(std::move(tag));
    const auto bytes = j.dump();
    if (bytes.size() > datagram_limit)
        return {};
    return bytes;
}

} // namespace wsprrypi::history_udp
