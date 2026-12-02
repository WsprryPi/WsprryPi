// SPDX-License-Identifier: MIT
#include "history_udp/receipts.hpp"

#include <cassert>
#include <charconv>
#include <cstdlib>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iostream>
#include "history_fixture_signing.hpp"
#include <sqlite3.h>
#include <sys/stat.h>
#include <unistd.h>

using namespace wsprrypi::history_udp;

using wsprrypi::history_udp::fixture::signed_data;


int main(int argc, char **argv) {
    std::ifstream input("../docs/development/history-observation/pico-udp/fixtures.json");
    const auto fixture = Json::parse(input);
    Key key{};
    const auto key_text = fixture["test_key_hex"].get<std::string>();
    for (std::size_t i = 0; i < key.size(); ++i) {
        unsigned byte = 0;
        const auto* begin = key_text.data() + 2 * i;
        assert(std::from_chars(begin, begin + 2, byte, 16).ec == std::errc{});
        key[i] = static_cast<unsigned char>(byte);
    }
    std::size_t largest = 0;
    for (const auto& item : fixture["cases"]) {
        const auto expectation = item["expected"].get<std::string>();
        const auto packet = decode(item["datagram"].get_ref<const std::string&>());
        if (bool(packet) != (expectation != "shape" && expectation != "numeric" && expectation != "semantic")) {
            std::cerr << "Unexpected decoder result for " << item["name"] << '\n';
            return 1;
        }
        if (expectation == "accept")
            largest = std::max(largest, item["datagram"].get_ref<const std::string&>().size());
        if (item.contains("rf")) {
            const auto& rf = packet->completion.at("frame").at("rf_correction");
            assert(Json::array({rf.at("backend"),rf.at("source"),rf.at("effective_ppb"),rf.at("manual_ppb")}) == item.at("rf"));
        }
        if (packet)
            assert(authenticate(*packet, key) == (expectation != "authentication"));
    }

    for (const auto& item : fixture["cases"]) {
        if (item["expected"] != "accept" || item["datagram"].get_ref<const std::string&>().size() != largest)
            continue;
        auto example = Json::parse(item["datagram"].get_ref<const std::string&>());
        for (unsigned pattern = 0; pattern <= 255; ++pattern) {
            example[9][14] = 256 + pattern;
            const auto bytes = signed_data(example, key);
            const auto decoded_pattern = decode(bytes);
            assert(bytes.size() == 480 && bytes.size() <= datagram_limit);
            assert(decoded_pattern && authenticate(*decoded_pattern, key));
            const Json expected = {{"state", "selected"}, {"i2c_pattern", pattern}};
            assert(decoded_pattern->completion.at("frame").at("selector") == expected);
        }
        for (const auto invalid : {7, 255, 512}) {
            example[9][14] = invalid;
            assert(!decode(signed_data(example, key)));
        }
    }
    assert(largest == 478 && largest <= datagram_limit);
    auto rf_example = Json::parse(fixture["cases"][0]["datagram"].get<std::string>());
    for (const auto invalid : {"x","M186A0","e30d41","p186a0","m186a0186a0","u00000"}) {
        rf_example[9][15] = invalid;
        assert(!decode(signed_data(rf_example,key)));
    }
    rf_example[9][15] = "M1869f";
    const auto tampered = decode(rf_example.dump());
    assert(tampered && !authenticate(*tampered,key));
    const auto& cases = fixture["cases"];
    const auto completion = cases[0]["datagram"].get<std::string>();
    const auto decoded = decode(completion);
    assert(decoded && acknowledgment(*decoded, key) == cases[4]["datagram"].get<std::string>());
    std::ifstream observation_examples("../docs/development/history-observation/fixtures.json");
    const auto examples = Json::parse(observation_examples)["valid_documents"];
    const auto expected = std::find_if(examples.begin(), examples.end(), [](const auto& row) {
        return row.at("case") == "Pico Type 2 frame with unencoded locator";
    });
    assert(expected != examples.end() && decoded->completion == (*expected)["document"]["pico"]["records"][0]["completion"]);
    const auto gap = cases[2]["datagram"].get<std::string>();
    const auto gap_decoded = decode(gap);
    assert(gap_decoded && acknowledgment(*gap_decoded, key) == cases[5]["datagram"].get<std::string>());

    char directory_name[] = "/tmp/wsprry-history-receipt-XXXXXX";
    assert(mkdtemp(directory_name));
    struct Cleanup {
        std::string directory;
        ~Cleanup() { std::filesystem::remove_all(directory); }
    } cleanup{std::filesystem::canonical(directory_name).string()};
    const std::string incarnation(32, 'f');
    const Route route{1, {192, 0, 2, 1}, {192, 0, 2, 2}, 514};
    const Candidate current{decoded->pico, decoded->pi, decoded->assignment, std::string(32, 'e'),
                            decoded->epoch, key, route, "field", "Station"};
    if (argc == 2) {
        std::ifstream source(argv[1]);
        const auto vectors = Json::parse(source);
        assert(vectors.at("public_key") == key_text);
        auto cases = vectors.at("vectors");
        auto legacy = Json::parse(cases.at(0).at("signed").get<std::string>());
        legacy[9].erase(15);
        const auto bytes = signed_data(legacy,key);
        cases.push_back({{"code","legacy"},{"signed",bytes},{"expected","legacy"},
                         {"ack",acknowledgment(*decode(bytes),key)}});
        for (std::size_t index = 0; index < cases.size(); ++index) {
            const auto &item = cases.at(index);
            // Use an ordinal because upper- and lowercase codes may share a filesystem name.
            const auto path = cleanup.directory + "/" + std::to_string(index);
            assert(::mkdir(path.c_str(),0700) == 0);
            const auto &packet = item.at("signed").get_ref<const std::string&>();
            std::string origin;
            Json committed;
            {
                Receipts owner(path,current.pi,incarnation,Receipts::Open::Initialize);
                assert(owner.prepare(current) && owner.activate(current,decoded->boot,decoded->generation));
                const auto before = owner.observation(std::nullopt);
                origin = Json::parse(before).at("origin");
                const auto ack = owner.receive(packet,route);
                if (item.at("expected") == "reject") {
                    assert(!ack && owner.observation(std::nullopt) == before);
                    continue;
                }
                assert(ack && *ack == item.at("ack").get<std::string>());
                committed = Json::parse(owner.observation(origin));
                const auto &row = committed.at("records").back();
                const auto &frame = row.at("completion").at("frame");
                assert(row.at("kind") == "completion" && row.at("sequence") == "17");
                if (item.at("expected") == "legacy") {
                    assert(!frame.contains("rf_correction"));
                } else {
                    const auto &rf = frame.at("rf_correction");
                    assert(Json::array({rf.at("backend"),rf.at("source"),rf.at("effective_ppb"),rf.at("manual_ppb")})
                           == item.at("expected"));
                }
            }
            Receipts reopened(path,current.pi,incarnation,Receipts::Open::Existing);
            assert(Json::parse(reopened.observation(origin)) == committed);
            assert(reopened.receive(packet,route) == item.at("ack").get<std::string>());
            assert(Json::parse(reopened.observation(origin)) == committed);
            std::cout << committed.at("records").back().dump() << '\n';
        }
    }
    {
        Receipts store(cleanup.directory, current.pi, incarnation, Receipts::Open::Initialize);
        assert(store.prepare(current));
        assert(!store.receive(completion, route));
        assert(store.activate(current, decoded->boot, decoded->generation));
        auto wrong_route = route;
        ++wrong_route.ifindex;
        assert(!store.receive(completion, wrong_route));
        assert(store.receive(completion, route) == acknowledgment(*decoded, key));
        auto initial_gap = Json::parse(gap);
        initial_gap[8] = "1";
        initial_gap[9] = Json::array({"overflow", "16", "18"});
        assert(store.receive(signed_data(initial_gap, key), route));
        const auto status = Json::parse(store.observation(std::nullopt));
        const auto origin = status["origin"].get<std::string>();
        const auto page = Json::parse(store.observation(origin));
        assert(page["records"].size() == 3);
        assert(page["records"][1]["kind"] == "completion");
        assert(page["records"][1]["completion"]["cleanup"] == "device_confirmed_inactive");
        assert(page["records"][2]["gap"]["missing_at_receipt"] ==
               Json::array({Json::array({"16","16"}),Json::array({"18","18"})}));
        auto late = Json::parse(completion);
        late[8] = "16";
        late[9][1] = "0000000000000014";
        assert(store.receive(signed_data(late, key), route));
        const auto after_gap = page["next"].get<std::string>();
        assert(Json::parse(store.observation(after_gap))["records"].size() == 1);
        assert(Json::parse(store.observation(origin))["records"][2] == page["records"][2]);
        auto conflict = Json::parse(completion);
        conflict[9][15] = "M186a0"; // Same receipt and occurrence, contradictory correction.
        assert(!store.receive(signed_data(conflict, key), route));
        assert(!store.receive(signed_data(conflict, key), route));
        const auto paged = Json::parse(store.observation(origin));
        assert(paged["records"].size() == 5 &&
               paged["records"][4]["kind"] == "completion_conflict");
        assert(!store.receive(cases[21]["datagram"].get_ref<const std::string&>(), route));
        assert(!store.receive(cases[32]["datagram"].get_ref<const std::string&>(), route));
        auto reused_occurrence = late;
        reused_occurrence[8] = "19";
        assert(!store.receive(signed_data(reused_occurrence, key), route));
        const auto invalidation = Json::parse(store.observation(paged["next"].get<std::string>()));
        assert(invalidation["records"].size() == 1);
        assert(invalidation["records"][0]["kind"] == "completion_conflict" &&
               invalidation["records"][0]["sequence"] == "16");
        sqlite3* fault = nullptr;
        const auto db_path = cleanup.directory + "/history-receipts.sqlite3";
        assert(sqlite3_open(db_path.c_str(), &fault) == SQLITE_OK);
        assert(sqlite3_exec(fault, "CREATE TRIGGER deliberate_failure BEFORE INSERT ON publication "
                                  "BEGIN SELECT RAISE(ABORT,'fixture'); END", nullptr, nullptr, nullptr) == SQLITE_OK);
        const auto head = store.observation(std::nullopt);
        late[8] = "18";
        late[9][1] = "0000000000000016";
        assert(!store.receive(signed_data(late, key), route));
        assert(store.observation(std::nullopt) == head);
        assert(sqlite3_exec(fault, "DROP TRIGGER deliberate_failure", nullptr, nullptr, nullptr) == SQLITE_OK);
        assert(sqlite3_close(fault) == SQLITE_OK);
        assert(store.receive(signed_data(late, key), route));
    }
    {
        Receipts store(cleanup.directory, current.pi, incarnation, Receipts::Open::Existing);
        assert(store.receive(completion, route) == acknowledgment(*decoded, key));
        assert(store.retire(current.pico, current.assignment, current.epoch));
        assert(!store.receive(completion, route));
        assert(!store.prepare(current));
    }
    // Reopen a store containing a timing-only receipt written before frame capture.
    // Its digest and cursor survive, and later frames remain readable.
    const auto old = cases.back().at("datagram").get<std::string>();
    auto unsigned_old = Json::parse(old);
    unsigned_old.erase(10);
    const auto old_digest = digest(unsigned_old.dump());
    sqlite3* db = nullptr;
    assert(sqlite3_open((cleanup.directory + "/history-receipts.sqlite3").c_str(), &db) == SQLITE_OK);
    sqlite3_stmt* update = nullptr;
    assert(sqlite3_prepare_v2(db, "UPDATE publication SET payload=?,digest=? WHERE occurrence='21'", -1, &update, nullptr) == SQLITE_OK);
    assert(sqlite3_bind_text(update, 1, old.data(), old.size(), SQLITE_STATIC) == SQLITE_OK);
    assert(sqlite3_bind_text(update, 2, old_digest.data(), old_digest.size(), SQLITE_STATIC) == SQLITE_OK);
    assert(sqlite3_step(update) == SQLITE_DONE && sqlite3_changes(db) == 1);
    assert(sqlite3_finalize(update) == SQLITE_OK);
    auto prior = Json::parse(completion);
    prior[8] = "16";
    prior[9][1] = "0000000000000014";
    prior[9].erase(15);
    const auto prior_selector = signed_data(prior,key);
    assert(decode(prior_selector) && authenticate(*decode(prior_selector),key));
    const auto stored_selector = decode_stored(prior_selector);
    assert(stored_selector && authenticate(*stored_selector,key) &&
           !stored_selector->completion.at("frame").contains("rf_correction"));
    prior[9].erase(14);
    const auto prior_bytes = signed_data(prior, key);
    assert(!decode(prior_bytes));
    const auto prior_record = decode_stored(prior_bytes);
    assert(prior_record && authenticate(*prior_record, key));
    assert(sqlite3_prepare_v2(db, "UPDATE publication SET payload=?,digest=? WHERE kind='completion' AND occurrence='20'", -1, &update, nullptr) == SQLITE_OK);
    assert(sqlite3_bind_text(update, 1, prior_bytes.c_str(), -1, SQLITE_STATIC) == SQLITE_OK);
    assert(sqlite3_bind_text(update, 2, prior_record->digest.c_str(), -1, SQLITE_STATIC) == SQLITE_OK);
    assert(sqlite3_step(update) == SQLITE_DONE && sqlite3_changes(db) == 1);
    assert(sqlite3_finalize(update) == SQLITE_OK && sqlite3_close(db) == SQLITE_OK);
    Receipts reopened(cleanup.directory, current.pi, incarnation, Receipts::Open::Existing);
    const auto origin = Json::parse(reopened.observation(std::nullopt))["origin"].get<std::string>();
    const auto replay = Json::parse(reopened.observation(origin));
    assert(replay["state"] == "ready" && replay["records"][1]["kind"] == "incomplete_frame");
    assert(replay["records"][1]["coverage"] == "unknown" && !replay["records"][1].contains("completion"));
    assert(replay["records"][3]["kind"] == "completion" && !decode(old));
    assert(replay["records"][3]["completion"]["frame"]["selector"] == Json({{"state","unknown"}}));
    assert(sqlite3_open((cleanup.directory + "/history-receipts.sqlite3").c_str(), &db) == SQLITE_OK);
    assert(sqlite3_exec(db, "UPDATE publication SET occurrence='999' WHERE occurrence='22'",
                        nullptr, nullptr, nullptr) == SQLITE_OK && sqlite3_changes(db) == 1);
    assert(Json::parse(reopened.observation(origin))["state"] == "unavailable");
    assert(sqlite3_exec(db, "UPDATE publication SET occurrence='22',kind='retired' WHERE occurrence='999'",
                        nullptr, nullptr, nullptr) == SQLITE_OK && sqlite3_changes(db) == 1);
    assert(Json::parse(reopened.observation(origin))["state"] == "unavailable");
    assert(sqlite3_close(db) == SQLITE_OK);

    char capacity_directory[] = "/tmp/wsprry-history-capacity-XXXXXX";
    assert(mkdtemp(capacity_directory));
    Cleanup capacity_cleanup{std::filesystem::canonical(capacity_directory).string()};
    Receipts limited(capacity_cleanup.directory, current.pi, incarnation, Receipts::Open::Initialize);
    assert(limited.prepare(current) && limited.activate(current, decoded->boot, decoded->generation));
    auto protected_gap = Json::parse(gap);
    protected_gap[8] = "1";
    assert(limited.receive(signed_data(protected_gap,key),route));
    auto packet = Json::parse(completion);
    // The boot occupies one of 256 lifecycle positions. Fill the rest through authenticated receipts.
    std::string last_accepted;
    for (unsigned n = 1; n <= 255; ++n) {
        packet[8] = std::to_string(n);
        char occurrence[17];
        std::snprintf(occurrence, sizeof(occurrence), "%016x", n);
        packet[9][1] = occurrence;
        last_accepted = signed_data(packet, key);
        assert(limited.receive(last_accepted, route));
        auto contradiction = packet;
        contradiction[9][4] = "0000001ae9d1f201";
        assert(!limited.receive(signed_data(contradiction, key), route));
    }
    const auto full = limited.observation(std::nullopt);
    packet[8] = "256";
    packet[9][1] = "0000000000000100";
    assert(!limited.receive(signed_data(packet, key), route));
    assert(limited.receive(last_accepted, route));
    assert(limited.observation(std::nullopt) == full);
    // The first new conflict after the ordinary guard fills still publishes
    // its original target and a durable coverage hold before refusing more work.
    const auto boundary = Json::parse(full)["head"].get<std::string>();
    protected_gap[9] = Json::array({"capture_loss",nullptr,nullptr});
    assert(!limited.receive(signed_data(protected_gap,key),route));
    const auto held = Json::parse(limited.observation(boundary))["records"];
    assert(held.size()==2 && held[0]["kind"]=="gap_conflict" && held[1]["kind"]=="coverage_hold");
    assert(!limited.receive(signed_data(protected_gap,key),route));
    assert(limited.receive(last_accepted,route));
    assert(limited.retire(current.pico, current.assignment, current.epoch));

}
