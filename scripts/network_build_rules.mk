# These fixtures have the same compilation flags and include search order.
# Configuration-client, standalone component archives and USB-pair objects stay separate.
shell_quote = '$(subst ','"'"',$(1))'
NETWORK_BUILD_RULES := ../scripts/network_build_rules.mk
NETWORK_SYSTEM_LIBRARIES := $(wildcard $(shell pkg-config --variable=libdir openssl 2>/dev/null)/libssl.* $(shell pkg-config --variable=libdir openssl 2>/dev/null)/libcrypto.*)
ifeq ($(strip $(filter-out clean help macros build-job-count ci-build-budget,$(MAKECMDGOALS))),)
ifneq ($(strip $(MAKECMDGOALS)),)
NETWORK_BUILD_ID := nonbuild
NETWORK_COMPILE_ID := nonbuild
endif
endif
ifeq ($(NETWORK_BUILD_ID),)
NETWORK_BUILD_ID := $(shell python3 ../scripts/build_identity.py --compiler=$(call shell_quote,$(CXX)) --version=$(call shell_quote,$(CXX_VERSION_LINE)) --flags=$(call shell_quote,$(MANAGEMENT_NETWORK_FLAGS)) --link=$(call shell_quote,$(OPENSSL_LIBS) $(MANAGEMENT_NETWORK_LDFLAGS)) --file=$(NETWORK_BUILD_RULES) $(foreach file,$(NETWORK_SYSTEM_LIBRARIES),--file=$(call shell_quote,$(file))) || printf STATE_CHECK_FAILED)
NETWORK_COMPILE_ID := $(shell python3 ../scripts/build_identity.py --compiler=$(call shell_quote,$(CXX)) --version=$(call shell_quote,$(CXX_VERSION_LINE)) --flags=$(call shell_quote,$(MANAGEMENT_NETWORK_FLAGS)) --link= --file=$(NETWORK_BUILD_RULES) || printf STATE_CHECK_FAILED)
ifneq ($(filter STATE_CHECK_FAILED,$(NETWORK_BUILD_ID) $(NETWORK_COMPILE_ID)),)
$(error stage=build-identity; compiler/link identity check failed)
endif
ifeq ($(strip $(NETWORK_COMPILE_ID)),)
$(error stage=build-identity; missing compilation identity)
endif
ifeq ($(strip $(NETWORK_BUILD_ID)),)
$(error stage=build-identity; unable to identify parent network compilation inputs)
endif
endif
NETWORK_ARTIFACT_DIR := $(MANAGEMENT_NETWORK_BUILD_DIR)/incremental/$(NETWORK_BUILD_ID)
NETWORK_OBJECT_DIR := $(MANAGEMENT_NETWORK_BUILD_DIR)/incremental/$(NETWORK_COMPILE_ID)/obj
NETWORK_BIN_DIR := $(NETWORK_ARTIFACT_DIR)/bin
NETWORK_NAMES := management_tls_probe pico_management_tls_contract_test pico_consumer_tcp_test pico_management_config_test pico_management_http_test pico_usb_management_contract_test
management_tls_probe_SOURCES := tests/management_tls_probe.cpp device_management/tls.cpp
pico_management_tls_contract_test_SOURCES := tests/pico_management_tls_contract_test.cpp device_management/tls.cpp
pico_consumer_tcp_test_SOURCES := tests/pico_consumer_tcp_test.cpp device_management/plain_tcp.cpp device_management/tls.cpp
pico_management_config_test_SOURCES := tests/pico_management_config_test.cpp device_management/configuration.cpp device_management/controller_contract.cpp device_management/pico_usb_settings.cpp device_management/consumer_radio.cpp device_management/plain_tcp.cpp device_management/browser_api.cpp device_management/network_http.cpp device_management/tls.cpp
pico_management_http_test_SOURCES := tests/pico_management_http_test.cpp device_management/browser_api.cpp privileged_network_policy.cpp httplib.cpp
pico_usb_management_contract_test_SOURCES := tests/pico_usb_management_contract_test.cpp device_management/usb_management.cpp device_management/browser_api.cpp privileged_network_policy.cpp
NETWORK_OBJECTS := $(addprefix $(NETWORK_OBJECT_DIR)/,$(sort $(foreach name,$(NETWORK_NAMES),$($(name)_SOURCES:.cpp=.o))))
$(foreach source,$(sort $(foreach name,$(NETWORK_NAMES),$($(name)_SOURCES))),$(eval $(NETWORK_OBJECT_DIR)/$(source:.cpp=.o): $(source)))
ifneq ($(NETWORK_BUILD_ID),nonbuild)
NETWORK_INVALID_OBJECTS := $(shell python3 ../scripts/build_identity.py --invalid $(NETWORK_OBJECTS) || printf STATE_CHECK_FAILED)
ifneq ($(filter STATE_CHECK_FAILED,$(NETWORK_INVALID_OBJECTS)),)
$(error stage=dependency-validation; unable to verify object/dependency publication)
endif
-include $(wildcard $(filter-out $(NETWORK_INVALID_OBJECTS:.o=.d),$(NETWORK_OBJECTS:.o=.d)))
endif
.PHONY: FORCE_NETWORK_ADMISSION
FORCE_NETWORK_ADMISSION:
NETWORK_QUERY := $(strip $(filter --question,$(MAKEFLAGS)) $(findstring q,$(filter-out --%,$(filter -%,$(MAKEFLAGS))) $(filter-out -%,$(firstword $(MAKEFLAGS)))))
network_object_command = python3 ../scripts/build_identity.py --object $(call shell_quote,$(1)) $(call shell_quote,$(2)) --identity=$(call shell_quote,$(NETWORK_COMPILE_ID)) --compiler=$(call shell_quote,$(CXX)) --flags=$(call shell_quote,$(MANAGEMENT_NETWORK_FLAGS)) $(if $(findstring -conservative,$(NETWORK_COMPILE_ID)),--conservative,)
ifeq ($(NETWORK_QUERY),)
$(NETWORK_OBJECTS): FORCE_NETWORK_ADMISSION
else
$(foreach object,$(NETWORK_OBJECTS),$(eval $(object): $(shell $(call network_object_command,$(object),$(patsubst $(NETWORK_OBJECT_DIR)/%.o,%.cpp,$(object))) --check || printf FORCE_NETWORK_ADMISSION)))
endif
$(NETWORK_OBJECT_DIR)/%.o: %.cpp
	$(Q)$(call network_object_command,$@,$<)

