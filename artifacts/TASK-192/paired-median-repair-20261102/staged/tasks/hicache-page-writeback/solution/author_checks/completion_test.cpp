#include "completion.h"
#include <array>
#include <cstdint>
#include <iostream>
#include <stdexcept>
#include <vector>

static void require(bool value, const char* message) {
  if (!value) throw std::runtime_error(message);
}

static void exercise(std::vector<CUresult> compute, std::vector<CUresult> copies,
                     CUresult final_result, CUresult expected, bool expect_barrier) {
  const std::array<CUstream,2> streams{
      reinterpret_cast<CUstream>(uintptr_t(1)), reinterpret_cast<CUstream>(uintptr_t(2))};
  const std::array<std::vector<CUresult>,2> states{compute,copies};
  unsigned calls[2]{0,0}, barriers=0;
  bool visible=false;
  const CUresult actual=completion::wait(streams[0],streams[1],
    [&](CUstream stream) {
      const unsigned index=stream==streams[0] ? 0 : 1;
      require(stream==streams[index],"foreign stream queried");
      require(calls[index]<states[index].size(),"finished stream was queried again");
      return states[index][calls[index]++];
    }, [&] {
      ++barriers;
      for(unsigned i=0;i<2;++i)
        require(calls[i]>0 && states[i][calls[i]-1]==CUDA_SUCCESS,
                "context barrier reached before both streams finished");
      // Query success alone does not stand in for the context completion /
      // visibility check. Simulate pending visibility until the final barrier.
      visible=final_result==CUDA_SUCCESS;
      return final_result;
    });
  require(actual==expected,"CUDA error was swallowed or completion returned early");
  require(barriers==unsigned(expect_barrier),"final context barrier missing/duplicated");
  if(expect_barrier)
    require(visible==(final_result==CUDA_SUCCESS),"context completion not respected");
  else require(!visible,"failed query produced successful completion");
}

int main() {
  const auto ok=CUDA_SUCCESS, pending=CUDA_ERROR_NOT_READY, error=CUDA_ERROR_ILLEGAL_ADDRESS;
  exercise({ok},{ok},ok,ok,true);
  exercise({pending,pending,ok},{ok},ok,ok,true);
  exercise({ok},{pending,pending,pending,ok},ok,ok,true);
  exercise({pending,ok},{pending,pending,ok},ok,ok,true);
  exercise({error},{ok},ok,error,false);
  exercise({pending,ok},{error},ok,error,false);
  exercise({ok},{ok},error,error,true);
  std::vector<CUresult> delayed(10000,pending);
  delayed.push_back(ok);
  exercise(delayed,{ok},ok,ok,true);
  std::cout<<"Passed 8 completion scenarios; both streams and final context barrier required.\n";
}
