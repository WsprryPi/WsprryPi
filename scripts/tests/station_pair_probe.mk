# SPDX-License-Identifier: MIT
# Additional makefile for a disposable guest probe. Use with src/Makefile.
.PHONY: station-pair-probe
station-pair-probe: $(BIN_DIR)/station_pair_probe

$(BIN_DIR)/station_pair_probe: ../scripts/tests/station_pair_probe.cpp $(filter-out $(MAIN_RELEASE_OBJECT),$(CPP_OBJECTS))
	$(Q)mkdir -p $(BIN_DIR)
	$(Q)$(CXX) $(CXXFLAGS) -O0 $^ -o $@ $(LDFLAGS)
