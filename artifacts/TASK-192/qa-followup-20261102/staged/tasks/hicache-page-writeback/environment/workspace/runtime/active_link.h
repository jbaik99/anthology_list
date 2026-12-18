// Trusted link admission only; no candidate, clock, bandwidth or score input.
#pragma once

namespace active_link {
template<class Traffic, class Synchronize, class Observe>
auto capture(Traffic traffic, Synchronize synchronize, Observe observe) {
  traffic();
  synchronize();
  traffic();
  auto receipt = observe();
  synchronize();
  return receipt;
}
}  // namespace active_link
