// Input bounds and delimiters used by the fixed-width WSPR reference packer.
#pragma once

#include <algorithm>
#include <string_view>

namespace wspr::internal
{
    inline bool packable_call(std::string_view call)
    {
        const auto alnum = [](char c) {
            return (c >= '0' && c <= '9') || (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z');
        };
        const auto token = [&](std::string_view s) {
            return !s.empty() && std::all_of(s.begin(), s.end(), alnum);
        };
        const auto base = [&](std::string_view s) {
            if (s.size() < 3 || s.size() > 6 || !token(s))
                return false;
            const auto digit = [](char c) { return c >= '0' && c <= '9'; };
            const unsigned numeral = digit(s[2]) ? 2 : 1;
            const auto suffix = s.substr(numeral + 1);
            return digit(s[numeral]) && !suffix.empty() && suffix.size() <= 3 &&
                std::none_of(suffix.begin(), suffix.end(), digit);
        };
        if (call.empty() || call.size() > 12)
            return false;
        if (call.front() == '<' && call.back() == '>') {
            const auto inner = call.substr(1, call.size() - 2);
            return !inner.empty() && inner.front() != '/' && inner.back() != '/' &&
                std::all_of(inner.begin(), inner.end(), [&](char c) { return alnum(c) || c == '/'; });
        }
        const auto slash = call.find('/');
        if (slash == call.npos)
            return base(call);
        const auto left = call.substr(0, slash), right = call.substr(slash + 1);
        if (!token(left) || !token(right))
            return false;
        if (right.size() <= 2)
            return base(left) && (right.size() == 1 ||
                (right[0] >= '0' && right[0] <= '9' && right[1] >= '0' && right[1] <= '9'));
        return left.size() <= 3 && base(right);
    }
}
