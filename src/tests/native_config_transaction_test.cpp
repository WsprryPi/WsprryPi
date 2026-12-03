#include "arg_parser.hpp"
#include "config_handler.hpp"
#include "scheduling.hpp"
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <unistd.h>
static void require(bool value,const std::string& why){if(!value)throw std::runtime_error(why);}
int main(){
    char directory[]="/tmp/wsprrypi-config.XXXXXX";
    require(mkdtemp(directory),"temporary directory");
    struct Cleanup{std::string path;~Cleanup(){std::filesystem::remove_all(path);}} cleanup{directory};
    init_default_config();
    set_patch_all_from_web_runtime_apply_suppressed_for_test(true);
    set_si5351_detection_override_for_test(true);
    set_raspberry_pi_generation_override_for_test(4);
    config.use_ini=true;config.ini_filename=std::string(directory)+"/test.ini";
    config.mode=ModeType::WSPR;config.transmit=false;
    config.callsign="AA0NT";config.grid_square="EM18";config.power_dbm=10;config.frequencies="20m";
    config.transmit_backend=TransmitBackendKind::SI5351;
    resolve_backend_specific_config(config);config_to_json();
    std::ofstream(config.ini_filename).close();iniFile.set_filename(config.ini_filename);json_to_ini();
    std::string executable="wsprrypi", ini_option="-i", ini_path=config.ini_filename,
                backend_option="--backend", backend_value=" SIMULATED ";
    char* arguments[]={executable.data(),ini_option.data(),ini_path.data(),
                       backend_option.data(),backend_value.data()};
    require(parse_command_line(5,arguments),"case-insensitive explicit simulated CLI parses with physical INI");
    require(config.simulated_backend_override && config.transmit_backend==TransmitBackendKind::SIMULATED,
            "early INI validation and regular CLI parsing agree on explicit simulation");
    const auto [saved, revision] = get_public_config_snapshot();
    for (const auto *section : {"Unknown Section", "Unknown Server"})
    {
        bool refused = false;
        try {
            patch_all_from_web_revision({{section, nullptr}, {"Operation", {{"Web Port", 31419}}}}, revision);
        } catch (const std::runtime_error &error) {
            refused = std::string_view(error.what()) == "Unsupported configuration section.";
        }
        require(refused && get_public_config_snapshot() == std::pair{saved, revision},
                "A retired section set to null cannot bypass validation or apply another change");
    }
    patch_all_from_web({{"Operation", {{"Web Port", 31418}}}});
    PreparedConfigCandidate candidate;
    prepare_ini_config_candidate(config.ini_filename, candidate);
    require(candidate.valid, candidate.error_reason);
    commit_config_candidate(candidate);
    require(config.web_port == 31418, "The supported HTTP change survives INI reload");
    require(config.transmit_backend==TransmitBackendKind::SIMULATED && config.simulated_backend_override,
            "explicit simulation survives HTTP and INI reloads");
    require(jConfig["Operation"]["Transmit Backend"]=="si5351","simulation never replaces saved physical selection");
    std::cout<<"Native configuration preserves transient simulation across HTTP and INI transactions.\n";
}
