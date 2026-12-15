// SPDX-License-Identifier: MIT
#include "pi_board_guard.hpp"
#include <cassert>
#include <filesystem>
#include <iostream>

int main() {
    using namespace wsprrypi::board;
    const std::string first="00000000c1234567", other="00000000c1234568";
    assert(compare(first,first)==State::Normal);
    // Same model, different physical serial. A copy of the SD card is equivalent.
    assert(compare(other,first)==State::Changed);
    assert(compare(first,other)==State::Changed);
    assert(compare(first,"")==State::Unconfirmed);
    assert(compare(first,"malformed")==State::Unconfirmed);
    for (auto id:{"","0000000000000000","ffffffffffffffff","00000000c123456z"})
        assert(compare(id,first)==State::Unavailable);
    assert(compatible(4,"gpio",4,true));
    assert(compatible(5,"rp1-gpclk",20,true));
    assert(!compatible(4,"rp1-gpclk",4,true));
    assert(!compatible(5,"gpio",4,true));
    assert(!compatible(5,"rp1-gpclk",4,false));
    assert(!compatible(4,"gpio",17,true));
    assert(!compatible(5,"si5351",4,false));
    assert(compatible(4,"si5351",4,true));
    assert(!compatible(6,"si5351",4,true));
    assert(!compatible(4,"simulated",4,true));
#ifdef __linux__
    char dir[]="/tmp/board-test-XXXXXX";
    assert(mkdtemp(dir));
    const auto file=std::string(dir)+"/confirmed-pi-serial";
    assert(publish(file,first));
    assert(!publish(file,""));
    std::string value;
    assert(std::ifstream(file)>>value && value==first);
    assert(publish(file,other));
    assert(std::ifstream(file)>>value && value==other);
    assert(unlink(file.c_str())==0 && rmdir(dir)==0);
#endif
    std::cout<<"Pi board guard checks passed\n";
}
