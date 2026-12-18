// Maximal consecutive destination runs, in request order. No CUDA or sorting.
#pragma once
#include <cstddef>

template<class Pages, class Emit>
void copy_runs(const Pages& pages, unsigned first, unsigned count, Emit emit) {
  for (unsigned offset = 0; offset < count;) {
    unsigned length = 1;
    while (offset + length < count && pages[first + offset + length] == pages[first + offset] + length)
      ++length;
    emit(offset, pages[first + offset], length);
    offset += length;
  }
}
