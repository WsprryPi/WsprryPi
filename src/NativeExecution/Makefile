# SPDX-License-Identifier: MIT
# Standalone portable native execution core; no parent application dependency.
CXX ?= c++
BUILD_DIR ?= build
CXXFLAGS ?= -O2 -g
FLAGS = -std=c++20 -Wall -Wextra -Wpedantic -Werror $(CXXFLAGS) -Iinclude
SOURCES = $(wildcard src/*.cpp)
HEADERS = $(wildcard include/native_execution/*.hpp)
OBJECTS = $(patsubst src/%.cpp,$(BUILD_DIR)/%.o,$(SOURCES))
LIBRARY = $(BUILD_DIR)/libnative_execution.a
.PHONY: all test
all: $(LIBRARY)
test: $(BUILD_DIR)/server_core_test
	$(BUILD_DIR)/server_core_test

$(BUILD_DIR)/%.o: src/%.cpp $(HEADERS)
	mkdir -p $(@D)
	$(CXX) $(FLAGS) -c $< -o $@

$(LIBRARY): $(OBJECTS) Makefile
	rm -f $@
	$(AR) rcs $@ $(OBJECTS)

$(BUILD_DIR)/server_core_test: tests/server_core_test.cpp $(LIBRARY) $(HEADERS)
	$(CXX) $(FLAGS) $< $(LIBRARY) $(LDFLAGS) -o $@
