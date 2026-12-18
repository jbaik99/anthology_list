// CPU-only transport for the separate supervisor. No CUDA, inputs, answers,
// score or elapsed-time result crosses this interface.
#include <cerrno>
#include <cstddef>
#include <cstdint>
#include <fcntl.h>
#include <time.h>
#include <unistd.h>

namespace {
int deadline_check(int64_t deadline) {
  timespec now{};
  if (clock_gettime(CLOCK_MONOTONIC, &now) != 0) return errno;
  const int64_t nanoseconds = int64_t(now.tv_sec) * 1000000000 + now.tv_nsec;
  return nanoseconds >= deadline ? ETIMEDOUT : 0;
}
}

extern "C" int hicache_roundtrip(int input, int output, const char* command,
                                size_t command_size, char* response,
                                size_t response_size, int64_t deadline) {
  if (input < 0 || output < 0 || input == output || !command || !response ||
      !command_size || command_size > 1024 || !response_size || response_size > 1024)
    return EINVAL;
  const int descriptors[] = {input, output};
  for (int fd : descriptors) {
    const int flags = fcntl(fd, F_GETFL);
    if (flags < 0) return errno;
    if (!(flags & O_NONBLOCK)) return EINVAL;
  }
  size_t sent = 0, received = 0;
  while (sent < command_size) {
    if (const int error = deadline_check(deadline)) return error;
    const ssize_t count = write(input, command + sent, command_size - sent);
    if (count > 0) sent += size_t(count);
    else if (count == 0) return EPIPE;
    else if (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK) return errno;
  }
  while (received < response_size) {
    if (const int error = deadline_check(deadline)) return error;
    const ssize_t count = read(output, response + received, response_size - received);
    if (count > 0) received += size_t(count);
    else if (count == 0) return EPIPE;
    else if (errno != EINTR && errno != EAGAIN && errno != EWOULDBLOCK) return errno;
  }
  return 0;
}
