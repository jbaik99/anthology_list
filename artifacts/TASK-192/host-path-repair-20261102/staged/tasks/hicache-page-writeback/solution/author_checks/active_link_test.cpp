#include "active_link.h"
#include "placement.h"
#include <cassert>
#include <iostream>
#include <stdexcept>

int main() {
  for (bool fixed_gen4 : {false,true}) {
    placement::Policy policy("hicache-cpu-test-nonexistent-device");
    bool pending=false, warmed=false;
    unsigned transfers=0, waits=0;
    const auto read_link=[&](const std::string& path)->std::string {
      if (path.find("current_link_speed")!=std::string::npos)
        return !fixed_gen4 && warmed && pending ? "32.0 GT/s PCIe" : "16.0 GT/s PCIe";
      if (path.find("max_link_speed")!=std::string::npos) return "32.0 GT/s PCIe";
      return "16";
    };
    policy.refresh_link("before_context",read_link);
    assert(policy.link_speed=="16.0 GT/s PCIe");
    const auto receipt=active_link::capture([&] {pending=true;++transfers;},
      [&] {assert(pending);pending=false;warmed=true;++waits;},[&] {
        assert(pending && warmed);
        policy.refresh_link("after_trusted_d2h_warmup",read_link);
        return policy.json();
      });
    assert(transfers==2 && waits==2 && !pending);
    assert(policy.link_speed==(fixed_gen4 ? "16.0 GT/s PCIe" : "32.0 GT/s PCIe"));
    assert(receipt.find("after_trusted_d2h_warmup")!=std::string::npos);
  }
  {
    unsigned observations=0;
    try {
      active_link::capture([] {},[] {throw std::runtime_error("DMA failed");},
                           [&] {++observations;return 0;});
      assert(false);
    } catch (const std::runtime_error&) {assert(observations==0);}
  }
  {
    placement::Policy policy("hicache-cpu-test-nonexistent-device");
    policy.refresh_link("after_trusted_d2h_warmup",[](const std::string&) {return std::string();});
    assert(policy.link_speed.empty() && policy.link_width.empty());
  }
  std::cout << "Passed cold-to-active, fixed Gen4, DMA failure and missing-sysfs scenarios\n";
}
