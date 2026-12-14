// SPDX-License-Identifier: MIT
// Copyright (c) 2026 Lee Bussy
#pragma once
#include "json.hpp"
#include "device_connection.hpp"
#include "pico_management_history.hpp"
#include "pi_management_anchor.hpp"
#include <mutex>
#include <functional>
#include <optional>
#include <string>

namespace wsprrypi {
class PiPairRemoteController;
class DeviceCatalog;
// Backend-selected storage, never a browser path or SQL interface. Publication
// compares the complete observed image; the managed settings owner may instead
// commit its exact catalog after-image alongside its other records.
struct CatalogStorage {
  std::function<std::optional<std::string>()> read;
  std::function<void(const std::optional<std::string> &, const std::string &)> publish;
};
// Constructible only by the actual authenticated observation owner. This is
// private enrollment bookkeeping, never a browser-provided authority token.
class RemoteManagementEnrollment {
    friend class PiPairRemoteController;
    friend class DeviceCatalog;
    RemoteManagementEnrollment(std::string device,nlohmann::json metadata):device_(std::move(device)),metadata_(std::move(metadata)){}
    std::string device_;
    nlohmann::json metadata_;
};
struct DeviceCatalogProfile {
  std::string id, name, method, discovery_id;
  DeviceConnectionSettings settings;
  bool legacy_unverified{};
  std::string generation{"1"};
};

// One host-owned file adjacent to the active INI. Loading the catalog preserves the active configuration.
class DeviceCatalog {
public:
  explicit DeviceCatalog(std::string path) : path_(std::move(path)) {}
  explicit DeviceCatalog(CatalogStorage);
  // Pure initial image; current image is a validated private read that refuses
  // absence rather than creating an implicit import/initialization baseline.
  static std::string initial_storage_image();
  static std::string database_import_image(const std::string &validated_source_bytes);
  std::string current_storage_image();
  std::pair<nlohmann::json, std::string> snapshot(
      const std::optional<DeviceConnectionSettings> &active);
  std::pair<nlohmann::json, std::string> mutate(
      const nlohmann::json &request, const std::string &revision,
      const std::optional<DeviceConnectionSettings> &active);
  DeviceCatalogProfile profile(const std::string &id, const std::string &revision,
      const std::optional<DeviceConnectionSettings> &active);
  PicoManagementHistoryAuthority management_history_authority(
      const std::optional<DeviceConnectionSettings> &active);
  // Private snapshots are not included in the public device catalog projection.
  nlohmann::json remote_management(const std::optional<DeviceConnectionSettings> &active);
  bool enroll_remote_management(const RemoteManagementEnrollment &,const std::optional<DeviceConnectionSettings> &active);
  PiManagementAnchor pi_management_anchor(const std::string &self,
      const std::optional<DeviceConnectionSettings> &active);
private:
  std::string path_;
  std::optional<CatalogStorage> storage_;
  std::optional<std::string> observed_storage_;
  std::mutex mutex_;
  nlohmann::json load(const std::optional<DeviceConnectionSettings> &active,std::string *source_bytes=nullptr,bool initialize_missing=true);
  void save(nlohmann::json &value);
  static nlohmann::json parse_storage_image(const std::string &,bool database_format);
};
std::string device_catalog_revision(const nlohmann::json &);
} // namespace wsprrypi
