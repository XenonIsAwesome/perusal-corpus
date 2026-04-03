#pragma once
#include <cstddef>
#include <string>

namespace lanternfish {

// Label check digit, weighted mod 10.
int check_digit(const std::string &digits);

bool valid_label(const std::string &label);

// Strips spaces a scanner may add.
std::string squeeze(const std::string &label);

}  // namespace lanternfish
