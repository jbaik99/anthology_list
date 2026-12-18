// CPU protocol peer for integration tests. Does not stand in for CUDA tests.
#include "../../environment/workspace/runtime/transport.h"
#include "../../environment/workspace/runtime/placement.h"
#include "../../environment/workspace/runtime/control.h"
#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <iostream>
#include <stdexcept>
#include <string>
#include <vector>

int main(int argc, char** argv) {
  try {
    if (argc != 7) return 3;
    const size_t layers = std::stoul(argv[1]), width = std::stoul(argv[2]);
    const size_t pool = layers * 8192 * width * 2;
    const int input_fd = std::stoi(argv[5]), output_fd = std::stoi(argv[6]);
    if ((fcntl(input_fd, F_GETFL) & O_ACCMODE) != O_RDONLY) return 4;
    std::vector<unsigned char> source(2 * pool), destination(2 * pool);
    std::vector<uint32_t> src, dst;
    std::string line;
    ControlInput input;
    bool armed = false;
    std::cout << "READY guarded 0 CPU-test\n" << std::flush;
    while (input.line(line, armed)) {
      std::istringstream command(line);
      std::string op;
      command >> op;
      if (armed && op != "RUN" && op != "PING") throw std::runtime_error("Bad armed operation");
      armed = false;
      if (op == "ARM") {
        armed = true;
        std::cout << "ARMED\n" << std::flush;
      } else if (op == "PIN") {
        int cpu = -1;
        if (!(command >> cpu)) throw std::runtime_error("Missing CPU");
        cpu_set_t allowed, selected;
        CPU_ZERO(&allowed); CPU_ZERO(&selected);
        if (cpu < 0 || cpu >= CPU_SETSIZE || sched_getaffinity(0, sizeof(allowed), &allowed)
            || !CPU_ISSET(cpu, &allowed)) throw std::runtime_error("CPU not allowed");
        CPU_SET(cpu, &selected);
        if (sched_setaffinity(0, sizeof(selected), &selected)) throw std::runtime_error("CPU pin failed");
        std::cout << "PINNED\n" << std::flush;
      } else if (op == "PING") {
        std::cout << "PONG\n" << std::flush;
      } else if (op == "PREPARE") {
        size_t count;
        command >> count;
        src.resize(count); dst.resize(count);
        input.bytes(src.data(), count * 4);
        input.bytes(dst.data(), count * 4);
        {
          TransportMapping input(input_fd, 4 * pool, false);
          std::memcpy(source.data(), input.data, 2 * pool);
          std::memcpy(destination.data(), input.data + 2 * pool, 2 * pool);
        }
        std::cout << "PREPARED\n" << std::flush;
      } else if (op == "RUN") {
        unsigned module;
        command >> module;
        std::string fault = module ? argv[4] : "";
        if (fault == "delay") usleep(200000);
        if (fault == "partial") {
          std::cout << "DO" << std::flush;
          usleep(200000);
          std::cout << "NE\n" << std::flush;
          continue;
        }
        if (fault != "no-copy") {
          for (size_t kv = 0; kv < 2; ++kv)
            for (size_t p = 0; p < src.size(); ++p)
              for (size_t t = 0; t < 64; ++t)
                for (size_t l = 0; l < layers; ++l) {
                  size_t s = kv * pool + (l * 8192 + src[p] * 64 + t) * width * 2;
                  size_t d = kv * pool + ((dst[p] * 64 + t) * layers + l) * width * 2;
                  std::memcpy(destination.data() + d, source.data() + s, width * 2);
                }
        }
        if (fault == "source") source.back() ^= 1;
        if (fault == "selected") destination[(dst.at(0) * 64 * layers * width) * 2] ^= 1;
        if (fault == "unselected") {
          size_t page = 0;
          while (std::find(dst.begin(), dst.end(), page) != dst.end()) ++page;
          destination[page * 64 * layers * width * 2] ^= 1;
        }
        std::cout << "DONE\n" << std::flush;
      } else if (op == "INSPECT") {
        {
          TransportMapping snapshot(output_fd, 4 * pool, true);
          std::memcpy(snapshot.data, destination.data(), 2 * pool);
          std::memcpy(snapshot.data + 2 * pool, source.data(), 2 * pool);
        }
        std::cout << "SNAPSHOT 1 0 1\n" << std::flush;
      } else return 5;
    }
    return 0;
  } catch (const std::exception& e) {
    std::cerr << e.what() << '\n';
    return 6;
  }
}
