// One clock edge against either generated model surface: split verbs
// (tick_sample/tick_commit) or legacy tick/transfer.
#pragma once

#include <type_traits>
#include <utility>

namespace rocket_tools {

template <class T, class = void>
struct has_split_tick : std::false_type {};
template <class T>
struct has_split_tick<T, std::void_t<decltype(std::declval<T&>().tick_sample())>>
    : std::true_type {};

template <class Dut>
inline void tick_edge(Dut& dut) {
  if constexpr (has_split_tick<Dut>::value) {
    dut.tick_sample();
    dut.tick_commit();
  } else {
    dut.tick();
    dut.transfer();
  }
}

}  // namespace rocket_tools
