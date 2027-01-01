#include "arg_parser.hpp"
#include "config_handler.hpp"
#include "scheduling.hpp"

#include <cstdlib>
#include <exception>
#include <fstream>
#include <filesystem>
#include <iostream>
#include <iterator>
#include <string>
#include <unistd.h>

namespace
{
    void require(bool condition, const std::string &message)
    {
        if (!condition)
        {
            std::cerr << "FAIL: " << message << std::endl;
            std::exit(EXIT_FAILURE);
        }
    }

    std::string read_text_file(const std::string &path)
    {
        std::ifstream in(path);
        require(in.is_open(), "test helper must read " + path);
        return std::string(
            std::istreambuf_iterator<char>(in),
            std::istreambuf_iterator<char>());
    }

    void write_text_file(const std::string &path, const std::string &contents)
    {
        std::ofstream out(path, std::ios::trunc);
        require(out.is_open(), "test helper must write " + path);
        out << contents;
    }
} // namespace

int main()
{
    init_default_config();
    ini_reload_pending.store(false, std::memory_order_relaxed);
    ini_reload_generation.store(0, std::memory_order_relaxed);
    exiting_wspr.store(false, std::memory_order_relaxed);
    reset_current_transmission_request_for_test();
    set_scheduler_execution_suppressed_for_test(true);
    set_si5351_detection_override_for_test(true);

    config.use_ini = true;
    char scratch[] = "/tmp/wsprrypi-mode-persistence-XXXXXX";
    require(::mkdtemp(scratch) != nullptr, "must create owned temporary directory");
    const std::filesystem::path test_root(scratch);
    config.ini_filename = (test_root / "settings.ini").string();
    config.mode = ModeType::WSPR;
    config.transmit = true;
    config.callsign = "AA0NT";
    config.grid_square = "EM18";
    config.power_dbm = 20;
    config.frequencies = "20m";
    config.simulated_backend_override = true;
    config.transmit_backend = TransmitBackendKind::SIMULATED;
    resolve_backend_specific_config(config);
    config_to_json();
    write_text_file(config.ini_filename, "");
    iniFile.set_filename(config.ini_filename);
    json_to_ini();

    const std::string ini_before_guard = read_text_file(config.ini_filename);
    require(!jConfig.contains("CW Profiles"), "legacy fixture starts without a private bank");
    const auto legacy_cw = jConfig.at("CW");
    const std::uint64_t generation_before_guard =
        ini_reload_generation.load(std::memory_order_relaxed);

    const StopTransmissionResult guard_stop_result =
        stop_transmission_by_user_request(true);

    require(
        guard_stop_result.transmit_disabled && guard_stop_result.persisted,
        "guarded mode-change stop must disable runtime transmit and persist the disable");
    require(
        read_text_file(config.ini_filename) != ini_before_guard &&
            iniFile.getData().at("Operation").at("Transmit") == "false" &&
            iniFile.getData().at("Operation").at("Mode") == "WSPR",
        "guarded mode-change stop must leave the old mode disabled if the browser disconnects");
    require(
        ini_reload_generation.load(std::memory_order_relaxed) == generation_before_guard,
        "guarded mode-change stop must not publish an extra persistence generation");

    patch_all_from_web({
        {"Operation", {{"Mode", "QRSS"}, {"Transmit", false}}},
        {"CW",
         {{"Message", "CQ"},
          {"Base Frequency", 14096900.0},
          {"Shift Hz", 5.0},
          {"Dot Seconds", 3.0},
          {"Intra Element Gap", 1.0},
          {"Inter Character Gap", 3.0},
          {"Inter Word Gap", 7.0},
          {"DFCW Intra Element Gap", 0.333333},
          {"DFCW Inter Character Gap", 1.0},
          {"DFCW Inter Word Gap", 3.0},
          {"Start Minute", 0},
          {"Repeat Minutes", 10}}}
    });

    const std::string ini_after_guard = read_text_file(config.ini_filename);
    require(jConfig.at("CW Profiles").at("FSKCW") == legacy_cw &&
                jConfig.at("CW Profiles").at("DFCW") == legacy_cw,
            "first switch seeds inactive modes before applying explicit QRSS changes");
    require(
        ini_after_guard != ini_before_guard,
        "guarded mode-change final save must persist the updated mode");
    require(
        ini_reload_generation.load(std::memory_order_relaxed) ==
            generation_before_guard + 1U,
        "guarded mode change must produce exactly one persistence generation");
    require(
        iniFile.getData().at("Operation").at("Mode") == "QRSS" &&
            iniFile.getData().at("Operation").at("Transmit") == "false",
        "guarded mode-change final save must persist the final mode and disabled transmit state");

    config.qrss.message.clear();
    config.fskcw.message.clear();
    config.dfcw.message.clear();
    config_to_json();

    bool transmit_enable_rejected = false;
    try
    {
        patch_all_from_web({
            {"Operation", {{"Transmit", true}}}
        });
    }
    catch (const std::exception &e)
    {
        transmit_enable_rejected =
            std::string(e.what()).find("Missing QRSS configuration") !=
            std::string::npos;
    }
    require(
        transmit_enable_rejected,
        "missing QRSS configuration must still prevent enabling transmit");

    const auto select = [](std::string mode) {
        patch_all_from_web({{"Operation", {{"Mode", mode}, {"Transmit", false}}}});
    };
    for (const auto *mode : {"QRSS", "FSKCW", "DFCW"}) {
        select(mode);
        patch_all_from_web({{"CW", {{"Message", mode}, {"Start Minute", int(std::string(mode).size())}}}});
    }
    for (const auto *from : {"WSPR", "QRSS", "FSKCW", "DFCW"}) {
        for (const auto *to : {"WSPR", "QRSS", "FSKCW", "DFCW"}) {
            if (std::string(from) == to) continue;
            select(from);
            select(to);
            require(!config.transmit, "selection cannot grant permission");
            if (std::string(to) != "WSPR")
                require(jConfig["CW"]["Message"] == to &&
                        jConfig["CW"]["Start Minute"] == std::string(to).size(),
                        "selection must restore the destination profile");
        }
    }
    select("DFCW");
    // The managed coordinator receives a full public candidate, including
    // explicit destination fields. It must retain the previous modulation.
    auto [replacement, revision] = get_public_config_snapshot();
    replacement["Operation"]["Mode"] = "QRSS";
    replacement["CW"]["Message"] = "NEW QRSS";
    unsigned commits = 0;
    patch_config_with_persistence_coordinator(replacement, revision,
        [&](const auto &internal, const auto &persist) {
            require(internal.at("CW").at("Message") == "NEW QRSS" &&
                        internal.at("CW Profiles").at("DFCW").at("Message") == "DFCW" &&
                        internal.at("CW Profiles").at("FSKCW").at("Message") == "FSKCW",
                    "full replacement edits the destination alone");
            persist();
            ++commits;
        });
    require(commits == 1 && !config.transmit, "full replacement commits once while disabled");
    select("DFCW");
    require(jConfig.at("CW Profiles").at("QRSS").at("Message") == "NEW QRSS",
            "explicit replacement survives switching back");
    select("WSPR");
    require(jConfig["CW Profiles"]["Last"] == "DFCW", "WSPR preserves last CW");
    const auto prior_profiles = jConfig.at("CW Profiles");
    ini_to_json(config.ini_filename);
    require(jConfig.at("CW Profiles") == prior_profiles, "inactive profiles survive INI reload");
    auto edited = read_text_file(config.ini_filename);
    const auto mode_line = edited.find("\nMode");
    const auto value = edited.find("WSPR", mode_line);
    require(value < edited.find('\n', mode_line + 1), "locate persisted operation mode");
    edited.replace(value, 4, "FSKCW");
    write_text_file(config.ini_filename, edited);
    PreparedConfigCandidate candidate;
    prepare_ini_config_candidate(config.ini_filename, candidate);
    require(candidate.valid, "mode-only INI edit must validate: " + candidate.error_reason);
    const auto &loaded = candidate.normalized_json;
    require(loaded.at("CW").at("Message") == "FSKCW" &&
                loaded.at("CW Profiles").at("Last") == "FSKCW" &&
                loaded.at("CW Profiles").at("DFCW").at("Message") == "DFCW",
            "mode-only INI edit must restore FSKCW and retain DFCW");
    set_scheduler_execution_suppressed_for_test(false);
    clear_si5351_detection_override_for_test();
    std::filesystem::remove_all(test_root);
    std::cout << "guarded_mode_change_persistence_test passed" << std::endl;
    return EXIT_SUCCESS;
}
