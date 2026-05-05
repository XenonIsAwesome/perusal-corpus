#include "codec.h"

#include <cctype>

namespace lanternfish {

int check_digit(const std::string &digits) {
    int sum = 0;
    for (std::size_t i = 0; i < digits.size(); ++i) {
        const int weight = (i % 2 == 0) ? 3 : 1;
        sum += (digits[i] - '0') * weight;
    }
    return (10 - sum % 10) % 10;
}

bool valid_label(const std::string &label) {
    if (label.size() < 2) {
        return false;
    }
    for (const char c : label) {
        if (!std::isdigit(static_cast<unsigned char>(c))) {
            return false;
        }
    }
    const std::string body = label.substr(0, label.size() - 1);
    return check_digit(body) == label.back() - '0';
}

int depot_of(const std::string &label) {
    return label.empty() ? 0 : label.front() - '0';
}

}  // namespace lanternfish
