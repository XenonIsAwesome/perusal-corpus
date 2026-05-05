#pragma once
#include <cstddef>
#include <string>

namespace lanternfish {

// Label check digit, weighted mod 10.
int check_digit(const std::string &digits);

int depot_of(const std::string &label);

bool valid_label(const std::string &label);

}  // namespace lanternfish
