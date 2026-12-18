// Trusted CPU command input, including bounded readiness polling before RUN.
// Contains no clock values used to score submissions and no CUDA operations.
#pragma once
#include <cerrno>
#include <chrono>
#include <cstring>
#include <poll.h>
#include <stdexcept>
#include <string>
#include <unistd.h>

class ControlInput {
  int fd_;
  char buffer_[4096];
  size_t begin_ = 0, end_ = 0;
  bool refill(bool active, std::chrono::steady_clock::time_point deadline) {
    for (;;) {
      if (active) {
        if (std::chrono::steady_clock::now() >= deadline)
          throw std::runtime_error("Armed command deadline exceeded");
        pollfd descriptor {fd_, POLLIN, 0};
        const int ready = poll(&descriptor, 1, 0);
        if (ready < 0 && errno != EINTR) throw std::runtime_error("Control poll failed");
        if (ready <= 0) continue;
      }
      const ssize_t count = read(fd_, buffer_, sizeof(buffer_));
      if (count < 0 && errno == EINTR) continue;
      if (count < 0) throw std::runtime_error("Control read failed");
      begin_ = 0;
      end_ = static_cast<size_t>(count);
      return count != 0;
    }
  }
 public:
  explicit ControlInput(int fd = STDIN_FILENO) : fd_(fd) {}
  bool line(std::string& result, bool active = false) {
    result.clear();
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::seconds(5);
    for (;;) {
      if (begin_ == end_ && !refill(active, deadline)) {
        if (!result.empty()) throw std::runtime_error("Incomplete control line");
        return false;
      }
      const char value = buffer_[begin_++];
      if (value == '\n') return true;
      if (result.size() == 1024) throw std::runtime_error("Control line too long");
      result += value;
    }
  }
  void bytes(void* pointer, size_t size) {
    auto* output = static_cast<char*>(pointer);
    while (size) {
      if (begin_ == end_ && !refill(false, {})) throw std::runtime_error("Incomplete request");
      const size_t count = size < end_ - begin_ ? size : end_ - begin_;
      std::memcpy(output, buffer_ + begin_, count);
      output += count; size -= count; begin_ += count;
    }
  }
};
