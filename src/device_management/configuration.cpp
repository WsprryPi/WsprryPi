// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#include "configuration.hpp"
#include "gps_contract.hpp"
#include "gray_line_contract.hpp"
#include "consumer_radio.hpp"
#include "browser_api.hpp"
#include "control_contract.hpp"
#include "controller_contract.hpp"
#include <algorithm>
#include <set>
#include <regex>
#include <openssl/sha.h>
namespace wsprrypi {
namespace {
using Json = nlohmann::json;
PicoHttpResponse filter_selector_request(const PicoManagementExchange &, const std::string &,
    const std::string &, const std::string &, const std::string &, const std::string &,
    const std::string &, const std::string &);
// Validate Solar list tokens before opening a write on either carrier.
// The Pico additionally checks the configured RF policy for each positive dial.
bool solar_token(std::string token) {
  for (char &c : token)
    if (c>='A' && c<='Z') c += 'a'-'A';
  static const std::set<std::string> bands{
      "lf","mf","2200m","630m","160m","80m","60m","60m:legacy","60m:wrc15",
      "40m","30m","20m","17m","15m","12m","10m","6m","4m","2m"};
  if (bands.count(token)) return true;
  unsigned scale=0;
  if (token.size()>=2 && token.compare(token.size()-2,2,"hz")==0) {
    token.resize(token.size()-2);
    if (token.empty()) return false;
    switch (token.back()) {
      case 'k': scale=3; break;
      case 'm': scale=6; break;
      case 'g': scale=9; break;
    }
    if (scale) token.pop_back();
  }
  bool point=false, digit=false;
  std::uint64_t hz=0;
  for (char c : token) {
    if (!point && c=='.') { point=true; continue; }
    if (c<'0' || c>'9') return false;
    digit=true;
    if (point && !scale) {
      if (c!='0') return false;
      continue;
    }
    if (point) --scale;
    hz=hz*10+(c-'0');
    if (hz>159998496) return false;
  }
  for (unsigned i=0;i<scale;++i) hz*=10;
  return digit && (!hz || (hz>=6503 && hz<=159998496));
}
bool plan_shape(const Json &p);
bool plan_valid(const Json &p);
bool station_valid(const Json &j, bool extended);
Json normalized_plan(Json plan, bool amplifier = true) {
  if (plan.is_object()) {
    if (!plan.contains("amplifier_active_high")) plan["amplifier_active_high"]=amplifier;
    if (!plan.contains("indicator_active_high")) plan["indicator_active_high"]=true;
  }
  return plan;
}
struct Rejected { unsigned status; const char *code; };
void require(bool condition, const char *code = "invalid_remote_configuration", unsigned status = 502) {
  if (!condition) throw Rejected{status, code};
}
bool fields(const Json &j, std::initializer_list<const char *> required,
    std::initializer_list<const char *> optional = {}) {
  if (!j.is_object()) return false;
  std::set<std::string> names;
  for (const auto name : required) { if (!j.contains(name)) return false; names.insert(name); }
  for (const auto name : optional) names.insert(name);
  for (const auto &[name, value] : j.items()) { (void)value; if (!names.contains(name)) return false; }
  return true;
}
bool identity(const std::string &s) {
  return s.size() == 32 && std::all_of(s.begin(), s.end(), [](char c) {
    return (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
  });
}
bool etag(const std::string &s) {
  return s.size() >= 2 && s.size() <= 128 && s.front() == '"' && s.back() == '"' &&
      std::all_of(s.begin()+1, s.end()-1, [](unsigned char c) { return c >= 33 && c < 127 && c != '"'; });
}
bool si_settings(const Json &v) {
  if (!fields(v,{"reference_hz","reference_source","crystal_load_pf","address","drive_ma",
        "transmit_output","loopback_output","loopback_input_gp","rf_gate_gp","rf_gate_active_high",
        "reference_use","trusted_uncertainty_ppb","manual_correction_ppb","automatic_calibration"})) return false;
  const auto integer=[](const Json &x,std::int64_t low,std::int64_t high) {
    return x.is_number_integer() && x>=low && x<=high;
  };
  const auto gpio=[&](const Json &x) {return integer(x,0,22)||integer(x,26,28);};
  if (!integer(v["reference_hz"],25000000,27000000) || (v["reference_hz"]!=25000000 && v["reference_hz"]!=27000000) ||
      !integer(v["address"],96,96) || !integer(v["drive_ma"],2,8) || v["drive_ma"].get<unsigned>()%2 ||
      !integer(v["transmit_output"],0,2) || !v["rf_gate_active_high"].is_boolean() ||
      !v["automatic_calibration"].is_boolean() ||
      !integer(v["manual_correction_ppb"],-100000,100000)) return false;
  if (v["reference_source"]=="crystal") {
    if (!integer(v["crystal_load_pf"],6,10) || v["crystal_load_pf"].get<unsigned>()%2) return false;
  } else if (v["reference_source"]!="external_xa" || !v["crystal_load_pf"].is_null()) return false;
  if (v["loopback_output"].is_null()) {
    if (!v["loopback_input_gp"].is_null() || v["reference_use"]!="measurement_only" || v["automatic_calibration"]==true) return false;
  } else if (!integer(v["loopback_output"],0,2) || v["transmit_output"]==v["loopback_output"] ||
      !gpio(v["loopback_input_gp"]) || !(v["loopback_input_gp"].get<unsigned>()%2)) return false;
  if (!v["rf_gate_gp"].is_null() && (!gpio(v["rf_gate_gp"]) || v["rf_gate_gp"]==v["loopback_input_gp"])) return false;
  if (v["reference_use"]=="trusted_local") return integer(v["trusted_uncertainty_ppb"],1,100000);
  return v["reference_use"]=="measurement_only" && v["trusted_uncertainty_ppb"].is_null();
}
bool si_allocation(const Json &config, const Json &selectors = Json::array()) {
  if (!config.is_object() || !config.contains("pins") || !plan_valid(config["pins"])) return false;
  const auto &p=config["pins"];
  if (p["engine"]=="direct") return !config.contains("si5351") || config["si5351"].is_null() || si_settings(config["si5351"]);
  if (!config.contains("si5351") || !si_settings(config["si5351"])) return false;
  const auto &s=config["si5351"];
  std::set<unsigned> pins;
  const auto claim=[&](const Json &v) { return v.is_null() || pins.insert(v.get<unsigned>()).second; };
  if (!claim(p["button_gp"]) || !claim(p["amplifier_gp"]) || !claim(p["indicator_gp"]) ||
      !claim(s["loopback_input_gp"]) || !claim(s["rf_gate_gp"])) return false;
  static constexpr unsigned pairs[][2]={{0,1},{4,5},{8,9},{12,13},{16,17},{20,21},
      {2,3},{6,7},{10,11},{14,15},{18,19},{26,27}};
  const auto id=p["i2c_pair"].get<unsigned>();
  if (id>=12 || !pins.insert(pairs[id][0]).second || !pins.insert(pairs[id][1]).second) return false;
  if (!selectors.is_array()) return false;
  for (const auto &output:selectors)
    if (!output.is_object() || !output.contains("gp") || !output["gp"].is_number_integer() || output["gp"]<0 || output["gp"]>28 ||
        !pins.insert(output["gp"].get<unsigned>()).second) return false;
  return true;
}
const Json &config_update_definitions() {
  static const auto definitions=Json::parse(pico_management_response_definitions());
  return definitions;
}
bool saved_config_document(Json value) {
  if (!value.is_object()) return false;
  const auto &definitions=config_update_definitions();
  value["contract"]=control_contract;
  return valid_closed_contract_document(value,definitions.at("config-update").at("$defs").at("read"),definitions);
}
bool shape(const Json &j, bool partial, bool redacted) {
  if (!partial && j.dump().size() > 4096) return false;
  if (!partial && redacted && !saved_config_document(Json{{"config",j}})) return false;
  if (!(partial ? fields(j, {}, {"enabled", "station", "wifi", "schedules", "pins",
        "expires_utc_s", "allow_unqualified_frequency", "allow_non_amateur_frequency", "gpio_drive_ma", "si5351", "gps", "gray_line"}) && !j.empty()
      : fields(j, {"enabled", "station", "wifi", "schedules"}, {"pins",
        "expires_utc_s", "allow_unqualified_frequency", "allow_non_amateur_frequency", "gpio_drive_ma", "si5351", "gps", "gray_line"}))) return false;
  if (j.contains("gray_line") && !gray_line_contract::settings(j["gray_line"])) return false;
  if (j.contains("gps") && !(j["gps"].is_null() ? !redacted : gps_contract::settings(j["gps"]))) return false;
  if (!partial && !gps_contract::allocation(j)) return false;
  if (j.contains("si5351") && !(j["si5351"].is_null() ? !redacted : si_settings(j["si5351"]))) return false;
  if (!partial && j.contains("pins") && !si_allocation(j)) return false;
  if (j.contains("gpio_drive_ma") && (!j["gpio_drive_ma"].is_number_integer() || !(j["gpio_drive_ma"] == 2 || j["gpio_drive_ma"] == 4 || j["gpio_drive_ma"] == 8 || j["gpio_drive_ma"] == 12))) return false;
  for (const auto key : {"enabled", "allow_unqualified_frequency", "allow_non_amateur_frequency"})
    if (j.contains(key) && !j[key].is_boolean()) return false;
  if (j.contains("expires_utc_s") && (!j["expires_utc_s"].is_number_integer() ||
      j["expires_utc_s"] < 0 || j["expires_utc_s"] > 2147483647)) return false;
  if (j.contains("station")) {
    const auto &s = j["station"];
    if (!(partial ? fields(s, {}, {"callsign", "locator", "power_dbm"}) && !s.empty()
                  : fields(s, {"callsign", "locator", "power_dbm"}))) return false;
    for (const auto key : {"callsign", "locator"}) if (s.contains(key) && !s[key].is_string()) return false;
    if (s.contains("callsign") && (s["callsign"] == "N0CALL" || s["callsign"] == "<N0CALL>")) return false;
    if (s.contains("locator") && s["locator"] == "ZZ99") return false;
    if (s.contains("power_dbm") && !s["power_dbm"].is_number_integer()) return false;
  }
  if (j.contains("wifi")) {
    const auto &w = j["wifi"];
    if (!(partial ? fields(w, {}, {"ssid", "password", "ntp_ipv4"}) && !w.empty()
                  : fields(w, {"ssid", "password"}, {"ntp_ipv4"}))) return false;
    for (const auto key : {"ssid", "ntp_ipv4"}) if (w.contains(key) && !w[key].is_string()) return false;
    if (w.contains("password") && !(w["password"].is_null() || (!redacted && w["password"].is_string()))) return false;
  }
  if (j.contains("schedules")) {
    if (!j["schedules"].is_array() || j["schedules"].size() > 8) return false;
    for (const auto &s : j["schedules"])
      if (!fields(s, {"period_s", "phase_s"}) || !s["period_s"].is_number_integer() ||
          !s["phase_s"].is_number_integer()) return false;
  }
  if (j.contains("pins")) {
    const auto &p = j["pins"];
    if (!fields(p, {"engine", "rf_gp", "i2c_pair", "button_gp", "amplifier_gp", "lpf_gps", "indicator", "indicator_gp"}, {"indicator_active_high", "amplifier_active_high"}) ||
        !p["engine"].is_string() || !p["indicator"].is_string() || !p["lpf_gps"].is_array()) return false;
    if ((!partial && !p.contains("amplifier_active_high")) ||
        (p.contains("amplifier_active_high") && !p["amplifier_active_high"].is_boolean())) return false;
    if (p.contains("indicator_active_high") && !p["indicator_active_high"].is_boolean()) return false;
    for (const auto key : {"rf_gp", "i2c_pair", "button_gp", "amplifier_gp", "indicator_gp"})
      if (!p[key].is_null() && !p[key].is_number_integer()) return false;
    for (const auto &pin : p["lpf_gps"]) if (!pin.is_null() && !pin.is_number_integer()) return false;
  }
  return true;
}
bool decimal(const Json &j) {
  if (!j.is_string()) return false;
  const auto &s = j.get_ref<const std::string &>();
  return !s.empty() && s.size() <= 20 && (s.size() == 1 || s.front() != '0') &&
      std::all_of(s.begin(), s.end(), [](char c) { return c >= '0' && c <= '9'; }) &&
      (s.size() < 20 || s <= "18446744073709551615");
}
// Called only after the closed recurrence schema has validated every field.
bool valid_cw_schedule(const Json &schedule) {
  const auto& message = schedule.at("message");
  for (const auto& value : message.at("timing")) if (!decimal(value) || value == "0") return false;
  for (const auto key : {"frequency_nhz","space_frequency_nhz","repeat_gap_ns"})
    if (!decimal(message.at(key))) return false;
  if (message.at("message").get_ref<const std::string&>().find_first_not_of(' ') == std::string::npos ||
      (message.at("repeat_count") > 1 && message.at("repeat_gap_ns") == "0")) return false;
  const auto mark = std::stoull(message.at("frequency_nhz").get<std::string>());
  const auto space = std::stoull(message.at("space_frequency_nhz").get<std::string>());
  return mark && (message.at("mode") == "qrss" || (message.at("mode") == "dfcw" ? mark < space : space && mark > space));
}
bool si_runtime(const Json &v) {
  if (!fields(v,{"transmit","reference_output","communication","engineering_enabled","inhibited",
        "epoch","enable_command_completed_ns","disable_command_completed_ns","reference_measurement","measurement_error","clock_reference_state","clock_reference_observed_raw_ns","clock_reference_age_ns"}) ||
      !v["engineering_enabled"].is_boolean() || !v["inhibited"].is_boolean()) return false;
  for (const auto key:{"transmit","reference_output"})
    if (v[key]!="unknown" && v[key]!="register_disabled" && v[key]!="register_enabled") return false;
  const bool unknown=v["transmit"]=="unknown" || v["reference_output"]=="unknown";
  if (v["communication"]!=(unknown ? "unknown" : "register_control_verified")) return false;
  for (const auto key:{"epoch","enable_command_completed_ns","disable_command_completed_ns"}) if (!decimal(v[key])) return false;
  if (v["clock_reference_state"]!="none" && v["clock_reference_state"]!="selected" && v["clock_reference_state"]!="quality" && v["clock_reference_state"]!="disagreement" && v["clock_reference_state"]!="expired" && v["clock_reference_state"]!="awaiting_utc") return false;
  if (!decimal(v["clock_reference_observed_raw_ns"]) || !decimal(v["clock_reference_age_ns"]) ||
      (v["clock_reference_state"]=="none")!=(v["clock_reference_observed_raw_ns"]=="0")) return false;
  const auto reference_raw=std::stoull(v["clock_reference_observed_raw_ns"].get<std::string>());
  const auto reference_age=std::stoull(v["clock_reference_age_ns"].get<std::string>());
  if (reference_raw>UINT64_MAX-reference_age ||
      (v["clock_reference_state"]=="none" && reference_age)) return false;
  if (!v["measurement_error"].is_null() && (!v["measurement_error"].is_string() ||
      !std::regex_match(v["measurement_error"].get<std::string>(),std::regex("[a-z][a-z0-9_]{0,79}")))) return false;
  const auto &m=v["reference_measurement"];
  if (m.is_null()) return true;
  if (!fields(m,{"start_raw_ns","observed_raw_ns","duration_ns","edges","endpoint_uncertainty_ns",
        "plan_generation","observed_millihz","ratio_error_ppb","uncertainty_ppb","local_rate_ppb","reference_use","age_ns"})) return false;
  for (const auto key:{"start_raw_ns","observed_raw_ns","duration_ns","edges","endpoint_uncertainty_ns","plan_generation","observed_millihz","age_ns"})
    if (!decimal(m[key])) return false;
  if (!m["ratio_error_ppb"].is_string() || !std::regex_match(m["ratio_error_ppb"].get<std::string>(),std::regex("0|-?[1-9][0-9]{0,7}"))) return false;
  const auto number=[&](const char *key) { return std::stoull(m[key].get<std::string>()); };
  if (std::abs(std::stoll(m["ratio_error_ppb"].get<std::string>()))>10000000 ||
      number("observed_millihz")<990000 || number("observed_millihz")>10100000000ULL ||
      !number("edges") || !number("plan_generation") || number("duration_ns")<10000000000ULL || number("duration_ns")>60000000000ULL ||
      number("observed_raw_ns")<=number("start_raw_ns") || number("observed_raw_ns")-number("start_raw_ns")!=number("duration_ns") ||
      number("endpoint_uncertainty_ns")>=number("duration_ns") || number("age_ns")>30000000000ULL ||
      !m["uncertainty_ppb"].is_number_integer() || m["uncertainty_ppb"]<1 || m["uncertainty_ppb"]>200100) return false;
  const auto end=number("observed_raw_ns"),age=number("age_ns");
  if (end>UINT64_MAX-age || (v["clock_reference_state"]!="none" && reference_raw+reference_age!=end+age)) return false;
  if (m["reference_use"]=="measurement_only") return m["local_rate_ppb"].is_null();
  return m["reference_use"]=="trusted_local" && m["local_rate_ppb"].is_number_integer() &&
      m["local_rate_ppb"]>=-100000 && m["local_rate_ppb"]<=100000;
}
bool supported_descriptor(const Json &value, std::string_view name) {
  const auto expected=Json::parse(control_descriptor(name));
  const auto policies=Json::parse(control_descriptor_policy(name));
  const auto runtime=Json::parse(control_descriptor_runtime(name));
  if (expected.empty() || !value.is_object() || value.size()!=expected.size()+runtime.size()) return false;
  for (const auto &[key,reference] : expected.items()) {
    if (!value.contains(key)) return false;
    const auto &actual=value[key];
    if (!policies.contains(key)) { if (actual.dump()!=reference.dump()) return false; continue; }
    const auto &policy=policies[key];
    if (policy["type"]=="boolean") { if (!actual.is_boolean()) return false; }
    else if (policy["type"]=="integer") {
      if (!actual.is_number_integer()) return false;
      if (policy.contains("minimum") && actual<policy["minimum"]) return false;
      if (policy.contains("maximum") && actual>policy["maximum"]) return false;
      for (const auto &[bound,minimum] : {std::pair{"minimumFromValue",true},{"maximumFromValue",false}}) {
        if (!policy.contains(bound)) continue;
        const auto &other=value.at(policy[bound].get<std::string>());
        if (!other.is_number_integer() || (minimum ? actual<other : actual>other)) return false;
      }
      if (policy.contains("allowedValuesFromValue")) {
        const auto &allowed=value.at(policy["allowedValuesFromValue"].get<std::string>());
        if (!allowed.is_array() || std::find(allowed.begin(),allowed.end(),actual)==allowed.end()) return false;
      }
    } else if (policy["type"]=="array") {
      if (!actual.is_array() || actual.size()<policy["minimumItems"].get<unsigned>() || actual.size()>policy["maximumItems"].get<unsigned>()) return false;
      std::set<std::string> unique;
      const auto &allowed=expected.at(policy["allowedValuesFromDescriptor"].get<std::string>());
      for (const auto &entry:actual)
        if (!entry.is_number_integer() || std::find(allowed.begin(),allowed.end(),entry)==allowed.end() || !unique.insert(entry.dump()).second) return false;
    } else return false;
  }
  for (const auto &[key,policy] : runtime.items()) {
    if (!value.contains(key)) return false;
    if (policy.contains("enum")) {
      if (std::find(policy["enum"].begin(),policy["enum"].end(),value[key])==policy["enum"].end()) return false;
    } else if (policy.value("type","")=="string") {
      if (!value[key].is_string() || value[key].get_ref<const std::string&>().size()>policy.value("maxLength",128U) ||
          !std::regex_match(value[key].get_ref<const std::string&>(),std::regex(policy.at("pattern").get<std::string>()))) return false;
    } else return false;
  }
  return true;
}
bool drive_shape(const Json &v, const Json &target) {
  if (!fields(v,{"schema","target","saved","boot_active","pad_readback","pending_restart",
        "application_error","rf_gp","execution_engine","storage_healthy"}) ||
      v["schema"] != "gpio-drive" || v["target"] != target ||
      !v["pending_restart"].is_boolean() || !v["storage_healthy"].is_boolean() ||
      !v["execution_engine"].is_string() || v["execution_engine"].get_ref<const std::string&>().size()>128)
    return false;
  for (const auto key : {"saved","boot_active","pad_readback"})
    if (!(v[key].is_null() || (v[key].is_number_integer() && (v[key]==2 || v[key]==4 || v[key]==8 || v[key]==12)))) return false;
  if (!(v["rf_gp"].is_null() || (v["rf_gp"].is_number_integer() &&
        ((v["rf_gp"]>=0 && v["rf_gp"]<=22) || (v["rf_gp"]>=26 && v["rf_gp"]<=28))))) return false;
  return v["application_error"].is_null() || v["application_error"]=="pad_application_failed" ||
      v["application_error"]=="output_disable_failed";
}
bool drive_policy_value(const Json &value, const Json &caps) {
  if (!caps.contains("gpio_drive") || !supported_descriptor(caps["gpio_drive"],"gpio_drive")) return false;
  const auto &values=caps["gpio_drive"]["values"];
  return value.is_number_integer() && std::find(values.begin(),values.end(),value)!=values.end();
}
bool drive_policy_fields(const Json &value, const Json &caps, bool nullable = false) {
  return !value.contains("gpio_drive_ma") || (nullable && value["gpio_drive_ma"].is_null()) ||
      drive_policy_value(value["gpio_drive_ma"],caps);
}
bool drive_policy_observation(const Json &value, const Json &caps) {
  for (const auto key : {"saved","boot_active","pad_readback"})
    if (!value.at(key).is_null() && !drive_policy_value(value.at(key),caps)) return false;
  return true;
}
bool application_shape(const Json &j, const Json &target, bool = false) {
  const bool extended = true;
  if (extended) {
    if (!j.contains("wspr_plan")) return false;
    const auto &p=j["wspr_plan"];
    if (!p.is_null()) {
      if (!fields(p,{"schema","supported","frame_types","frames","slot_separation_s","rationale","type2_ambiguous","alternate_callsign"}) ||
          p["schema"] != "wspr-plan" || !p["supported"].is_boolean() || !p["type2_ambiguous"].is_boolean() ||
          (p["type2_ambiguous"] == false ? !p["alternate_callsign"].is_null() :
           (!p["alternate_callsign"].is_string() || p["alternate_callsign"].get_ref<const std::string &>().size()<3 || p["alternate_callsign"].get_ref<const std::string &>().size()>12)) || !p["frames"].is_number_integer() ||
          !p["frame_types"].is_array() || p["frames"] != p["frame_types"].size() || !p["slot_separation_s"].is_number_integer() || p["slot_separation_s"] != 120 ||
          !p["rationale"].is_string() || p["rationale"].get_ref<const std::string &>().size() > 512) return false;
      const auto &types=p["frame_types"];
      if (p["supported"] == false ? !types.empty() :
          !(types == Json::array({"type1"}) || types == Json::array({"type2"}) ||
            types == Json::array({"type3"}) || types == Json::array({"type2","type3"}))) return false;
      if (p["type2_ambiguous"] == true && (types.empty() || types[0] != "type2" ||
          !std::regex_match(p["alternate_callsign"].get<std::string>(),std::regex("[A-Z0-9]+/[A-Z0-9]+")))) return false;
    }
  }
  if (!fields(j, {"schema", "target", "station", "hardware", "recurrence", "capabilities", "reboot_required"}, extended ? std::initializer_list<const char *>{"wspr_plan"} : std::initializer_list<const char *>{}) ||
      j["schema"] != "application" || j["target"] != target || !j["reboot_required"].is_boolean()) return false;
  const auto &s = j["station"], &h = j["hardware"], &r = j["recurrence"], &c = j["capabilities"];
  if (extended && s.is_object() && s.contains("station") &&
      j["wspr_plan"].is_null() != s["station"].is_null()) return false;
  if (!fields(s, {"schema", "target", "station", "saved_generation", "storage_healthy"}) ||
      s["schema"] != "station" || s["target"] != target || !s["storage_healthy"].is_boolean() ||
      !(s["saved_generation"].is_null() || decimal(s["saved_generation"])) ||
      !(s["station"].is_null() || (fields(s["station"], {"callsign", "locator", "power_dbm"}) &&
          shape(Json{{"station", s["station"]}}, true, true)))) return false;
  if (!fields(h, {"schema", "target", "saved", "saved_generation", "active", "active_revision", "pending_restart",
          "execution_engine", "storage_healthy", "application_error", "gpio_drive"}) ||
      h["schema"] != "hardware" || h["target"] != target || !h["pending_restart"].is_boolean() ||
      !h["storage_healthy"].is_boolean() || !h["execution_engine"].is_string() || h["execution_engine"].empty() ||
      h["execution_engine"].get_ref<const std::string &>().size() > 128 ||
      !(h["saved_generation"].is_null() || decimal(h["saved_generation"])) ||
      !(h["application_error"].is_null() || h["application_error"] == "output_disable_failed")) return false;
  if (!drive_shape(h["gpio_drive"],target)) return false;
  for (const auto key : {"saved", "active"})
    if (!h[key].is_null() && !shape(Json{{"pins", h[key]}}, true, true)) return false;
  if (!h["active_revision"].is_null()) {
    if (!h["active_revision"].is_string()) return false;
    const auto &revision = h["active_revision"].get_ref<const std::string &>();
    if (revision.size() != 64 || !std::all_of(revision.begin(), revision.end(), [](char value) {
          return (value >= '0' && value <= '9') || (value >= 'a' && value <= 'f'); })) return false;
  }
  if (!fields(r, {"authority", "enabled", "suspended", "expires_utc_s", "schedules", "schedule_dial_frequency_nhz"}) ||
      r["authority"] != "member" || !r["enabled"].is_boolean() || !r["suspended"].is_boolean() ||
      !decimal(r["expires_utc_s"]) || !decimal(r["schedule_dial_frequency_nhz"]) ||
      !shape(Json{{"schedules", r["schedules"]}}, true, true)) return false;
  if (!fields(c, {"application_read", "station_write", "hardware_write", "max_update_bytes",
          "max_config_bytes", "hardware_activation", "station_encoding", "station_power_meaning", "recurrence_authorities",
          "autonomous_modes", "unavailable"}) ||
      c["application_read"] != true || !c["station_write"].is_boolean() || !c["hardware_write"].is_boolean() ||
      c["hardware_activation"] != "restart" || c["station_encoding"] != (extended ? "wspr_type123_auto" : "wspr_type1") ||
      c["station_power_meaning"] != "reported_wspr_dbm") return false;
  for (const auto key : {"max_update_bytes", "max_config_bytes"})
    if (!c[key].is_number_integer() || c[key] <= 0) return false;
  for (const auto key : {"recurrence_authorities", "autonomous_modes", "unavailable"}) {
    if (!c[key].is_array()) return false;
    for (const auto &value : c[key]) if (!value.is_string()) return false;
  }
  return true;
}
Json resource_value(Json value) {
  // Contract binds the logical root; embedded application resources omit it.
  value.erase("contract");
  return value;
}
Json control_document(const std::string &body) {
  auto value = strict_browser_json(body);
  require(value.is_object() && value.contains("contract") && value["contract"].is_string() &&
      value["contract"].get_ref<const std::string &>() == control_contract, "unsupported_control_contract", 409);
  value.erase("contract");
  return value;
}
bool capabilities_shape(const Json &caps) {
  static const auto shape=Json::parse(control_capabilities_shape());
  static const auto definitions=Json::parse(pico_management_response_definitions());
  if (!caps.is_object()) return false;
  auto document=caps;document["contract"]="Wsprry-Control/1";
  if (!valid_closed_contract_document(document,shape,definitions)) return false;
  const auto &execution=caps.at("execution");
  if (caps.contains("test_tone")) {
    const auto &tone=caps.at("test_tone");
    const auto &expected=shape.at("properties").at("test_tone").at("properties").at("engines").at("const");
    if (tone.at("engines").dump()!=expected.dump() ||
        tone.at("output_disable_timeout_ns")!=execution.at("output_disable_timeout_ns") ||
        tone.at("maximum_duration_ms")>std::stoull(execution.at("max_job_duration_ns").get<std::string>())/1'000'000)
      return false;
  }
  for (const auto &range:execution.at("frequency_ranges"))
    if (std::stoull(range.at("minimum_nhz").get<std::string>())>
        std::stoull(range.at("maximum_nhz").get<std::string>())) return false;
  if (std::stoull(execution.at("minimum_arm_lead_ns").get<std::string>())>
      std::stoull(execution.at("maximum_arm_ahead_ns").get<std::string>())) return false;
  const auto &features=caps.at("features");
  if (features.contains("jobs") || features.size()>shape["properties"]["features"]["maxProperties"].get<unsigned>()) return false;
  for (const auto &field:shape["properties"]["features"]["required"])
    if (!features.contains(field.get<std::string>())) return false;
  for (const auto &[name,value]:features.items()) {
    if (!std::regex_match(name,std::regex(shape["properties"]["features"]["propertyNames"]["pattern"].get<std::string>())) ||
        !value.is_boolean()) return false;
  }
  return true;
}
Json parsed(const PicoHttpResponse &r, bool capabilities = false) {
  require(r.body.size() <= 16384, "invalid_remote_response");
  try { auto value = strict_browser_json(r.body); require(value.is_object() && (value.contains("error") || (value.contains("contract") && value["contract"] == "Wsprry-Control/1")), "unsupported_remote_contract", 409); value.erase("contract"); if (capabilities) require(capabilities_shape(value),"invalid_remote_capabilities"); return value; }
  catch (...) { throw Rejected{502, "invalid_remote_response"}; }
}
// Only the immediate reply to a settings mutation can confirm a precommit refusal.
std::optional<PicoHttpResponse> commit_refusal(const PicoHttpResponse& reply) {
  if (reply.status != 413 && reply.status != 503) return {};
  if (reply.body.size() > 256) return {};
  const auto value = strict_browser_json(reply.body);
  if (!fields(value,{"contract","error"}) || value.at("contract")!="Wsprry-Control/1") return {};
  const auto& error = value.at("error");
  const bool workspace = reply.status==503 && fields(error,{"code"}) &&
      error.at("code")=="saved_settings_workspace_unavailable";
  const bool capacity = reply.status==413 && fields(error,{"code","available_bytes","required_bytes"}) &&
      error.at("code")=="saved_settings_too_large" && error.at("available_bytes").is_number_integer() &&
      error.at("available_bytes")==1984 && error.at("required_bytes").is_number_integer() &&
      error.at("required_bytes")>1984 && error.at("required_bytes")<=32768;
  if (!workspace && !capacity) return {};
  return PicoHttpResponse{reply.status,Json{{"error",error},{"mutation_attempted",false}}.dump(),{}};
}
void success(const PicoHttpResponse &r) {
  if (r.status == 200) return;
  // Never reflect arbitrary remote strings or a response containing submitted credentials.
  const auto j = parsed(r);
  const auto e = j.find("error");
  std::string code;
  if (e != j.end() && e->is_object() && e->contains("code") && (*e)["code"].is_string()) code = (*e)["code"];
  for (const auto known : {"revision_conflict", "target_mismatch", "consumer_setup_identity_required",
       "busy", "not_configured", "invalid_config", "storage_fault", "output_disable_failed",
       "resource_exhausted", "management_outcome_unknown", "network_unavailable", "network_deadline",
       "tls_authentication_or_connection_failed", "host_busy_or_output_unresolved",
       "consumer_login_required", "consumer_session_unconfirmed", "setup_pending",
       "unsupported_station_encoding", "unsupported_pin_adapter", "invalid_pin_plan",
       "network_change_pending", "unsupported_resource_schema", "resource_body_too_large"})
    if (code == known) throw Rejected{r.status, known};
  throw Rejected{r.status >= 400 && r.status <= 599 ? r.status : 502U, "remote_configuration_rejected"};
}
void validate_si5351_readback(const Json &value, const Json &target, const Json &caps,
                              const std::string &revision) {
  require(fields(value,{"schema","target","saved","boot_active","pending_restart","physically_qualified","qualification","execution_engine","runtime","storage_healthy"}) &&
      value["schema"]=="si5351" && value["target"]==target && etag(revision) &&
      value["execution_engine"]==caps.at("execution").at("engine") &&
      value["physically_qualified"].is_boolean() &&
      value["pending_restart"].is_boolean() && value["storage_healthy"].is_boolean() &&
      value["execution_engine"].is_string() && !value["execution_engine"].empty() && value["execution_engine"].get<std::string>().size()<=64,"invalid_remote_resource");
  for (const auto key:{"saved","boot_active"}) require(value[key].is_null() || si_settings(value[key]),"invalid_remote_resource");
  require(value["runtime"].is_null() || (!value["boot_active"].is_null() && si_runtime(value["runtime"])),"invalid_remote_resource");
  const auto &p=caps.at("si5351").at("ordinary_profile");
  const auto &evidence=caps.at("si5351").at("measurement_profile");
  const auto &b=value["boot_active"], &q=value["qualification"];
  const bool standard=value["execution_engine"]=="si5351";
  const bool engineering=value["execution_engine"]=="si5351-engineering";
  if (!standard && !engineering && value["execution_engine"]!="si5351-inhibited")
    require(b.is_null() && value["runtime"].is_null(),"invalid_remote_resource");
  if (standard || engineering)
    require(!b.is_null() && (value["runtime"].is_null() ||
        value["runtime"]["engineering_enabled"]==engineering),"invalid_remote_resource");
  const bool wiring=!b.is_null() && b["address"]==p["address"] && b["transmit_output"]==p["transmit_output"] &&
      b["rf_gate_gp"]==p["rf_gate_gp"] && (b["loopback_output"].is_null() ||
      (b["loopback_output"]==p["loopback_output"] && b["loopback_input_gp"]==p["loopback_input_gp"]));
  require(!standard || wiring,"invalid_remote_resource");
  const bool measured=wiring && b["reference_hz"]==evidence["reference_hz"] &&
      b["reference_source"]==evidence["reference_source"];
  if (value["physically_qualified"]==true) {
    require((standard || engineering) && measured && fields(q,{"profile_id","system_clock_hz","i2c_pair"}) &&
        q["profile_id"]==evidence["id"] && q["system_clock_hz"].is_number_integer() &&
        q["system_clock_hz"]==p["system_clock_hz"] && q["i2c_pair"].is_number_integer() &&
        q["i2c_pair"]==p["i2c_pair"],"invalid_remote_resource");
  } else require(q.is_null() && !(standard && measured),"invalid_remote_resource");
  if (!value["runtime"].is_null() && !value["runtime"]["reference_measurement"].is_null())
    require(!value["boot_active"]["loopback_output"].is_null() &&
        value["runtime"]["reference_measurement"]["reference_use"]==value["boot_active"]["reference_use"],"invalid_remote_resource");
  require(value["storage_healthy"]==true || value["saved"].is_null(),"invalid_remote_resource");
}
} // namespace
bool pico_management_capabilities_valid(const nlohmann::json &document,const std::string &carrier) {
  try {
    if (!document.is_object() || !document.contains("contract") || document["contract"]!="Wsprry-Control/1") return false;
    auto caps=document;caps.erase("contract");
    if (!capabilities_shape(caps) || !caps.contains("management_carriers") ||
        !valid_management_descriptor(caps["management_carriers"],carrier) ||
        !caps.contains("application_resources")) return false;
    for (const auto name : {"application_resources","configuration_updates","saved_progress",
         "gpio_drive","amplifier_timing","filter_selector","si5351","gps","gray_line","solar","field_access","schedule_stop"})
      if (caps.contains(name) && !supported_descriptor(caps[name],name)) return false;
    return true;
  } catch (...) {return false;}
}
PicoHttpResponse pico_configuration_request(const PicoManagementExchange &exchange,
    const std::string &device, const std::string &boot, const std::string &method,
    const std::string &body, const std::string &revision,
    const std::string &carrier, const std::string &generation) {
  bool attempted = false;
  try {
    require(identity(device) && identity(boot), "member_identity_unavailable", 409);
    require(method == "GET" || method == "POST", "not_found", 404);
    require(body.size() <= 2048, "body_too_large", 413);
    const Json target{{"scope", "member"}, {"device_id", device}, {"boot_id", boot}};
    Json input;
    if (method == "POST") {
      require(etag(revision), "revision_required", 428);
      try { input = control_document(body); } catch (...) { throw Rejected{400, "invalid_json"}; }
      require(fields(input, {"schema", "target", "operation", "config"}) &&
          input["schema"] == "pico-settings" &&
          (input["operation"] == "save" || input["operation"] == "schedules") &&
          shape(input["config"], true, false), "invalid_configuration_edit", 400);
      require(input["target"] == target, "target_mismatch", 409);
      if (input["operation"] == "schedules")
        require(fields(input["config"], {"schedules"}), "invalid_configuration_edit", 400);
    }
    const auto read = [&](const std::string &resource) {
      const auto r = exchange(resource, "GET", {}, {}); success(r); return r;
    };
    std::size_t config_limit = 4096;
    const auto caps = parsed(read("capabilities"),true);
    require(caps.is_object(),"unsupported_remote_contract",409);
    require(caps.contains("si5351") && supported_descriptor(caps["si5351"],"si5351"),"unsupported_si5351_capabilities",409);
    require(caps.contains("gps") && supported_descriptor(caps["gps"],"gps"),"unsupported_gps_capabilities",409);
    if (method == "POST" && input["config"].contains("gray_line"))
      require(caps.contains("gray_line") && supported_descriptor(caps["gray_line"],"gray_line"),"unsupported_gray_line_capabilities",409);
    require(caps.contains("application_resources"),
        "unsupported_configuration_context",409);
    if (caps.contains("management_carriers")) {
      require(valid_management_descriptor(caps["management_carriers"], carrier),
              "unsupported_management_contract", 409);
      const auto management = strict_browser_json(read("management").body);
      require(valid_management_contract(management, carrier, device, boot, generation) &&
          management["schema"] == caps["management_carriers"]["schema"],
          "unsupported_management_contract", 409);
      config_limit=std::min(config_limit,management["limits"]["config"].get<std::size_t>());
    } else throw Rejected{409,"unsupported_management_contract"};
    if (method == "POST") require(drive_policy_fields(input["config"],caps),"invalid_gpio_drive",400);
    auto original = read("config");
    auto configuration = parsed(original);
    require(saved_config_document(configuration) && (configuration["config"].is_null() ||
        shape(configuration["config"], false, true)) && etag(original.etag));
    if (!configuration["config"].is_null()) require(drive_policy_fields(configuration["config"],caps),"invalid_remote_resource");
    const auto status = parsed(read("status"));
    require(status.contains("job") && status["job"].is_object(), "invalid_remote_response");
    const auto &job = status["job"];
    require(job.value("boot_id", "") == boot, "target_mismatch", 409);
    require(job.contains("output_active") && job["output_active"] == false &&
        job.contains("owner_id") && job["owner_id"].is_null() && job.contains("state") &&
        (job["state"] == "empty" || job["state"] == "complete" || job["state"] == "aborted" || job["state"] == "missed"),
        "remote_busy_or_output_unresolved", 409);
    Json application = nullptr, update = nullptr;
    require(caps.contains("configuration_updates"), "unsupported_configuration_updates", 409);
    const bool has_update = true;
    std::size_t update_limit = 2048;
    if (has_update) {
      update = caps["configuration_updates"];
      require(supported_descriptor(update,"configuration_updates"), "unsupported_configuration_updates", 409);
      update_limit = std::min<std::size_t>(2048, update["max_update_bytes"].get<std::size_t>());
      config_limit = std::min(config_limit, update["max_config_bytes"].get<std::size_t>());
    }
    if (caps.contains("application_resources")) {
      const auto &resources = caps["application_resources"];
      require(supported_descriptor(resources,"application_resources"), "unsupported_configuration_context",409);
      const auto r = read("application"); application = parsed(r);
      require(application_shape(application, target, carrier == "usb_physical") && application["schema"] == "application" &&
          drive_policy_observation(application["hardware"]["gpio_drive"],caps), "invalid_remote_response");
      config_limit=std::min(config_limit,application["capabilities"]["max_config_bytes"].get<std::size_t>());
      require(r.etag == original.etag, "configuration_context_changed", 409);
      require(application["station"]["storage_healthy"] == true && application["hardware"]["storage_healthy"] == true &&
          application["hardware"]["application_error"].is_null(), "remote_busy_or_output_unresolved", 409);
    } else require(!has_update, "unsupported_configuration_context", 409);
    const auto check = read("config");
    require(check.etag == original.etag && parsed(check) == configuration, "revision_conflict", 412);
    require(method != "POST" || revision == original.etag, "revision_conflict", 412);
    auto config = configuration["config"];
    const std::string strategy = "merge";
    Json reboot = application.at("reboot_required");
    Json expected_config_pins;
    if (method == "POST" && input["config"].contains("pins")) {
      expected_config_pins=normalized_plan(input["config"]["pins"],config.is_null()?true:config.at("pins").value("amplifier_active_high",true));
      require(plan_valid(expected_config_pins),"invalid_pin_plan",400);
    }
    if (method == "POST") {
      const auto &patch = input["config"];
      Json proposed=config.is_null()?Json::object():config;
      for (const auto &[name,value]:patch.items()) {
        if ((name=="gps" || name=="si5351") && value.is_null())
          proposed.erase(name);
        else if (name=="station" || name=="wifi") {
          for (const auto &[field,leaf]:value.items()) {
            if (name=="wifi" && field=="password" && leaf.is_null()) continue;
            proposed[name][field]=leaf;
          }
        } else proposed[name]=value;
      }
      if (!expected_config_pins.is_null()) proposed["pins"]=expected_config_pins;
      require(proposed.dump().size() <= config_limit, "configuration_too_large", 413);
      if (patch.contains("si5351") || (patch.contains("pins") && proposed.at("pins").at("engine")=="i2c")) {
        const auto readback=read("si5351");
        const auto observed=parsed(readback);
        validate_si5351_readback(observed,target,caps,readback.etag);
        require(readback.etag==original.etag,"revision_conflict",412);
        const auto &hardware=application.at("hardware");
        require(observed.at("execution_engine")==hardware.at("execution_engine") &&
            observed.at("storage_healthy")==hardware.at("storage_healthy") &&
            observed.at("pending_restart")==hardware.at("pending_restart") &&
            observed.at("saved")==((config.is_object() && config.contains("si5351")) ? config.at("si5351") : Json(nullptr)),
            "invalid_remote_resource");
      }
      if (proposed.contains("gps") || proposed.contains("si5351") || (proposed.contains("pins") && proposed["pins"].value("engine","")=="i2c")) {
        const auto filters=filter_selector_request(exchange,device,boot,"GET",{}, {},carrier,generation);
        success(filters);
        const auto checked_filters=parsed(filters);
        require(filters.etag==original.etag,"revision_conflict",412);
        require(checked_filters.contains("saved") && checked_filters["saved"].is_object() &&
            checked_filters["saved"].contains("selectors") &&
            si_allocation(proposed,checked_filters["saved"]["selectors"]) &&
            gps_contract::allocation(proposed,checked_filters["saved"]["selectors"]),"invalid_hardware_allocation",400);
        if (proposed.contains("si5351") && proposed["si5351"].is_object() &&
            proposed["si5351"].value("automatic_calibration",false))
          require(proposed.contains("gps") && proposed["gps"].is_object() &&
            gps_contract::settings(proposed["gps"]) && proposed["gps"]["enabled"]==true &&
            proposed["gps"]["pairing_qualified"]==true,"gps_required",400);
      }
      if ((carrier == "consumer_station" || carrier == "consumer_ap") && patch.contains("station")) {
        bool changed = config.is_null();
        for (const auto& field : patch["station"].items())
          changed = changed || config.is_null() || config["station"][field.key()] != field.value();
        if (changed)
          require(caps.contains("features") && caps["features"].is_object() &&
              caps["features"].contains("station_live_apply") &&
              caps["features"]["station_live_apply"].is_boolean() &&
              caps["features"]["station_live_apply"] == true,
              "consumer_setup_identity_required",409);
      }
      if (patch.contains("station") || patch.value("enabled",false))
        require(proposed.contains("station") && station_valid(proposed["station"],true),"invalid_station",400);
      const std::string resource = "config/update", verb = "POST";
      Json candidate{{"contract","Wsprry-Control/1"},{"schema","config-update"},
          {"target",target},{"mode","merge"},{"config",patch}};
      const auto payload = candidate.dump();
      require(payload.size() <= update_limit, "configuration_too_large", 413);
      attempted = true;
      auto r = exchange(resource, verb, payload, revision);
    if (auto refusal=commit_refusal(r); refusal) return *refusal;
    success(r);
      auto result = parsed(r);
      require(saved_config_document(result) && shape(result["config"], false, true) &&
          result["config"].dump().size() <= config_limit && etag(r.etag), "management_outcome_unknown");
      require(drive_policy_fields(result["config"],caps),"management_outcome_unknown");
      if (patch.contains("gpio_drive_ma"))
        require(result["config"]["gpio_drive_ma"]==patch["gpio_drive_ma"],"management_outcome_unknown");
      if (!expected_config_pins.is_null()) require(result["config"].at("pins").dump()==expected_config_pins.dump(),"management_outcome_unknown");
      if (patch.contains("gps")) require(patch["gps"].is_null()
          ? !result["config"].contains("gps")
          : result["config"].contains("gps") && result["config"]["gps"]==patch["gps"],"management_outcome_unknown");
      if (patch.contains("si5351")) require(patch["si5351"].is_null()
          ? !result["config"].contains("si5351")
          : result["config"].contains("si5351") && result["config"]["si5351"]==patch["si5351"],"management_outcome_unknown");
      config = result["config"]; original.etag = r.etag;
      reboot = result.contains("reboot_required") && result["reboot_required"].is_boolean()
          ? result["reboot_required"] : Json(nullptr);
      application = nullptr; // Pre-write active/saved observations are no longer current.
    }
    return {200, Json{{"contract","Wsprry-Control/1"},{"schema", "pico-settings"}, {"target", target}, {"config", config},
        {"update_strategy", strategy}, {"configuration_updates", update}, {"application", application},
        {"reboot_required", reboot}}.dump(), original.etag};
  } catch (const Rejected &e) {
    return {e.status, Json{{"error", {{"code", e.code}}}, {"mutation_attempted", attempted}}.dump(), {}};
  } catch (...) {
    return {502, Json{{"error", {{"code", attempted ? "management_outcome_unknown" : "invalid_remote_response"}}},
        {"mutation_attempted", attempted}}.dump(), {}};
  }
}
namespace {
const Json eligible = {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,26,27,28};
const unsigned pairs[12][3] = {{0,0,1},{0,4,5},{0,8,9},{0,12,13},{0,16,17},{0,20,21},
    {1,2,3},{1,6,7},{1,10,11},{1,14,15},{1,18,19},{1,26,27}};
bool whole(const Json &j, std::uint64_t maximum) {
  return j.is_number_integer() && j >= 0 && j <= maximum;
}
bool station_valid(const Json &j, bool extended = false) {
  static const std::regex call("[A-Z0-9]+(/[A-Z0-9]+)*"), extended_call("([A-Z0-9]+(/[A-Z0-9]+)*|<[A-Z0-9]+(/[A-Z0-9]+)*>)"), grid("[A-R]{2}[0-9]{2}([A-X]{2})?");
  const Json powers = {0,3,7,10,13,17,20,23,27,30,33,37,40,43,47,50,53,57,60};
  return fields(j, {"callsign", "locator", "power_dbm"}) && j["callsign"].is_string() &&
      j["callsign"] != "N0CALL" && j["callsign"] != "<N0CALL>" &&
      j["callsign"].get_ref<const std::string &>().size() >= 3 && j["callsign"].get_ref<const std::string &>().size() <= 12 &&
      std::regex_match(j["callsign"].get_ref<const std::string &>(), extended ? extended_call : call) && j["locator"].is_string() &&
      j["callsign"].get_ref<const std::string &>().find_first_of("ABCDEFGHIJKLMNOPQRSTUVWXYZ") != std::string::npos &&
      j["callsign"].get_ref<const std::string &>().find_first_of("0123456789") != std::string::npos &&
      std::regex_match(j["locator"].get_ref<const std::string &>(), grid) && j["power_dbm"].is_number_integer() &&
      std::find(powers.begin(), powers.end(), j["power_dbm"]) != powers.end();
}
bool plan_shape(const Json &p) {
  if (!fields(p, {"engine","rf_gp","i2c_pair","button_gp","amplifier_gp","lpf_gps","indicator","indicator_gp"},
      {"indicator_active_high", "amplifier_active_high"}) || (p["engine"] != "direct" && p["engine"] != "i2c") ||
      (p["indicator"] != "onboard_led" && p["indicator"] != "external" && p["indicator"] != "disabled") ||
      !p["lpf_gps"].is_array() || p["lpf_gps"].size() > 26 ||
      (p.contains("indicator_active_high") && !p["indicator_active_high"].is_boolean()) ||
      !p.contains("amplifier_active_high") || !p["amplifier_active_high"].is_boolean()) return false;
  for (const auto key : {"rf_gp","i2c_pair","button_gp","amplifier_gp","indicator_gp"})
    if (!p[key].is_null() && !whole(p[key], UINT32_MAX)) return false;
  for (const auto &gp : p["lpf_gps"]) if (!whole(gp, UINT32_MAX)) return false;
  return true;
}
// Independent interpretation of the frozen pin-allocation contract. Also checks
// the whole preview response, including partial ownership on a conflict.
Json review_plan(const Json &p) {
  Json result{{"valid",true},{"error",""},{"role",""},{"owner",""},{"gp",nullptr},
      {"owners",Json::object()},{"i2c_available",Json::array()},{"operational_supported",false},{"applied",false}};
  auto fail = [&](const char *error, const std::string &role) { result["valid"] = false; result["error"] = error; result["role"] = role; };
  auto claim = [&](const Json &gp, const std::string &role) {
    if (std::find(eligible.begin(),eligible.end(),gp) == eligible.end()) {
      fail("invalid_gp",role); result["gp"] = gp; return false;
    }
    const auto key = "GP" + std::to_string(gp.get<unsigned>());
    if (result["owners"].contains(key)) { fail("pin_conflict",role); result["gp"] = gp; result["owner"] = result["owners"][key]; return false; }
    result["owners"][key] = role; return true;
  };
  const bool direct = p["engine"] == "direct";
  if (direct ? p["rf_gp"].is_null() || !p["i2c_pair"].is_null() : !p["rf_gp"].is_null() || p["i2c_pair"].is_null())
    fail("engine_allocation","rf");
  if (result["valid"] == true && !p["rf_gp"].is_null()) (void)claim(p["rf_gp"],"rf");
  if (result["valid"] == true && !p["i2c_pair"].is_null()) {
    if (!whole(p["i2c_pair"],11)) fail("invalid_pair","i2c");
    else { const auto id = p["i2c_pair"].get<unsigned>(); if (claim(pairs[id][1],"i2c_sda")) (void)claim(pairs[id][2],"i2c_scl"); }
  }
  for (const auto &[key,role] : {std::pair{"button_gp","button"}, {"amplifier_gp","amplifier"}})
    if (result["valid"] == true && !p[key].is_null()) (void)claim(p[key],role);
  for (std::size_t i = 0; i < p["lpf_gps"].size() && result["valid"] == true; ++i)
    (void)claim(p["lpf_gps"][i], "lpf_" + std::to_string(i));
  if (result["valid"] == true) {
    if ((p["indicator"] == "external") == p["indicator_gp"].is_null()) fail("indicator_allocation","indicator");
    else if (!p["indicator_gp"].is_null()) (void)claim(p["indicator_gp"],"indicator");
  }
  for (const auto &pair : pairs) result["i2c_available"].push_back(
      !result["owners"].contains("GP" + std::to_string(pair[1])) && !result["owners"].contains("GP" + std::to_string(pair[2])));
  result["operational_supported"] = result["valid"] == true && p["lpf_gps"].empty();
  return result;
}
bool plan_valid(const Json &p) { return plan_shape(p) && review_plan(p)["operational_supported"] == true; }
void shared_application(const Json &j, const Json &target, bool usb = false) {
  require(j.dump().size() <= 4096 && application_shape(j,target,usb), "invalid_remote_resource");
  const auto &s = j["station"], &h = j["hardware"], &c = j["capabilities"], &r = j["recurrence"];
  require((s["station"].is_null() || station_valid(s["station"], j["schema"] == "application")) &&
      s["station"].is_null() == s["saved_generation"].is_null() &&
      (s["storage_healthy"] == true || s["station"].is_null()) &&
      h["saved"].is_null() == h["saved_generation"].is_null() &&
      (h["storage_healthy"] == true || h["saved"].is_null()) &&
      h["active"].is_null() == h["active_revision"].is_null(), "invalid_remote_resource");
  for (const auto key : {"saved","active"}) require(h[key].is_null() || plan_valid(h[key]), "invalid_remote_resource");
  require(c["unavailable"].size() <= 64,"invalid_resource_capabilities");
  std::set<std::string> unavailable;
  for (const auto &entry : c["unavailable"]) {
    const auto &name=entry.get_ref<const std::string&>();
    require(!name.empty() && name.size()<=80 && unavailable.insert(name).second,"invalid_resource_capabilities");
  }
  require(!unavailable.contains("amplifier") && !unavailable.contains("drive"),"unsupported_resource_capabilities",409);
  require(c["station_write"] == true && c["hardware_write"] == true && c["max_update_bytes"] > 0 && c["max_update_bytes"] <= 1024 &&
      c["max_config_bytes"] > 0 && c["max_config_bytes"] <= 4096 && c["recurrence_authorities"] == Json::array({"member"}) &&
      c["autonomous_modes"] == Json::array({"wspr"}),
      "unsupported_resource_capabilities",409);
  for (const auto &schedule : r["schedules"]) {
    require(whole(schedule["period_s"],86400) && schedule["period_s"] >= 120 && whole(schedule["phase_s"],86280), "invalid_remote_resource");
    const auto period = schedule["period_s"].get<unsigned>(), phase = schedule["phase_s"].get<unsigned>();
    require(86400 % period == 0 && period % 120 == 0 && phase < period && phase % 120 == 0, "invalid_remote_resource");
  }
  require(h["application_error"].is_null() || (h["pending_restart"] == true && j["reboot_required"] == true), "invalid_remote_resource");
  require(h["pending_restart"] != true || j["reboot_required"] == true, "invalid_remote_resource");
  require(s["storage_healthy"] == h["storage_healthy"] &&
      (s["saved_generation"].is_null() || h["saved_generation"].is_null() || s["saved_generation"] == h["saved_generation"]), "invalid_remote_resource");
  require(h["saved"].is_null() || h["active"].is_null() || h["saved"] == h["active"] || h["pending_restart"] == true, "invalid_remote_resource");
  require(r["enabled"] == false || !r["schedules"].empty(), "invalid_remote_resource");
  for (std::size_t i=0;i<r["schedules"].size();++i) for (std::size_t k=0;k<i;++k) {
    const auto &a=r["schedules"][i], &b=r["schedules"][k];
    const auto pa=a["period_s"].get<unsigned>(), pb=b["period_s"].get<unsigned>();
    const auto fa=a["phase_s"].get<unsigned>(), fb=b["phase_s"].get<unsigned>();
    for (unsigned slot=fa;slot<86400;slot+=pa) require(slot < fb || (slot-fb)%pb != 0,"invalid_remote_resource");
  }
}
void pin_choice_values(const Json &c) {
  require(fields(c,{"schema","numbering","eligible_gps","i2c_pairs","indicator_choices","activation_supported","adapter_support"}) &&
      c["schema"] == "pins" && c["numbering"] == "pico_gp" && c["eligible_gps"] == eligible &&
      c["indicator_choices"] == Json::array({"onboard_led","external","disabled"}) && c["activation_supported"] == true &&
      c["adapter_support"] == Json{{"rf","configurable_pio_gpio"},{"button","configurable_active_low_when_enabled"},
        {"indicator","configurable_shared_cues_and_tx"},{"amplifier",true},{"lpf",false},{"i2c_rf",true}} &&
      c["i2c_pairs"].is_array() && c["i2c_pairs"].size() == 12, "unsupported_pin_capabilities",409);
  for (unsigned i=0;i<12;++i) {
    const auto &p = c["i2c_pairs"][i];
    require(fields(p,{"id","controller","sda_gp","scl_gp"}), "invalid_remote_pins");
    for (const auto key : {"id","controller","sda_gp","scl_gp"}) require(p[key].is_number_integer(), "invalid_remote_pins");
    require(p == Json{{"id",i},{"controller",pairs[i][0]},{"sda_gp",pairs[i][1]},{"scl_gp",pairs[i][2]}}, "unsupported_pin_capabilities",409);
  }
  for (const auto &gp : c["eligible_gps"]) require(gp.is_number_integer(),"invalid_remote_pins");
}
void pin_choices(const Json &j) {
  require(fields(j,{"choices","active"}) && plan_valid(j["active"]), "invalid_remote_pins");
  pin_choice_values(j["choices"]);
}
}
namespace {
bool progress_fields(const Json &j) {
  return fields(j, {}, {"callsign","locator","power_dbm","enabled","schedules",
      "expires_utc_s","pins","frequency_policy","wifi","ntp_ipv4","gpio_drive_ma"});
}
bool progress_outcomes(const Json &j) {
  if (!progress_fields(j)) return false;
  for (const auto &v : j) if (v != "saved" && v != "cleared" && v != "invalid") return false;
  return true;
}
bool progress_station(const Json &j) {
  if (!fields(j,{"callsign","locator","power_dbm"})) return false;
  for (const auto &[key,value] : j.items()) {
    if (value.is_null()) continue;
    Json candidate{{"callsign","AA0NT"},{"locator","EM18"},{"power_dbm",0}};
    candidate[key]=value;
    if (!station_valid(candidate,true)) return false;
  }
  return true;
}
std::string progress_receipt(const std::string &body) {
  unsigned char bytes[SHA256_DIGEST_LENGTH];
  SHA256(reinterpret_cast<const unsigned char *>(body.data()),body.size(),bytes);
  static constexpr char hex[]="0123456789abcdef";
  std::string result;
  for (const auto byte : bytes) { result+=hex[byte>>4]; result+=hex[byte&15]; }
  return result;
}
Json progress_readback(const PicoHttpResponse &response, const Json &target, bool acknowledgement = false) {
  success(response);
  require(response.body.size()<=4096 && etag(response.etag),"invalid_remote_progress");
  const auto v=parsed(response);
  require(fields(v,{"schema","target","draft_revision","config_revision","profile_revision","fields",
      "last_receipt","last_outcomes","applied_station","station","station_complete","complete",
      "apply_domains","wspr_plan","schedule_enabled","schedule_suspended","matches_applied"},
      acknowledgement ? std::initializer_list<const char *>{"outcomes","request_id"} : std::initializer_list<const char *>{}) &&
      v["schema"]=="progress" && v["target"]==target &&
      decimal(v["draft_revision"]) && decimal(v["config_revision"]) && decimal(v["profile_revision"]) &&
      progress_fields(v["fields"]) && v["fields"].dump().size()<=1400 && progress_outcomes(v["last_outcomes"]) &&
      progress_station(v["station"]) && (v["applied_station"].is_null() || station_valid(v["applied_station"],true)) &&
      fields(v["apply_domains"],{"station","network","radio","all","drive"}),"invalid_remote_progress");
  for (const auto key : {"station_complete","complete","schedule_enabled","schedule_suspended","matches_applied"})
    require(v[key].is_boolean(),"invalid_remote_progress");
  for (const auto &value : v["apply_domains"]) require(value.is_boolean(),"invalid_remote_progress");
  require(v["last_receipt"].is_null() || (v["last_receipt"].is_string() &&
      std::regex_match(v["last_receipt"].get<std::string>(),std::regex("[0-9a-f]{64}"))),"invalid_remote_progress");
  require(v["station_complete"]==station_valid(v["station"],true),"invalid_remote_progress");
  for (const auto &[key,value] : v["fields"].items()) {
    if (key=="callsign" || key=="locator" || key=="power_dbm") {
      require(value==v["station"][key],"invalid_remote_progress");
    }
    if (value.is_null()) continue;
    if (key=="callsign" || key=="locator" || key=="power_dbm") {
      auto station=v["station"]; station[key]=value;
      require(progress_station(station) && value==v["station"][key],"invalid_remote_progress");
    } else if (key=="enabled") require(value.is_boolean(),"invalid_remote_progress");
    else if (key=="wifi") require(fields(value,{"ssid","password"}) && value["ssid"].is_string() &&
        value["ssid"].get_ref<const std::string &>().size()<=32 && value["password"].is_null(),"invalid_remote_progress");
    else if (key=="ntp_ipv4") require(value.is_string() && value.get_ref<const std::string &>().size()<=253,"invalid_remote_progress");
    else if (key=="expires_utc_s") require(whole(value,2147483647),"invalid_remote_progress");
    else if (key=="gpio_drive_ma") require(value.is_number_integer() && (value==2 || value==4 || value==8 || value==12),"invalid_remote_progress");
    else if (key=="pins") require(plan_valid(value),"invalid_remote_progress");
    else if (key=="frequency_policy") require(fields(value,{"allow_unqualified_frequency","allow_non_amateur_frequency"}) &&
        value["allow_unqualified_frequency"].is_boolean() && value["allow_non_amateur_frequency"].is_boolean() &&
        (value["allow_non_amateur_frequency"]==false || value["allow_unqualified_frequency"]==true),"invalid_remote_progress");
    else {
      require(value.is_array() && value.size()<=8,"invalid_remote_progress");
      for (const auto &row : value) require(fields(row,{"period_s","phase_s"}) &&
          whole(row["period_s"],86400) && row["period_s"]>=120 && whole(row["phase_s"],86399),"invalid_remote_progress");
    }
  }
  require(v["wspr_plan"].is_null() || (fields(v["wspr_plan"],{"schema","supported","frame_types","frames",
      "slot_separation_s","rationale","type2_ambiguous","alternate_callsign"}) &&
      v["wspr_plan"]["schema"]=="wspr-plan" && v["wspr_plan"]["supported"].is_boolean() &&
      v["wspr_plan"]["frame_types"].is_array() && whole(v["wspr_plan"]["frames"],2) &&
      v["wspr_plan"]["frames"]==v["wspr_plan"]["frame_types"].size() &&
      v["wspr_plan"]["slot_separation_s"].is_number_integer() && v["wspr_plan"]["slot_separation_s"]==120 &&
      v["wspr_plan"]["rationale"].is_string() && v["wspr_plan"]["rationale"].get_ref<const std::string &>().size()<=512 &&
      v["wspr_plan"]["type2_ambiguous"].is_boolean() &&
      (v["wspr_plan"]["alternate_callsign"].is_null() || v["wspr_plan"]["alternate_callsign"].is_string())),"invalid_remote_progress");
  if (acknowledgement) require(v.contains("outcomes") && v.contains("request_id") && progress_outcomes(v["outcomes"]) &&
      v["request_id"].is_string() && identity(v["request_id"].get<std::string>()),"invalid_remote_progress");
  return v;
}
} // namespace
PicoHttpResponse pico_progress_request(const PicoManagementExchange &exchange,
    const std::string &device, const std::string &boot, const std::string &resource,
    const std::string &method, const std::string &body, const std::string &revision,
    const std::string &carrier, const std::string &generation) {
  bool attempted=false;
  try {
    const bool update=resource=="progress/update" && method=="POST";
    const bool apply=resource=="progress/apply" && method=="POST";
    require(update || apply || (resource=="progress" && method=="GET"),"not_found",404);
    require(identity(device) && identity(boot),"member_identity_unavailable",409);
    require(body.size()<=(apply?512U:2048U),"body_too_large",413);
    const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
    Json input;
    if (method=="POST") {
      require(etag(revision),"revision_required",428);
      try { input=control_document(body); } catch (...) { throw Rejected{400,"invalid_json"}; }
      require(input.is_object() && input.contains("schema") && input["schema"]=="progress" &&
          input.contains("target") && input["target"]==target,"invalid_progress",400);
      if (update) require(fields(input,{"schema","target","request_id","fields"}) &&
          input["request_id"].is_string() && identity(input["request_id"].get<std::string>()) &&
          progress_fields(input["fields"]) && !input["fields"].empty(),"invalid_progress",400);
      else require(fields(input,{"schema","target","application"}) &&
          fields(input["application"],{"draft_revision","domain"}) && decimal(input["application"]["draft_revision"]) &&
          input["application"]["draft_revision"]!="0" && (input["application"]["domain"]=="station" ||
          input["application"]["domain"]=="network" || input["application"]["domain"]=="radio" ||
          input["application"]["domain"]=="all" || input["application"]["domain"]=="drive"),"invalid_progress_application",400);
    }
    const auto read=[&](const std::string &path) { auto r=exchange(path,"GET",{},{}); success(r); return r; };
    const auto caps=parsed(read("capabilities"),true);
    require(caps.is_object(),"unsupported_remote_contract",409);
    require(caps.contains("saved_progress"),"saved_progress_unavailable",409);
    require(supported_descriptor(caps["saved_progress"],"saved_progress"),"unsupported_saved_progress",409);
    require(method=="GET" || body.size()<=caps["saved_progress"]["max_bytes"].get<std::size_t>(),"body_too_large",413);
    if (caps.contains("management_carriers")) {
      require(valid_management_descriptor(caps["management_carriers"],carrier),
          "unsupported_management_contract",409);
      const auto management=strict_browser_json(read("management").body);
      require(valid_management_contract(management,carrier,device,boot,generation) &&
          management["schema"]==caps["management_carriers"]["schema"],"unsupported_management_contract",409);
    } else require(carrier=="engineering_mtls","unsupported_management_contract",409);
    const auto before=read("progress"); const auto old=progress_readback(before,target);
    require(drive_policy_fields(old["fields"],caps,true),"invalid_remote_progress");
    if (update) require(drive_policy_fields(input["fields"],caps,true),"invalid_gpio_drive",400);
    if (method=="GET") return before;
    require(before.etag==revision,"revision_conflict",412);
    Json expected_pins;
    if (update && input["fields"].contains("pins") && !input["fields"]["pins"].is_null()) {
      expected_pins=input["fields"]["pins"];
      require(expected_pins.is_object(),"invalid_pin_plan",400);
      if (!expected_pins.contains("amplifier_active_high")) {
        bool polarity=true;
        if (old["fields"].contains("pins") && !old["fields"]["pins"].is_null())
          polarity=old["fields"]["pins"].at("amplifier_active_high").get<bool>();
        else {
          const auto saved_response=read("config");const auto saved=parsed(saved_response);
          require(saved_config_document(saved) && (saved["config"].is_null() || shape(saved["config"],false,true)),"invalid_remote_resource");
          require(saved_response.etag==before.etag,"configuration_context_changed",409);
          if (!saved["config"].is_null()) polarity=saved["config"].at("pins").value("amplifier_active_high",true);
        }
        expected_pins["amplifier_active_high"]=polarity;
      }
      if (!expected_pins.contains("indicator_active_high")) expected_pins["indicator_active_high"]=true;
      require(plan_valid(expected_pins),"invalid_pin_plan",400);
    }
    const bool apply_drive=apply && input["application"]["domain"]=="drive";
    if (apply) {
      const auto domain=input["application"]["domain"].get<std::string>();
      require(input["application"]["draft_revision"]==old["draft_revision"] && old["apply_domains"][domain]==true,
          "invalid_progress_application",409);
      if (apply_drive)
        require(old["fields"].contains("gpio_drive_ma") && drive_policy_value(old["fields"]["gpio_drive_ma"],caps),
                "invalid_progress_application",409);
      if (carrier != "usb_physical" &&
          (domain == "station" || domain == "network" || domain == "all")) {
        require(caps.contains("features") &&
                    caps["features"].contains("consumer_setup_identity") &&
                    caps["features"]["consumer_setup_identity"].is_boolean(),
                "invalid_remote_resource");
        require(!caps["features"].contains("station_live_apply") ||
                    caps["features"]["station_live_apply"].is_boolean(),
                "invalid_remote_resource");
        const bool live_station =
            domain == "station" &&
            (carrier == "consumer_station" || carrier == "consumer_ap") &&
            caps["features"].value("station_live_apply", false);
        require(caps["features"]["consumer_setup_identity"] == false ||
                    live_station,
                "consumer_setup_identity_required", 409);
      }
    }
    const auto status=parsed(read("status")); const auto &job=status.at("job");
    require(job.at("boot_id")==boot && job.at("output_active")==false && job.at("owner_id").is_null() &&
        (job.at("state")=="empty" || job.at("state")=="complete" || job.at("state")=="aborted" || job.at("state")=="missed"),
        "remote_busy_or_output_unresolved",409);
    // Consumer-Radio embeds parsed JSON inside an encrypted envelope. Freeze
    // identical canonical bytes for every carrier before hashing the receipt.
    input["contract"] = control_contract;
    const auto wire_body=input.dump();
    require(wire_body.size()<=(apply?512U:2048U),"body_too_large",413);
    attempted=true; const auto result=exchange(resource,"POST",wire_body,revision); success(result);
    const auto after_response=read("progress"); const auto after=progress_readback(after_response,target);
    require(drive_policy_fields(after["fields"],caps,true),"management_outcome_unknown");
    require(result.etag==after_response.etag,"management_outcome_unknown");
    if (update) {
      const auto ack=progress_readback(result,target,true);
      require(ack["request_id"]==input["request_id"] && ack["outcomes"].size()==input["fields"].size(),"management_outcome_unknown");
      for (const auto key : {"applied_station","config_revision","profile_revision","schedule_enabled","schedule_suspended"})
        require(after[key]==old[key],"management_outcome_unknown");
      for (const auto &[key,value] : old["fields"].items()) if (!input["fields"].contains(key))
        require(after["fields"].contains(key) && after["fields"][key]==value,"management_outcome_unknown");
      for (const auto &[key,value] : after["fields"].items()) {
        (void)value;
        require(input["fields"].contains(key) || old["fields"].contains(key),"management_outcome_unknown");
      }
      bool accepted=false;
      for (const auto &[key,value] : input["fields"].items()) {
        require(ack["outcomes"].contains(key),"management_outcome_unknown");
        const auto &outcome=ack["outcomes"][key];
        if (outcome=="invalid") {
          require(after["fields"].contains(key)==old["fields"].contains(key) &&
              (!old["fields"].contains(key) || after["fields"][key]==old["fields"][key]),"management_outcome_unknown");
          continue;
        }
        accepted=true;
        require(outcome==(value.is_null()?"cleared":"saved") && after["fields"].contains(key),"management_outcome_unknown");
        if (key=="wifi" && !value.is_null()) require(after["fields"][key]==Json{{"ssid",value.at("ssid")},{"password",nullptr}},"management_outcome_unknown");
        else if (key=="pins" && !value.is_null()) {
          require(after["fields"][key]==expected_pins,"management_outcome_unknown");
        } else require(after["fields"][key]==value,"management_outcome_unknown");
      }
      auto projection=ack; projection.erase("outcomes"); projection.erase("request_id");
      require(projection==after,"management_outcome_unknown");
      if (accepted) require(after["last_receipt"]==progress_receipt(wire_body) && after["last_outcomes"]==ack["outcomes"] &&
          std::stoull(after["draft_revision"].get<std::string>())>std::stoull(old["draft_revision"].get<std::string>()) &&
          after_response.etag!=revision,"management_outcome_unknown");
      else require(after==old && after_response.etag==revision,"management_outcome_unknown");
      return result;
    }
    if (apply_drive) {
      const auto acknowledged=progress_readback(result,target);
      require(acknowledged==after,"management_outcome_unknown");
      for (const auto key : {"draft_revision","fields","last_receipt","last_outcomes","applied_station",
                            "profile_revision","schedule_enabled","schedule_suspended"})
        require(after[key]==old[key],"management_outcome_unknown");
      const auto drive_response=read("gpio-drive");
      const auto drive=parsed(drive_response);
      require(drive_response.etag==result.etag && drive_shape(drive,target) &&
              drive_policy_observation(drive,caps) && drive["storage_healthy"]==true &&
              drive["saved"]==old["fields"]["gpio_drive_ma"],"management_outcome_unknown");
      return result;
    }
    const auto applied=parsed(result);
    require(fields(applied,{"config"},{"reboot_required"}) && shape(applied["config"],false,true) &&
        (!applied.contains("reboot_required") || applied["reboot_required"].is_boolean()),"management_outcome_unknown");
    require(drive_policy_fields(applied["config"],caps),"management_outcome_unknown");
    if (input["application"]["domain"]=="station") require(applied["config"].contains("station") &&
        applied["config"]["station"]==old["station"] && after["applied_station"]==old["station"],"management_outcome_unknown");
    // Preserve the existing USB apply API's complete-configuration result.
    // The validated progress readback above confirms the effect, but is not a
    // replacement wire schema for clients of this established route.
    return result;
  } catch (const Rejected &e) {
    return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",attempted}}.dump(),{}};
  } catch (...) {
    return {502,Json{{"error",{{"code",attempted?"management_outcome_unknown":"invalid_remote_progress"}}},{"mutation_attempted",attempted}}.dump(),{}};
  }
}
namespace {
PicoHttpResponse gpio_drive_progress_request(const PicoManagementExchange &exchange,
    const std::string &device, const std::string &boot, const std::string &method,
    const std::string &body, const std::string &revision,
    const std::string &carrier, const std::string &generation) {
  if (method != "GET" && method != "PUT" && method != "POST")
    return {404, R"({"error":{"code":"not_found"}})", {}};
  return pico_progress_request(exchange,device,boot,
      method == "GET" ? "progress" : method == "PUT" ? "progress/update" : "progress/apply",
      method == "GET" ? "GET" : "POST",body,revision,carrier,generation);
}

bool valid_filter_settings(const Json &v) {
  if (!v.is_object() || !v.contains("backend") || !v.contains("policy") ||
      !v.contains("release_ms") || !v.contains("settle_ms") || !v.contains("ranges") ||
      !(v["policy"]=="fixed_manual" || v["policy"]=="required") ||
      !v["ranges"].is_array() || v.dump().size()>2816) return false;
  const auto number=[](const Json &n,unsigned low,unsigned high) { return n.is_number_integer() && n>=low && n<=high; };
  const auto gp=[&](const Json &n) { return number(n,0,22) || number(n,26,28); };
  const auto name=[](const Json &n) {
    static const std::regex pattern("[A-Za-z0-9_/-]([A-Za-z0-9 _/-]{0,14}[A-Za-z0-9_/-])?");
    return n.is_string() && std::regex_match(n.get_ref<const std::string&>(),pattern);
  };
  if (!number(v["release_ms"],0,250) || !number(v["settle_ms"],0,250)) return false;
  if (v["backend"]=="i2c") {
    if (!fields(v,{"backend","policy","release_ms","settle_ms","sda","scl","variant","address","mode",
                    "inversion_mask","idle","intermediate","labels","ranges"}) ||
        !gp(v["sda"]) || !gp(v["scl"]) || v["sda"].get<unsigned>()%2 || v["scl"]!=v["sda"].get<unsigned>()+1 ||
        !((v["variant"]=="pcf8574" && number(v["address"],32,39)) ||
          (v["variant"]=="pcf8574a" && number(v["address"],56,63))) ||
        !(v["mode"]=="simple" || v["mode"]=="binary") ||
        !number(v["inversion_mask"],0,255) || !number(v["idle"],0,255) ||
        !(v["intermediate"].is_null() || number(v["intermediate"],0,255)) ||
        !v["labels"].is_array() || v["labels"].size()!=8 || v["ranges"].size()>16 ||
        !std::all_of(v["labels"].begin(),v["labels"].end(),name)) return false;
    std::set<std::string> ranges;
    for (std::size_t i=0;i<v["ranges"].size();++i) {
      const auto &r=v["ranges"][i];
      if (!fields(r,{"name","channel","binary","low_hz","high_hz"}) || !name(r["name"]) ||
          !ranges.insert(r["name"].get<std::string>()).second || !number(r["low_hz"],1,1000000000) ||
          !number(r["high_hz"],1,1000000000) || r["low_hz"]>r["high_hz"] ||
          !(r["channel"].is_null() || number(r["channel"],1,8)) ||
          !(r["binary"].is_null() || number(r["binary"],0,255))) return false;
      for (std::size_t j=0;j<i;++j) {
        const auto &p=v["ranges"][j];
        if (p["low_hz"]>r["high_hz"] || r["low_hz"]>p["high_hz"]) continue;
        for (const auto *key:{"channel","binary"})
          if (!p[key].is_null() && !r[key].is_null() && r[key]!=p[key]) return false;
      }
    }
    return true;
  }
  if (!fields(v,{"backend","policy","release_ms","settle_ms","selectors","ranges"}) ||
      v["backend"]!="gpio" || !v["selectors"].is_array() || v["selectors"].size()>5 ||
      v["ranges"].size()>10) return false;
  std::set<unsigned> ids,pins; std::set<std::string> names;
  for (const auto &o:v["selectors"]) {
    if (!fields(o,{"id","name","gp","active_high"}) || !number(o["id"],1,5) || !name(o["name"]) || !gp(o["gp"]) || !o["active_high"].is_boolean()) return false;
    if (!ids.insert(o["id"].get<unsigned>()).second || !pins.insert(o["gp"].get<unsigned>()).second || !names.insert(o["name"].get<std::string>()).second) return false;
  }
  names.clear();
  for (const auto &r:v["ranges"]) {
    if (!fields(r,{"name","selector","low_hz","high_hz"}) || !name(r["name"]) || !number(r["selector"],1,5) || !ids.contains(r["selector"].get<unsigned>()) ||
        !number(r["low_hz"],1,1000000000) || !number(r["high_hz"],1,1000000000) || r["low_hz"]>r["high_hz"] || !names.insert(r["name"].get<std::string>()).second) return false;
    for (const auto &p:v["ranges"])
      if (fields(p,{"name","selector","low_hz","high_hz"}) && p["selector"]!=r["selector"] && r["low_hz"]<=p["high_hz"] && p["low_hz"]<=r["high_hz"]) return false;
  }
  return true;
}
bool filter_allocation(const Json &value, const Json &reserved) {
  for (const auto &pin:reserved) {
    if (value["backend"]=="gpio") {
      for (const auto &o:value["selectors"]) if (o["gp"]==pin["gp"]) return false;
    } else {
      for (const auto *role:{"sda","scl"}) {
        const auto own_role=std::string("i2c_")+role;
        if (pin["gp"]==value[role] && pin["role"]!=own_role) return false;
        if (pin["role"]==own_role && pin["gp"]!=value[role] &&
            ((pin["gp"].get<unsigned>()/2)%2)==((value[role].get<unsigned>()/2)%2)) return false;
      }
    }
  }
  return true;
}
bool filter_runtime(const Json &v) {
  const auto &r=v["runtime"], &boot=v["boot_active"];
  if (boot.is_null()) return r.is_null() && v["saved"].is_null() && !v["cleanup_pending"].get<bool>();
  if (!r.is_object() || !r.contains("backend") || r["backend"]!=boot["backend"] || !r.contains("stage")) return false;
  const auto &stage=r["stage"];
  if (r["backend"]=="gpio") {
    if (!fields(r,{"backend","stage","id"}) || v["cleanup_pending"]==true) return false;
    if (stage=="idle" || stage=="unknown") return r["id"].is_null();
    return stage=="selected" && boot["policy"]=="required" && v["output_active"]==true &&
           r["id"].is_number_integer() && std::any_of(boot["selectors"].begin(),boot["selectors"].end(),
                [&](const auto &o){return r["id"]==o["id"];});
  }
  const auto byte=[](const Json &v){return v.is_number_integer() && v>=0 && v<=255;};
  if (!fields(r,{"backend","stage","logical","last_ack","fault"}) || !r["fault"].is_boolean() ||
      !(r["last_ack"].is_null() || byte(r["last_ack"])) || (v["cleanup_pending"]==true && v["rf_active"]==true)) return false;
  if (stage=="unknown") return r["logical"].is_null();
  if (!byte(r["logical"]) || !byte(r["last_ack"]) ||
      (r["logical"].get<unsigned>()^boot["inversion_mask"].get<unsigned>())!=r["last_ack"]) return false;
  if (stage=="idle") return r["logical"]==boot["idle"];
  return boot["policy"]=="required" && ((stage=="intermediate" && r["logical"]==boot["intermediate"]) ||
           (stage=="selected" && v["output_active"]==true));
}
PicoHttpResponse filter_selector_request(const PicoManagementExchange &exchange,
    const std::string &device,const std::string &boot,const std::string &method,
    const std::string &body,const std::string &revision,const std::string &carrier,const std::string &generation) {
  bool attempted=false;
  try {
    require(identity(device) && identity(boot),"member_identity_unavailable",409);
    require(method=="GET" || method=="PUT","not_found",404);
    require(body.size()<=3072,"body_too_large",413);
    const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
    Json input;
    if (method=="PUT") {
      require(etag(revision),"revision_required",428);
      try {input=control_document(body);} catch (...) {throw Rejected{400,"invalid_json"};}
      require(fields(input,{"schema","target","settings"}) && input["schema"]=="filter-selector" && input["target"]==target && valid_filter_settings(input["settings"]),"invalid_filter_settings",400);
    }
    const auto caps_response=exchange("capabilities","GET",{},{});success(caps_response);const auto caps=parsed(caps_response,true);
    require(caps.is_object() && caps.contains("filter_selector") && supported_descriptor(caps["filter_selector"],"filter_selector"),"filter_selector_unavailable",409);
    require(caps.contains("management_carriers") && valid_management_descriptor(caps["management_carriers"],carrier),"unsupported_management_contract",409);
    const auto management_response=exchange("management","GET",{},{});success(management_response);const auto management=strict_browser_json(management_response.body);
    require(valid_management_contract(management,carrier,device,boot,generation) && management["schema"]==caps["management_carriers"]["schema"],"unsupported_management_contract",409);
    const auto read=[&] {
      auto r=exchange("filter-selector","GET",{},{});success(r);const auto v=parsed(r);
      require(fields(v,{"schema","target","saved","boot_active","pending_restart","runtime","cleanup_pending","admission_error","output_active","rf_active","storage_healthy","reserved"}) && v["schema"]=="filter-selector" && v["target"]==target && etag(r.etag),"invalid_remote_resource");
      for (const auto key:{"pending_restart","cleanup_pending","output_active","rf_active","storage_healthy"})require(v[key].is_boolean(),"invalid_remote_resource");
      require((v["saved"].is_null() || valid_filter_settings(v["saved"])) && (v["boot_active"].is_null() || valid_filter_settings(v["boot_active"])) && v["storage_healthy"]==(!v["saved"].is_null() && !v["boot_active"].is_null()),"invalid_remote_resource");
      require(v["admission_error"].is_null() || v["admission_error"]=="filter_coverage_required","invalid_remote_resource");
      require(v["reserved"].is_array() && v["reserved"].size()<=26,"invalid_remote_resource");std::set<unsigned> reserved;
      for(const auto &p:v["reserved"]) {
        require(fields(p,{"gp","role"}) && p["gp"].is_number_integer() && ((p["gp"]>=0 && p["gp"]<=22)||(p["gp"]>=26 && p["gp"]<=28)) &&
            (p["role"]=="rf" || p["role"]=="button" || p["role"]=="amplifier" || p["role"]=="indicator" || p["role"]=="i2c_sda" || p["role"]=="i2c_scl" || p["role"]=="loopback" || p["role"]=="si5351_gate" || p["role"]=="gps_rx" || p["role"]=="gps_pps" || p["role"]=="gps_tx"),"invalid_remote_resource");
        require(reserved.insert(p["gp"].get<unsigned>()).second,"invalid_remote_resource");
      }
      if(!v["saved"].is_null()) require(filter_allocation(v["saved"],v["reserved"]),"invalid_remote_resource");
      require(v["saved"].is_null() || v["boot_active"].is_null() || v["saved"]==v["boot_active"] || v["pending_restart"]==true,"invalid_remote_resource");
      require(v["rf_active"]==false || v["output_active"]==true,"invalid_remote_resource");
      require(r.body.size()<=8192 && filter_runtime(v),"invalid_remote_resource");
      return r;
    };
    const auto before=read();if(method=="GET")return before;
    require(before.etag==revision,"revision_conflict",412);const auto state=parsed(before);
    require(state["storage_healthy"]==true && state["runtime"]["stage"]=="idle" && !state["runtime"].value("fault",false) && state["cleanup_pending"]==false && state["output_active"]==false,"remote_busy_or_output_unresolved",409);
    require(filter_allocation(input["settings"],state["reserved"]),"filter_pin_conflict",400);
    const auto status_response=exchange("status","GET",{},{});success(status_response);const auto status=parsed(status_response);
    require(status.is_object() && status.contains("job") && status["job"].is_object(),"invalid_remote_resource");const auto &job=status["job"];
    require(job.contains("boot_id") && job["boot_id"]==boot && job.contains("output_active") && job["output_active"]==false && job.contains("owner_id") && job["owner_id"].is_null() && job.contains("state") &&
        (job["state"]=="empty" || job["state"]=="complete" || job["state"]=="aborted" || job["state"]=="missed"),"remote_busy_or_output_unresolved",409);
    attempted=true;const auto result=exchange("filter-selector","PUT",body,revision);
    if (auto refusal=commit_refusal(result)) return *refusal;
    success(result);const auto confirmed=read();
    require(result.etag!=revision && result.etag==confirmed.etag && parsed(result)==parsed(confirmed) && parsed(confirmed)["saved"]==input["settings"],"management_outcome_unknown");return result;
  } catch (const Rejected &e) {return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",attempted}}.dump(),{}};}
    catch (...) {return {502,Json{{"error",{{"code",attempted?"management_outcome_unknown":"invalid_remote_resource"}}},{"mutation_attempted",attempted}}.dump(),{}};}
}

PicoHttpResponse amplifier_timing_request(const PicoManagementExchange &exchange,
    const std::string &device, const std::string &boot, const std::string &method,
    const std::string &body, const std::string &revision,
    const std::string &carrier, const std::string &generation) {
  bool attempted = false;
  try {
    require(identity(device) && identity(boot),"member_identity_unavailable",409);
    require(method == "GET" || method == "PUT","not_found",404);
    require(body.size() <= 1024,"body_too_large",413);
    const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
    Json timing_minimum=0, timing_maximum=1000;
    const auto timing = [&](const Json &v) {
      if (!fields(v,{"lead_ms","tail_ms"})) return false;
      for (const auto key : {"lead_ms","tail_ms"})
        if (!v[key].is_number_integer() || v[key] < timing_minimum || v[key] > timing_maximum) return false;
      return true;
    };
    Json input;
    if (method == "PUT") {
      require(etag(revision),"revision_required",428);
      try { input = control_document(body); } catch (...) { throw Rejected{400,"invalid_json"}; }
      require(fields(input,{"schema","target","timing"}) && input["schema"] == "amplifier-timing" &&
          input["target"] == target && timing(input["timing"]),"invalid_amplifier_timing",400);
    }
    const auto caps_response=exchange("capabilities","GET",{},{}); success(caps_response);
    const auto caps=parsed(caps_response,true);
    require(caps.is_object() && caps.contains("amplifier_timing") && supported_descriptor(caps["amplifier_timing"],"amplifier_timing"),
        "amplifier_timing_unavailable",409);
    timing_minimum=caps["amplifier_timing"]["minimum"];
    timing_maximum=caps["amplifier_timing"]["maximum"];
    if (method == "PUT") require(timing(input["timing"]),"invalid_amplifier_timing",400);
    require(caps.contains("management_carriers") && valid_management_descriptor(caps["management_carriers"],carrier),
        "unsupported_management_contract",409);
    const auto management_response=exchange("management","GET",{},{}); success(management_response);
    const auto management=strict_browser_json(management_response.body);
    require(valid_management_contract(management,carrier,device,boot,generation) &&
        management["schema"] == caps["management_carriers"]["schema"],"unsupported_management_contract",409);
    const auto read = [&] {
      auto r=exchange("amplifier-timing","GET",{},{}); success(r);
      const auto v=parsed(r);
      require(fields(v,{"schema","target","saved","boot_active","pending_restart","phase","output_active","rf_active","storage_healthy"}) &&
          v["schema"] == "amplifier-timing" && v["target"] == target && etag(r.etag),"invalid_remote_resource");
      require((v["saved"].is_null() || timing(v["saved"])) && (v["boot_active"].is_null() || timing(v["boot_active"])),"invalid_remote_resource");
      for (const auto key : {"pending_restart","output_active","rf_active","storage_healthy"}) require(v[key].is_boolean(),"invalid_remote_resource");
      require(v["phase"] == "inactive" || v["phase"] == "waiting" || v["phase"] == "lead" || v["phase"] == "rf" ||
          v["phase"] == "tail" || v["phase"] == "fault","invalid_remote_resource");
      require(v["rf_active"] == (v["phase"] == "rf") &&
          (!(v["phase"] == "lead" || v["phase"] == "rf" || v["phase"] == "tail") || v["output_active"] == true),"invalid_remote_resource");
      require(v["saved"].is_null() || v["boot_active"].is_null() || v["saved"] == v["boot_active"] || v["pending_restart"] == true,"invalid_remote_resource");
      return r;
    };
    const auto before=read();
    if (method == "GET") return before;
    require(before.etag == revision,"revision_conflict",412);
    const auto v=parsed(before);
    require(v["storage_healthy"] == true && !v["saved"].is_null() && v["output_active"] == false && v["phase"] == "inactive",
        "remote_busy_or_output_unresolved",409);
    const auto status_response=exchange("status","GET",{},{}); success(status_response);
    const auto status=parsed(status_response);
    require(status.is_object() && status.contains("job") && status["job"].is_object(),"invalid_remote_resource");
    const auto &job=status["job"];
    require(job.contains("boot_id") && job["boot_id"] == boot && job.contains("output_active") && job["output_active"] == false &&
        job.contains("owner_id") && job["owner_id"].is_null() && job.contains("state") &&
        (job["state"] == "empty" || job["state"] == "complete" || job["state"] == "aborted" || job["state"] == "missed"),"remote_busy_or_output_unresolved",409);
    attempted=true;
    const auto result=exchange("amplifier-timing","PUT",body,revision);
    if (auto refusal=commit_refusal(result); refusal) return *refusal;
    success(result);
    const auto confirmed=read();
    require(result.etag != revision && result.etag == confirmed.etag && parsed(result) == parsed(confirmed) &&
        parsed(confirmed)["saved"] == input["timing"],"management_outcome_unknown");
    return result;
  } catch (const Rejected &e) {
    return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",attempted}}.dump(),{}};
  } catch (...) {
    return {502,Json{{"error",{{"code",attempted ? "management_outcome_unknown" : "invalid_remote_resource"}}},{"mutation_attempted",attempted}}.dump(),{}};
  }
}
PicoHttpResponse gpio_drive_request(const PicoManagementExchange &exchange,
    const std::string &device, const std::string &boot, const std::string &method,
    const std::string &body, const std::string &revision,
    const std::string &carrier, const std::string &generation) {
  bool attempted = false;
  try {
    require(method == "GET" || method == "PUT", "not_found", 404);
    require(body.size() <= 1024, "body_too_large", 413);
    const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
    Json input;
    if (method == "PUT") {
      try { input = control_document(body); } catch (...) { throw Rejected{400,"invalid_json"}; }
      require(fields(input,{"schema","target","gpio_drive_ma"}) &&
          input["schema"] == "gpio-drive" && input["target"] == target &&
          input["gpio_drive_ma"].is_number_integer() &&
          (input["gpio_drive_ma"] == 2 || input["gpio_drive_ma"] == 4 ||
           input["gpio_drive_ma"] == 8 || input["gpio_drive_ma"] == 12), "invalid_gpio_drive",400);
    }
    const auto caps_response = exchange("capabilities","GET",{},{}); success(caps_response);
    const auto caps = parsed(caps_response,true);
    require(caps.contains("gpio_drive") && supported_descriptor(caps["gpio_drive"],"gpio_drive"),"gpio_drive_unavailable",409);
    if (method == "PUT") require(drive_policy_value(input["gpio_drive_ma"],caps),"invalid_gpio_drive",400);
    // Reuse existing carrier validation, boot identity, saved/active consistency
    // and selected application authority; do not weaken any closed legacy shape.
    const auto context = pico_resource_request(exchange,device,boot,"application","GET",{}, {},carrier,generation);
    success(context);
    const auto read = [&] {
      auto r = exchange("gpio-drive","GET",{},{}); success(r);
      const auto v = parsed(r);
      require(fields(v,{"schema","target","saved","boot_active","pad_readback","pending_restart",
          "application_error","rf_gp","execution_engine","storage_healthy"}) &&
          v["schema"] == "gpio-drive" && v["target"] == target &&
          v["pending_restart"].is_boolean() && v["storage_healthy"].is_boolean() &&
          v["execution_engine"].is_string() && etag(r.etag),"invalid_remote_resource");
      for (const auto key : {"saved","boot_active","pad_readback"})
        require(v[key].is_null() || drive_policy_value(v[key],caps),"invalid_remote_resource");
      require(v["rf_gp"].is_null() || (v["rf_gp"].is_number_integer() && v["rf_gp"] >= 0 && v["rf_gp"] <= 28),"invalid_remote_resource");
      require(v["application_error"].is_null() || v["application_error"] == "pad_application_failed" ||
          v["application_error"] == "output_disable_failed","invalid_remote_resource");
      return r;
    };
    const auto before = read();
    require(before.etag == context.etag,"configuration_context_changed",409);
    if (method == "GET") return before;
    require(revision == before.etag,"revision_conflict",412);
    const auto observed = parsed(before);
    require(observed["storage_healthy"] == true && observed["application_error"].is_null(),"remote_busy_or_output_unresolved",409);
    const auto status_response = exchange("status","GET",{},{}); success(status_response);
    const auto state = parsed(status_response).at("job");
    require(state.at("boot_id") == boot && state.at("output_active") == false && state.at("owner_id").is_null() &&
        (state.at("state") == "empty" || state.at("state") == "complete" || state.at("state") == "aborted" || state.at("state") == "missed"),"remote_busy_or_output_unresolved",409);
    attempted = true;
    const auto result = exchange("gpio-drive","PUT",body,revision);
    if (auto refusal=commit_refusal(result); refusal) return *refusal;
    success(result);
    const auto confirmed = read();
    require(result.etag != revision && result.etag == confirmed.etag && parsed(result) == parsed(confirmed) &&
        parsed(confirmed)["saved"] == input["gpio_drive_ma"],"management_outcome_unknown");
    return result;
  } catch (const Rejected &e) {
    return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",attempted}}.dump(),{}};
  } catch (...) {
    return {502,Json{{"error",{{"code",attempted ? "management_outcome_unknown" : "invalid_remote_resource"}}},{"mutation_attempted",attempted}}.dump(),{}};
  }
}
} // namespace
PicoHttpResponse pico_resource_request(const PicoManagementExchange &exchange,
    const std::string &device, const std::string &boot, const std::string &resource,
    const std::string &method, const std::string &body, const std::string &revision,
    const std::string &carrier, const std::string &generation) {
  if(resource=="status") {
    try {
      require(method=="GET"&&body.empty(),"not_found",404);
      require(identity(device)&&identity(boot),"member_identity_unavailable",409);
      const auto response=exchange(resource,"GET",{},{});success(response);
      require(response.body.size()<=16384&&pico_native_status_valid(strict_browser_json(response.body,16),device,boot),"invalid_remote_resource");
      return response;
    }catch(const Rejected &error){return {error.status,Json{{"error",{{"code",error.code}}}}.dump(),{}};}
    catch(...){return {502,Json{{"error",{{"code","invalid_remote_resource"}}}}.dump(),{}};}
  }
  if (resource == "message-schedule") {
    bool attempted = false;
    try {
      require(identity(device) && identity(boot), "member_identity_unavailable", 409);
      require((method == "GET" && body.empty()) || method == "PUT", "not_found", 404);
      require(body.size() <= 2048, "body_too_large", 413);
      static const auto definitions = Json::parse(pico_management_response_definitions());
      const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
      Json input;
      if (method == "PUT") {
        input = strict_browser_json(body,16);
        if (input.contains("select")) {
          require(valid_closed_contract_document(input,definitions.at("signal-select"),definitions),
                  "invalid_selection",400);
        } else {
        const bool draft = input.contains("draft");
        require(valid_closed_contract_document(input,definitions.at(draft ? "message-schedule-draft" : "message-schedule-update"),definitions) &&
                valid_cw_schedule(input.at(draft ? "draft" : "schedule")) &&
                (!draft || input.at("draft").at("enabled") == false), "invalid_message_schedule", 400);
        }
        require(input.at("target") == target, "target_mismatch", 409);
        require(etag(revision), "revision_required", 428);
      }
      const auto descriptor = exchange("capabilities","GET",{},{});
      success(descriptor);
      const auto caps = parsed(descriptor,true);
      require(caps.contains("message_schedule") && supported_descriptor(caps.at("message_schedule"),"message_schedule") &&
              decimal(caps.at("message_schedule").at("preparation_lead_ns")), "unsupported_resource", 409);
      if (caps.contains("management_carriers"))
        require(valid_management_descriptor(caps.at("management_carriers"),carrier),"unsupported_management_carrier",409);
      const auto checked = [&](const PicoHttpResponse& response) {
        success(response);
        const auto value = strict_browser_json(response.body,16);
        require(etag(response.etag) && valid_closed_contract_document(value,definitions.at("message-schedule-read"),definitions) &&
                value.at("preparation_lead_ns") == caps.at("message_schedule").at("preparation_lead_ns") &&
                value.at("target") == target && (value.at("saved").is_null() || valid_cw_schedule(value.at("saved"))),
                attempted ? "management_outcome_unknown" : "invalid_remote_resource");
        const auto& selection = value.at("selection");
        const auto& saved = value.at("saved");
        require(selection.at("mode") == "wspr" ?
                ((saved.is_null() || saved.at("enabled") == false) &&
                 (selection.at("enabled") == false || selection.at("wspr_applied") == true)) :
                (saved.is_object() && saved.at("message").at("mode") == selection.at("mode") &&
                 saved.at("enabled") == selection.at("enabled")), "invalid_remote_resource");
        for (auto group : {"profiles","drafts"})
        for (const auto& [mode, profile] : value.at(group).items()) {
          require(profile.is_null() || (valid_cw_schedule(profile) && profile.at("enabled") == false &&
                  profile.at("message").at("mode") == mode), "invalid_remote_resource");
        }
        if (!value.at("saved").is_null()) {
          auto applied = value.at("saved");
          applied["enabled"] = false;
          require(value.at("profiles").at(applied.at("message").at("mode").get<std::string>()) == applied,
                  "invalid_remote_resource");
        }
        return value;
      };
      const auto before = exchange(resource,"GET",{},{});
      const auto prior = checked(before);
      if (method == "GET") return before;
      require(before.etag == revision, "revision_conflict", 412);
      require(prior.at("pause_pending") == false && prior.at("state") != "recovery_required",
              "schedule_not_writable",409);
      const auto& current = prior.at("selection");
      if (input.contains("select")) {
        const auto mode = input.at("select").at("mode").get<std::string>();
        require(input.at("select").at("stop") == current.at("enabled") &&
                (current.at("enabled") == true || prior.at("writable") == true) &&
                (mode == "wspr" ? current.at("wspr_applied") == true : prior.at("profiles").at(mode).is_object()),
                "selection_unavailable",409);
        attempted = true;
        const auto result = exchange(resource,method,body,revision);
        const auto selected = checked(result);
        const auto confirmed = exchange(resource,"GET",{},{});
        const auto observed = checked(confirmed);
        auto expected_selection = current;
        expected_selection["mode"] = mode;
        expected_selection["enabled"] = false;
        // WSPR retains the last CW modulation, including after a guarded stop.
        auto expected_saved = mode == "wspr" ? prior.at("saved") : prior.at("profiles").at(mode);
        if (expected_saved.is_object()) expected_saved["enabled"] = false;
        for (const auto* read : {&selected,&observed})
          require(read->at("selection") == expected_selection && read->at("saved") == expected_saved &&
                  read->at("profiles") == prior.at("profiles") && read->at("drafts") == prior.at("drafts"),
                  "management_outcome_unknown");
        require(result.etag == confirmed.etag,"management_outcome_unknown");
        return confirmed;
      }
      require(prior.at("writable") == true, "schedule_not_writable",409);
      if (input.contains("draft")) {
        auto expected = prior.at("drafts");
        const auto& draft = input.at("draft");
        require(current.at("enabled") == false || current.at("mode") != draft.at("message").at("mode"),
                "disable_before_editing",409);
        expected[draft.at("message").at("mode").get<std::string>()] = draft;
        attempted = true;
        const auto result = exchange(resource,method,body,revision);
        const auto saved = checked(result);
        const auto confirmed = exchange(resource,"GET",{},{});
        const auto observed = checked(confirmed);
        for (const auto* read : {&saved,&observed})
          require(read->at("drafts") == expected && read->at("profiles") == prior.at("profiles") &&
                  read->at("selection") == current && read->at("saved") == prior.at("saved"),"management_outcome_unknown");
        require(confirmed.etag == result.etag,"management_outcome_unknown");
        return confirmed;
      }
      require(current.at("enabled") == false,"disable_before_editing",409);
      const auto& requested = input.at("schedule");
      if (requested.at("enabled") == true) {
        auto applied = requested;
        applied["enabled"] = false;
        require(current.at("mode") == applied.at("message").at("mode") &&
                prior.at("saved") == applied, "apply_before_enabling",409);
      } else if (prior.at("saved").is_object()) {
        require(prior.at("saved").at("enabled") == false,"disable_before_editing",409);
      }
      attempted = true;
      const auto result = exchange(resource,method,body,revision);
      const auto mode = requested.at("message").at("mode").get<std::string>();
      auto profiles = prior.at("profiles");
      auto drafts = prior.at("drafts");
      profiles[mode] = requested;
      profiles[mode]["enabled"] = false;
      if (requested.at("enabled") == false) drafts[mode] = nullptr;
      auto selection = current;
      selection["mode"] = mode;
      selection["enabled"] = requested.at("enabled");
      const auto verify = [&](const Json& read) {
        require(read.at("saved") == requested && read.at("selection") == selection &&
                read.at("profiles") == profiles && read.at("drafts") == drafts,
                "management_outcome_unknown");
      };
      verify(checked(result));
      const auto confirmed = exchange(resource,"GET",{},{});
      verify(checked(confirmed));
      require(result.etag == confirmed.etag,"management_outcome_unknown");
      return confirmed;
    } catch (const Rejected &e) {
      return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",attempted}}.dump(),{}};
    } catch (...) {
      return {502,Json{{"error",{{"code",attempted ? "management_outcome_unknown" : "invalid_remote_resource"}}},{"mutation_attempted",attempted}}.dump(),{}};
    }
  }
  if (resource == "schedules/stop") {
    bool attempted=false;
    try {
      require(identity(device)&&identity(boot),"member_identity_unavailable",409);
      require((method=="GET"&&body.empty())||method=="POST","not_found",404);
      require(body.size()<=512,"body_too_large",413);
      static const auto definitions=Json::parse(pico_management_response_definitions());
      const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
      bool finish=false;
      if(method=="POST") {
        const auto input=strict_browser_json(body,16);
        require(valid_closed_contract_document(input,definitions["schedule-stop-request"],definitions),"invalid_schedule_stop",400);
        finish=input.at("stop")=="after_current";
        require(input["target"]==target,"target_mismatch",409);
        require(etag(revision),"revision_required",428);
      }
      const auto caps_response=exchange("capabilities","GET",{},{});success(caps_response);
      const auto caps=parsed(caps_response,true);
      require(caps.contains("schedule_stop")&&supported_descriptor(caps["schedule_stop"],"schedule_stop"),"unsupported_resource",409);
      if(caps.contains("management_carriers"))require(valid_management_descriptor(caps["management_carriers"],carrier),"unsupported_management_carrier",409);
      const auto read=[&] {
        const auto response=exchange(resource,"GET",{},{});success(response);
        const auto value=strict_browser_json(response.body,16);
        require(etag(response.etag)&&valid_closed_contract_document(value,definitions["schedule-stop-read"],definitions)&&value["target"]==target,"invalid_remote_resource");
        return response;
      };
      const auto before=read();
      if(method=="GET")return before;
      require(before.etag==revision,"revision_conflict",412);
      attempted=true;
      const auto result=exchange(resource,"POST",body,revision);success(result);
      const auto confirmed=read();
      require(result.etag==confirmed.etag&&strict_browser_json(result.body)==strict_browser_json(confirmed.body)&&
          (strict_browser_json(confirmed.body)["stopped"]==true ||
           (finish && strict_browser_json(confirmed.body).value("disable_pending",false))),"management_outcome_unknown");
      return result;
    }catch(const Rejected &error){return {error.status,Json{{"error",{{"code",error.code}}},{"mutation_attempted",attempted}}.dump(),{}};}
    catch(...){return {502,Json{{"error",{{"code",attempted?"management_outcome_unknown":"invalid_remote_resource"}}},{"mutation_attempted",attempted}}.dump(),{}};}
  }
  if (resource == "gray-line" || resource == "solar") {
    const bool solar = resource == "solar";
    static const auto definitions = Json::parse(pico_management_response_definitions());
    const auto valid_solar = [&](const Json& value, bool applied) {
      if (!valid_closed_contract_document(value,definitions.at("solar-settings"),definitions) ||
          !gray_line_contract::settings(value.at("windows"))) return false;
      for (const auto* key : {"day_message_nhz","night_message_nhz"})
        if (!value[key].is_null() && !decimal(value[key])) return false;
      for (const auto* name : {"morning","evening"})
        if (!value["windows"][name]["wspr_dial_frequency_hz"].is_null()) return false;
      for (const auto& [name,list] : value.at("lists").items()) {
        if (list.is_null()) {
          if (name!="basic" || !applied) return false;
          continue;
        }
        if (!list.is_string()) return false;
        const auto& text = list.get_ref<const std::string&>();
        std::size_t count=0;
        for (auto pos=text.find_first_not_of(" ,\t");pos!=std::string::npos;) {
          const auto end=text.find_first_of(" ,\t",pos);
          if (++count>32 || !solar_token(text.substr(pos,end-pos))) return false;
          pos=text.find_first_not_of(" ,\t",text.find_first_of(" ,\t",pos));
        }
        if (!count && (name=="basic" || text.find(',')!=std::string::npos)) return false;
      }
      return true;
    };
    bool attempted=false;
    try {
      require((method=="GET" && body.empty()) || method=="PUT", "not_found",404);
      require(identity(device) && identity(boot),"member_identity_unavailable",409);
      require(body.size()<=(solar?12288U:2048U),"body_too_large",413);
      const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
      Json input;
      if(method=="PUT") {
        require(etag(revision),"revision_required",428);
        try { input=control_document(body); }
        catch(const Rejected&) {throw;}
        catch(...) {throw Rejected{400,"invalid_json"};}
        if (solar) {
          require(valid_closed_contract_document(input,definitions.at("solar-update"),definitions) &&
              input["target"]==target && valid_solar(input["edit"]["settings"],false),"invalid_solar",400);
        } else require(fields(input,{"schema","target","settings"}) && input["schema"]=="gray-line" &&
          input["target"]==target && gray_line_contract::settings(input["settings"]),"invalid_gray_line",400);
      }
      const auto cr=exchange("capabilities","GET",{},{});success(cr);const auto caps=parsed(cr,true);
      if(solar) require(caps.contains("solar") && supported_descriptor(caps["solar"],"solar"),"unsupported_solar_capabilities",409);
      else require(caps.contains("gray_line") && supported_descriptor(caps["gray_line"],"gray_line"),"unsupported_gray_line_capabilities",409);
      require(caps.contains("management_carriers") && valid_management_descriptor(caps["management_carriers"],carrier),"unsupported_management_contract",409);
      const auto mr=exchange("management","GET",{},{});success(mr);
      require(valid_management_contract(strict_browser_json(mr.body),carrier,device,boot,generation),"unsupported_management_contract",409);
      const auto checked=[&](const PicoHttpResponse& result) {
        success(result);const auto value=parsed(result);
        if (solar) {
          require(valid_closed_contract_document(strict_browser_json(result.body),definitions.at("solar"),definitions) &&
              value["target"]==target && etag(result.etag) &&
              (value["applied"].is_null() || valid_solar(value["applied"],true)) &&
              (value["draft"].is_null() || valid_solar(value["draft"],false)) &&
              (value["storage_healthy"]==true || (value["draft"].is_null() && value["applied"].is_null())),
              "invalid_remote_resource");
          return result;
        }
        require(fields(value,{"schema","target","saved","storage_healthy","runtime"}) &&
          value["schema"]=="gray-line" && value["target"]==target && etag(result.etag) &&
          value["storage_healthy"].is_boolean() && (value["saved"].is_null() || gray_line_contract::settings(value["saved"])) &&
          (value["storage_healthy"]==true || value["saved"].is_null()) && fields(value["runtime"],{"selection","prolonged_window"}) && value["runtime"]["prolonged_window"].is_boolean() &&
          value["runtime"]["selection"].is_string(),"invalid_remote_resource");
        const auto state=value["runtime"]["selection"].get<std::string>();
        require(state=="disabled" || state=="ordinary" || state=="morning" || state=="evening" ||
          state=="waiting_for_location" || state=="waiting_for_time","invalid_remote_resource");
        return result;
      };
      const auto read=[&]() {return checked(exchange(resource,"GET",{},{}));};
      const auto before=read();
      if(method=="GET") return before;
      require(before.etag==revision,"revision_conflict",412);
      require(parsed(before)["storage_healthy"]==true && !parsed(before)[solar?"applied":"saved"].is_null(),"not_configured",409);
      const bool restoring = solar && input["edit"]["action"]=="restore_unconfigured";
      const bool applying = solar && (restoring || input["edit"]["action"]=="apply");
      if(solar && !applying && parsed(before)["draft"]==input["edit"]["settings"]) return before;
      if(applying) require(parsed(before)["draft"]==input["edit"]["settings"],"solar_review_required",409);
      const auto sr=exchange("status","GET",{},{});success(sr);const auto job=parsed(sr).at("job");
      require(job.at("boot_id")==boot && job.at("output_active")==false && job.at("owner_id").is_null() &&
        (job.at("state")=="empty" || job.at("state")=="complete" || job.at("state")=="aborted" || job.at("state")=="missed"),"remote_busy_or_output_unresolved",409);
      attempted=true;
      const auto reply=exchange(resource,"PUT",body,revision);
      if (auto refusal=commit_refusal(reply)) return *refusal;
      const auto result=checked(reply);
      const auto confirmed=read();
      const auto field = solar ? (applying?"applied":"draft") : "saved";
      const auto& expected = solar ? input["edit"]["settings"] : input["settings"];
      require(result.etag==confirmed.etag && result.etag!=revision && parsed(result)["target"]==target &&
        parsed(result)[field]==expected && parsed(confirmed)[field]==expected &&
        (!restoring || (parsed(result)["selection"]=="unconfigured" && parsed(confirmed)["selection"]=="unconfigured")) &&
        (!solar || (applying ? parsed(confirmed)["draft"].is_null() :
                              parsed(confirmed)["applied"]==parsed(before)["applied"])),"management_outcome_unknown");
      return result;
    } catch(const Rejected& e) {return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",attempted}}.dump(),{}};}
      catch(...) {return {502,Json{{"error",{{"code",attempted ? "management_outcome_unknown" : "invalid_remote_resource"}}},{"mutation_attempted",attempted}}.dump(),{}};}
  }
  if (resource == "si5351" || resource == "gps") {
    try {
      require(method=="GET" && body.empty(),"not_found",404);
      require(identity(device) && identity(boot),"member_identity_unavailable",409);
      const auto cr=exchange("capabilities","GET",{},{});success(cr);const auto caps=parsed(cr,true);
      require(caps.contains(resource) && supported_descriptor(caps[resource],resource),"unsupported_resource_capabilities",409);
      require(caps.contains("management_carriers") && valid_management_descriptor(caps["management_carriers"],carrier),"unsupported_management_contract",409);
      const auto mr=exchange("management","GET",{},{});success(mr);const auto management=strict_browser_json(mr.body);
      require(valid_management_contract(management,carrier,device,boot,generation) && management["schema"]==caps["management_carriers"]["schema"],"unsupported_management_contract",409);
      const auto result=exchange(resource,"GET",{},{});success(result);const auto value=parsed(result);
      const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
      if (resource=="gps") {
        require(fields(value,{"schema","target","saved","boot_active","pending_restart","storage_healthy","runtime"}) &&
          value["schema"]=="gps" && value["target"]==target && etag(result.etag) &&
          value["pending_restart"].is_boolean() && value["storage_healthy"].is_boolean(),"invalid_remote_resource");
        for (const auto key:{"saved","boot_active"})
          require(value[key].is_null() || gps_contract::settings(value[key]),"invalid_remote_resource");
        require(gps_contract::runtime(value["runtime"]) &&
          (value["storage_healthy"]==true || value["saved"].is_null()),"invalid_remote_resource");
        if (!value["runtime"].is_null()) {
          const auto &active=value["boot_active"], &runtime=value["runtime"];
          require(!active.is_null() && active["enabled"]==true &&
            (runtime["time_valid"]==false || active["pairing_qualified"]==true) &&
            (runtime["time_valid"]==false || std::stoull(runtime["capture_error_bound_ns"].get<std::string>())<=active["capture_uncertainty_us"].get<std::uint64_t>()*1000ULL) &&
            (runtime["position_valid"]==false ||
              std::stoull(runtime["position"]["age_ns"].get<std::string>())<=
                active["position_maximum_age_s"].get<std::uint64_t>()*1000000000ULL),"invalid_remote_resource");
        }
        return result;
      }
      validate_si5351_readback(value,target,caps,result.etag);
      return result;
    } catch (const Rejected &e) {
      return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",false}}.dump(),{}};
    } catch (...) { return {502,R"({"error":{"code":"invalid_remote_resource"},"mutation_attempted":false})",{}}; }
  }
  if (resource == "filter-selector") return filter_selector_request(exchange,device,boot,method,body,revision,carrier,generation);
  if (resource == "amplifier-timing") return amplifier_timing_request(exchange,device,boot,method,body,revision,carrier,generation);
  if (resource == "gpio-drive-progress") return gpio_drive_progress_request(exchange,device,boot,method,body,revision,carrier,generation);
  if (resource == "gpio-drive") return gpio_drive_request(exchange,device,boot,method,body,revision,carrier,generation);
  bool attempted = false;
  try {
    const bool preview = resource == "pins/validate" && method == "POST";
    const bool write = (resource == "station" || resource == "hardware") && method == "PUT";
    require(preview || write || (method == "GET" && (resource == "application" || resource == "station" || resource == "hardware" || resource == "pins")),"not_found",404);
    require(identity(device) && identity(boot),"member_identity_unavailable",409);
    require(body.size() <= (preview ? 2048U : 1024U),"body_too_large",413);
    const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
    Json input;
    if (preview || write) {
      require(etag(revision),"revision_required",428);
      try { input = control_document(body); } catch (...) { throw Rejected{400,"invalid_json"}; }
      if (preview) require(plan_shape(normalized_plan(input)),"invalid_pin_plan",400);
      else {
        const bool station = resource == "station";
        require(fields(input,{"schema","target",station ? "station" : "pins"}) &&
            (station ? (input["schema"] == "station" || input["schema"] == "station") : input["schema"] == "hardware"),"invalid_resource",400);
        require(input["target"] == target,"target_mismatch",409);
        require(station ? station_valid(input["station"], input["schema"] == "station") : plan_valid(normalized_plan(input["pins"])), station ? "invalid_station" : "unsupported_pin_adapter",400);
      }
    }
    const auto read = [&](const std::string &path, std::size_t limit = 4096) {
      auto r = exchange(path,"GET",{},{}); success(r);
      require(r.body.size() <= limit,"invalid_remote_resource"); (void)parsed(r); return r;
    };
    auto caps = parsed(read("capabilities",16384),true);
    require(caps.is_object(),"unsupported_remote_contract",409);
    if (caps.contains("management_carriers")) {
      require(valid_management_descriptor(caps["management_carriers"], carrier),
              "unsupported_management_contract", 409);
      const auto management = strict_browser_json(read("management",16384).body);
      require(valid_management_contract(management,carrier,device,boot,generation) &&
          management["schema"] == caps["management_carriers"]["schema"],"unsupported_management_contract",409);
    } else throw Rejected{409,"unsupported_management_contract"};
    require(caps.contains("application_resources"),"shared_resources_unavailable",409);
    require(supported_descriptor(caps["application_resources"],"application_resources"),"unsupported_resource_capabilities",409);
    const std::string application_path = "application";
    const auto resource_path = [](const std::string &path) { return path; };
    if (write && resource == "station") require(input["schema"] == "station","unsupported_resource_schema",409);
    require(caps.contains("features") && caps["features"].is_object() && caps["features"].contains("consumer_setup_identity") &&
        caps["features"]["consumer_setup_identity"].is_boolean(),"invalid_remote_resource");
    for (const auto feature : {"application","station","hardware"})
      require(caps["features"].contains(feature) && caps["features"][feature] == true,"unsupported_resource_capabilities",409);
    const bool consumer =
        carrier == "consumer_station" || carrier == "consumer_ap";
    require(!caps["features"].contains("station_live_apply") ||
                caps["features"]["station_live_apply"].is_boolean(),
            "invalid_remote_resource");
    const bool live_station =
        consumer && caps["features"].value("station_live_apply", false);
    const bool profile_owned =
        carrier != "usb_physical" &&
        caps["features"]["consumer_setup_identity"] == true && !live_station;
    if (carrier != "usb_physical" && caps.contains("management_carriers"))
      require((caps["features"]["consumer_setup_identity"] == true) == consumer,
              "invalid_remote_resource");
    const auto first = read(application_path); auto application = parsed(first); shared_application(application,target,carrier == "usb_physical");
    require(application["schema"] == "application","invalid_remote_resource");
    require(etag(first.etag),"invalid_remote_resource");
    for (const auto path : {"station","hardware"}) {
      const auto r = read(resource_path(path));
      const auto sibling=resource_value(parsed(r));
      auto independently_checked=application;
      independently_checked[path]=sibling;
      shared_application(independently_checked,target,carrier == "usb_physical");
      require(r.etag == first.etag && sibling.dump() == resource_value(application[path]).dump(),"configuration_context_changed",409);
    }
    const auto pins = parsed(read("pins")); pin_choices(pins);
    const auto last = read(application_path); const auto after = parsed(last); shared_application(after,target,carrier == "usb_physical");
    // Configuration consistency is distinct from mutable live recurrence/status.
    require(last.etag == first.etag && after["station"].dump() == application["station"].dump() &&
        after["hardware"]["saved"].dump() == application["hardware"]["saved"].dump() &&
        after["hardware"]["saved_generation"] == application["hardware"]["saved_generation"],"configuration_context_changed",409);
    require(drive_policy_observation(application["hardware"]["gpio_drive"],caps) &&
        drive_policy_observation(after["hardware"]["gpio_drive"],caps),"invalid_remote_resource");
    application = after;
    Json control_capabilities=Json::object();
    for (const auto feature : {"gpio_drive","amplifier_enable","amplifier_timing","filter_selector","si5351","gps"}) {
      if (!caps.contains(feature)) continue;
      require(supported_descriptor(caps[feature],feature),"unsupported_resource_capabilities",409);
      control_capabilities[feature]=caps[feature];
    }
    if (method == "GET") return {200,Json{{"contract","Wsprry-Control/1"},{"schema","member-resources"},{"target",target},{"carrier",carrier},
        {"profile_generation",generation.empty() ? Json(nullptr) : Json(generation)}, {"profile_owned_station",profile_owned},
        {"application",application},{"pin_choices",pins["choices"]},{"control_capabilities",control_capabilities}}.dump(),last.etag};
    require(revision == last.etag,"revision_conflict",412);
    const auto status = parsed(read("status",16384));
    require(status.contains("job") && status["job"].is_object(),"invalid_remote_response");
    const auto &job = status["job"];
    require(job.contains("boot_id") && job["boot_id"] == boot,"target_mismatch",409);
    require(job.contains("output_active") && job["output_active"] == false && job.contains("owner_id") && job["owner_id"].is_null() &&
        job.contains("state") && (job["state"] == "empty" || job["state"] == "complete" || job["state"] == "aborted" || job["state"] == "missed"),"remote_busy_or_output_unresolved",409);
    if (write) {
      require(application["station"]["storage_healthy"] == true && application["hardware"]["storage_healthy"] == true,"storage_fault",503);
      require(application["hardware"]["application_error"].is_null(),"output_disable_failed",503);
      require(!application["hardware"]["saved"].is_null(),"not_configured",409);
      require(resource != "station" || !profile_owned,"consumer_setup_identity_required",409);
    }
    Json expected_hardware_pins;
    if (write && resource=="hardware")
      expected_hardware_pins=normalized_plan(input["pins"],application["hardware"]["saved"].value("amplifier_active_high",true));
    attempted = write;
    auto result = exchange(resource_path(resource),method,body,preview ? "" : revision);
    if (auto refusal=commit_refusal(result); !preview && refusal) return *refusal;
    success(result);
    require(result.body.size() <= 4096,preview ? "invalid_pin_validation" : "management_outcome_unknown");
    const auto value = parsed(result);
    if (preview) {
      require(value.contains("gp") && (value["gp"].is_null() || value["gp"].is_number_integer()) && resource_value(value).dump() == resource_value(review_plan(normalized_plan(input))).dump(),"invalid_pin_validation");
      const auto confirmed = read(application_path);
      const auto observed = parsed(confirmed); shared_application(observed,target,carrier == "usb_physical");
      require(confirmed.etag == revision && observed["station"].dump() == application["station"].dump() &&
          observed["hardware"].dump() == application["hardware"].dump(),"configuration_context_changed",409);
      return {200,value.dump(),{}};
    }
    require(etag(result.etag) && result.etag != revision && result.body.size() <= 4096,"management_outcome_unknown");
    const auto confirmed = read(application_path); const auto updated = parsed(confirmed);
    shared_application(updated,target,carrier == "usb_physical");
    require(drive_policy_observation(updated["hardware"]["gpio_drive"],caps),"management_outcome_unknown");
    auto independently_checked=updated;
    independently_checked[resource]=resource_value(value);
    try { shared_application(independently_checked,target,carrier == "usb_physical"); }
    catch (...) { throw Rejected{502,"management_outcome_unknown"}; }
    require(confirmed.etag == result.etag && resource_value(updated[resource]).dump() == resource_value(value).dump(),"management_outcome_unknown");
    require(resource == "station" ? value["station"].dump() == input["station"].dump() : value["saved"].dump() == expected_hardware_pins.dump(),"management_outcome_unknown");
    return result;
  } catch (const Rejected &e) {
    return {e.status,Json{{"error",{{"code",e.code}}},{"mutation_attempted",attempted}}.dump(),{}};
  } catch (...) {
    return {502,Json{{"error",{{"code",attempted ? "management_outcome_unknown" : "invalid_remote_resource"}}},{"mutation_attempted",attempted}}.dump(),{}};
  }
}
bool pico_native_status_valid(const Json &value,const std::string &device,const std::string &boot) {
    try {
        static const auto definitions=Json::parse(pico_management_response_definitions());
        return device.size()==32 && device.find_first_not_of("0123456789abcdef")==std::string::npos &&
            boot.size()==32 && boot.find_first_not_of("0123456789abcdef")==std::string::npos &&
            valid_closed_contract_document(value,definitions.at("status"),definitions) &&
            value["job"]["boot_id"]==boot && value["standalone"]["boot_id"]==boot;
    } catch (...) { return false; }
}
bool pico_management_response_valid(const std::string &resource,const std::string &method,const PicoHttpResponse &response,
    const Json &binding,const std::string &request_body){
    try{
        static const auto controller_definitions=Json::parse(controller_document_definitions());
        require(valid_closed_contract_document(binding,controller_definitions["target-binding"],controller_definitions)&&response.body.size()<=32768);
        const auto device=binding["device_id"].get<std::string>(),boot=binding["boot_id"].get<std::string>();
        const Json target{{"scope","member"},{"device_id",device},{"boot_id",boot}};
        if(resource=="wifi"||resource=="hostname"||resource=="logging"||resource=="restart"||resource=="ap")
            return pico_usb_settings_response_valid(resource,response,target);
        require(response.status==200);const auto document=strict_browser_json(response.body,16);
        require(document.is_object()&&document.value("contract",Json(nullptr))=="Wsprry-Control/1");
        if(resource=="network")return etag(response.etag)&&valid_pico_network_observation(document);
        if(resource=="status")return method=="GET"&&pico_native_status_valid(document,device,boot);
        auto value=document;value.erase("contract");
        if(method=="GET"&&(resource=="application"||resource=="station"||resource=="hardware"||resource=="pins")){
            require(etag(response.etag)&&fields(value,{"schema","target","carrier","profile_generation","profile_owned_station","application","pin_choices","control_capabilities","member_context"})&&
                value["schema"]=="member-resources"&&value["target"]==target&&value["carrier"]=="usb_physical"&&value["profile_generation"].is_null()&&value["profile_owned_station"]==false);
            const auto member=value["member_context"].get<std::string>();
            require(member.size()>=34&&member.size()<=53&&member[32]==':'&&member.substr(0,32).find_first_not_of("0123456789abcdef")==std::string::npos&&
                member[33]!='0'&&decimal(member.substr(33)));
            shared_application(value["application"],target,true);pin_choice_values(value["pin_choices"]);
            const auto &caps=value["control_capabilities"];require(caps.is_object()&&caps.size()<=6);
            for(const auto &[name,descriptor]:caps.items()){
                require(name=="gpio_drive"||name=="amplifier_enable"||name=="amplifier_timing"||name=="filter_selector"||name=="si5351"||name=="gps");
                require(supported_descriptor(descriptor,name));
            }
            return true;
        }
        if(resource=="configuration"){
            return etag(response.etag)&&fields(value,{"schema","target","config","update_strategy","configuration_updates","application","reboot_required"})&&
                value["schema"]=="pico-settings"&&value["target"]==target&&(value["config"].is_null()||shape(value["config"],false,true))&&
                value["update_strategy"]=="merge"&&supported_descriptor(value["configuration_updates"],"configuration_updates")&&
                (value["application"].is_null()||application_shape(value["application"],target,true))&&
                (value["reboot_required"].is_null()||value["reboot_required"].is_boolean());
        }
        if(resource=="progress"||resource=="progress/update"||resource=="gpio-drive-progress"){
            (void)progress_readback(response,target,resource=="progress/update"||(resource=="gpio-drive-progress"&&method=="PUT"));
            return true;
        }
        if(resource=="progress/apply"){
            const auto input=control_document(request_body);
            const auto &application=input.at("application");
            require(fields(application,{"draft_revision","domain"}));
            if(application["domain"]=="drive"){
                const auto progress=progress_readback(response,target);
                return progress["draft_revision"]==application["draft_revision"];
            }
            return etag(response.etag)&&fields(value,{"config"},{"reboot_required"})&&shape(value["config"],false,true)&&
                (!value.contains("reboot_required")||value["reboot_required"].is_boolean());
        }
        if(resource=="pins"){pin_choices(value);return true;}
        if(resource=="pins/validate"){
            const auto input=control_document(request_body),expected=review_plan(normalized_plan(input));
            return value==expected;
        }
        static const auto definitions=Json::parse(pico_management_response_definitions());
        Json rule;
        if(resource=="station"||resource=="hardware"||resource=="application")rule=definitions["application"]["$defs"][resource+"_read"];
        else if(resource=="gpio-drive")rule=definitions["gpio-drive"]["$defs"]["read"];
        else if(resource=="amplifier-timing")rule=definitions["amplifier-timing-resource"];
        else if(resource=="filter-selector")rule=definitions["filter-selector-resource"];
        else if(resource=="message-schedule")rule=definitions.at("message-schedule-read");
        else if(resource=="schedules/stop")rule=definitions["schedule-stop-read"];
        else if(resource=="gps"||resource=="si5351"||resource=="gray-line"||resource=="solar"||resource=="udp-logging/capabilities"||resource=="udp-logging/test/capabilities"){
            const auto family=resource=="udp-logging/capabilities"?"udp-logging-capabilities":resource=="udp-logging/test/capabilities"?"udp-logging-test-capabilities":resource;
            rule=definitions[family];
        }else if(resource=="udp-logging")rule=definitions["udp-logging"]["oneOf"][0];
        else if(resource=="udp-logging/test")rule=definitions["udp-logging-test"]["oneOf"][1];
        else return false;
        if(resource!="pins"&&document.value("target",Json(nullptr))!=target)return false;
        return (resource=="udp-logging/test"||resource.ends_with("/capabilities")||etag(response.etag))&&
            valid_closed_contract_document(document,rule,definitions);
    }catch(...){return false;}
}
} // namespace wsprrypi
