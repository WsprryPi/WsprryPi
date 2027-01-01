// SPDX-License-Identifier: MIT
#include "destination_settings.hpp"
namespace wsprrypi {
PersistentConfiguration recovery_destination_settings(const PersistentConfiguration &source,const PersistentConfiguration &destination,bool move){
    if(source.role!=destination.role)throw StateStorageError(StateStorageError::Code::Unsupported);
    // Decode both complete images before addressing their fields. The codec's
    // current closed schema also ensures advanced settings are represented.
    const auto from=decode_persistent_configuration(encode_persistent_configuration(source.configuration,source.private_settings,source.role),source.role);
    const auto current=decode_persistent_configuration(encode_persistent_configuration(destination.configuration,destination.private_settings,destination.role),destination.role);
    if(!move)return from;
    auto result=current;
    result.configuration["Operation"]["Web Port"]=from.configuration["Operation"]["Web Port"];
    result.configuration["Operation"]["Socket Port"]=from.configuration["Operation"]["Socket Port"];
    result.private_settings.debug_logging=from.private_settings.debug_logging;
    if(source.role==StateRole::Pi){
        result.configuration["WSPR"]=from.configuration["WSPR"];
        result.configuration["CW"]=from.configuration["CW"];
        result.private_settings.cw_profiles=from.private_settings.cw_profiles;
        for(const auto *field:{"Mode","Transmit","Enable on Boot"})result.configuration["Operation"][field]=from.configuration["Operation"][field];
        result.private_settings.startup_loop_tx=from.private_settings.startup_loop_tx;
        result.private_settings.startup_tx_iterations=from.private_settings.startup_tx_iterations;
    }
    (void)encode_persistent_configuration(result.configuration,result.private_settings,result.role);
    return result;
}
nlohmann::json recovery_configuration_changes(const PersistentConfiguration &before,const PersistentConfiguration &after){
    if(before.role!=after.role)throw StateStorageError(StateStorageError::Code::Unsupported);
    const auto old=nlohmann::json::parse(encode_persistent_configuration(before.configuration,before.private_settings,before.role));
    const auto proposed=nlohmann::json::parse(encode_persistent_configuration(after.configuration,after.private_settings,after.role));
    auto changes=nlohmann::json::array();
    for(const auto &[section,fields]:old.at("configuration").items())for(const auto &[name,value]:fields.items()){
        const auto next=proposed.at("configuration").at(section).at(name);
        if(next!=value)changes.push_back({{"setting",section+"."+name},{"before",value},{"after",next}});
    }
    // A backup can predate a private setting, in either direction.
    auto keys = old.at("private");
    keys.update(proposed.at("private"));
    for (const auto &[name, unused] : keys.items()) {
        const auto previous = old.at("private").value(name, nlohmann::json(nullptr));
        const auto next = proposed.at("private").value(name, nlohmann::json(nullptr));
        if (next != previous)
            changes.push_back({{"setting","private."+name},{"before",previous},{"after",next}});
    }
    return changes;
}
RecoverySettingsPreview preview_recovery_settings(const PersistentConfiguration &source,
    const StateSnapshot &snapshot, bool move) {
    try {
        const auto destination = configuration_from_snapshot(snapshot,source.role);
        auto proposed = recovery_destination_settings(source,destination,move);
        return {proposed,recovery_configuration_changes(destination,proposed)};
    } catch (const InvalidSavedBandSelector &) {
        // Only a same-device full restore replaces the circuit. The storage
        // decoder has verified the envelope, public settings, and private
        // siblings, including duplicate-key, depth, and size bounds.
        if (move || source.role != StateRole::Pi) throw;
        auto before = nlohmann::json::parse(snapshot.records.at(StateRecord::Configuration));
        const auto damaged = before.at("private").at("band_selector");
        before.at("private").erase("band_selector");
        const auto comparison = decode_persistent_configuration(before.dump(),source.role);
        auto changes = recovery_configuration_changes(comparison,source);
        std::erase_if(changes.get_ref<nlohmann::json::array_t &>(),[](const auto &change) {
            return change.at("setting") == "private.band_selector";
        });
        changes.push_back({{"setting","private.band_selector"},{"before",damaged},
            {"after",source.private_settings.band_selector.value_or(nlohmann::json(nullptr))}});
        return {source,std::move(changes)};
    }
}
}