define NETWORK_BINARY
network_link_$(1) = python3 ../scripts/build_identity.py --binary $(call shell_quote,$(NETWORK_BIN_DIR)/$(1)) $(addprefix $(NETWORK_OBJECT_DIR)/,$($(1)_SOURCES:.cpp=.o)) --identity=$$(call shell_quote,$$(NETWORK_BUILD_ID)) --compiler=$$(call shell_quote,$$(CXX)) --flags=$$(call shell_quote,$$(MANAGEMENT_NETWORK_FLAGS)) --link=$$(call shell_quote,$(if $(filter pico_management_http_test pico_usb_management_contract_test,$(1)),,$(OPENSSL_LIBS)) $(MANAGEMENT_NETWORK_LDFLAGS)) $$(foreach file,$$(NETWORK_SYSTEM_LIBRARIES),--file=$$(call shell_quote,$$(file))) $$(if $$(NETWORK_CUSTOM_LINK),--conservative,)
$(NETWORK_BIN_DIR)/$(1): $(addprefix $(NETWORK_OBJECT_DIR)/,$($(1)_SOURCES:.cpp=.o)) $(NETWORK_SYSTEM_LIBRARIES) $$(if $$(NETWORK_QUERY),$$(shell $$(network_link_$(1)) --check || printf FORCE_NETWORK_ADMISSION),FORCE_NETWORK_ADMISSION)
	$$(Q)$$(network_link_$(1))
endef

# Opaque linker inputs retain unconditional linking, without preventing object reuse.
NETWORK_DEFAULT_SSL_LIBS := $(strip $(shell pkg-config --libs openssl 2>/dev/null))
NETWORK_CUSTOM_LINK := $(strip $(MANAGEMENT_NETWORK_LDFLAGS) $(LIBRARY_PATH) $(findstring -conservative,$(NETWORK_COMPILE_ID)))
ifneq ($(strip $(OPENSSL_LIBS)),$(NETWORK_DEFAULT_SSL_LIBS))
NETWORK_CUSTOM_LINK := 1
endif
$(foreach name,$(NETWORK_NAMES),$(eval $(call NETWORK_BINARY,$(name))))

.PHONY: management-network-unit-build management-network-tools-build
management-network-unit-build: $(NETWORK_BIN_DIR)/pico_management_config_test $(NETWORK_BIN_DIR)/pico_management_http_test
management-network-tools-build: management-network-unit-build $(NETWORK_BIN_DIR)/management_tls_probe $(NETWORK_BIN_DIR)/pico_management_tls_contract_test $(NETWORK_BIN_DIR)/pico_consumer_tcp_test
