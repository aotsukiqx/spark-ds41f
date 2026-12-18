#define _GNU_SOURCE
#include <cuda.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static void *resolve_sym(const char *name) {
  void *handle = dlopen("libcuda.so.1", RTLD_LAZY | RTLD_GLOBAL);
  void *sym = handle ? dlsym(handle, name) : NULL;
  if (!sym) sym = dlsym(RTLD_NEXT, name);
  return sym;
}

static void append_log(const char *line) {
  const char *path = getenv("P1B_LAUNCH_LOG");
  if (!path || !path[0]) return;
  FILE *f = fopen(path, "a");
  if (!f) return;
  fputs(line, f);
  fclose(f);
}

typedef CUresult (*coop_fn_t)(CUfunction, unsigned int, unsigned int,
                              unsigned int, unsigned int, unsigned int,
                              unsigned int, unsigned int, CUstream, void **);
typedef CUresult (*launch_fn_t)(CUfunction, unsigned int, unsigned int,
                                unsigned int, unsigned int, unsigned int,
                                unsigned int, unsigned int, CUstream, void **,
                                void **);
typedef CUresult (*setattr_fn_t)(CUstream, CUstreamAttrID,
                                 const CUstreamAttrValue *);
typedef CUresult (*setlimit_fn_t)(CUlimit, size_t);
typedef CUresult (*reset_fn_t)(void);

CUresult cuLaunchCooperativeKernel(CUfunction f, unsigned int gx,
                                   unsigned int gy, unsigned int gz,
                                   unsigned int bx, unsigned int by,
                                   unsigned int bz, unsigned int sharedMemBytes,
                                   CUstream hStream, void **kernelParams) {
  static coop_fn_t real = NULL;
  if (!real) real = (coop_fn_t)resolve_sym("cuLaunchCooperativeKernel");
  int blocks_per_sm = -1;
  CUresult occ_rc = cuOccupancyMaxActiveBlocksPerMultiprocessor(
      &blocks_per_sm, f, (int)(bx * by * bz), sharedMemBytes);
  int device = 0, sms = -1;
  cuCtxGetDevice(&device);
  cuDeviceGetAttribute(&sms, CU_DEVICE_ATTRIBUTE_MULTIPROCESSOR_COUNT, device);
  char buf[640];
  snprintf(buf, sizeof buf,
           "cuLaunchCooperativeKernel grid=%u,%u,%u block=%u,%u,%u "
           "sharedMem=%u stream=%p blocks_per_sm=%d sms=%d max_coop_grid=%d occ_rc=%d\n",
           gx, gy, gz, bx, by, bz, sharedMemBytes, (void *)hStream, blocks_per_sm,
           sms, blocks_per_sm >= 0 ? sms * blocks_per_sm : -1, (int)occ_rc);
  append_log(buf);
  if (!real) return CUDA_ERROR_UNKNOWN;
  return real(f, gx, gy, gz, bx, by, bz, sharedMemBytes, hStream, kernelParams);
}

CUresult cuLaunchKernel(CUfunction f, unsigned int gx, unsigned int gy,
                        unsigned int gz, unsigned int bx, unsigned int by,
                        unsigned int bz, unsigned int sharedMemBytes,
                        CUstream hStream, void **kernelParams, void **extra) {
  static launch_fn_t real = NULL;
  if (!real) real = (launch_fn_t)resolve_sym("cuLaunchKernel");
  char buf[640];
  snprintf(buf, sizeof buf,
           "cuLaunchKernel grid=%u,%u,%u block=%u,%u,%u sharedMem=%u stream=%p\n",
           gx, gy, gz, bx, by, bz, sharedMemBytes, (void *)hStream);
  append_log(buf);
  if (!real) return CUDA_ERROR_UNKNOWN;
  return real(f, gx, gy, gz, bx, by, bz, sharedMemBytes, hStream, kernelParams,
              extra);
}

CUresult cuStreamSetAttribute(CUstream hStream, CUstreamAttrID attr,
                              const CUstreamAttrValue *value) {
  static setattr_fn_t real = NULL;
  if (!real) real = (setattr_fn_t)resolve_sym("cuStreamSetAttribute");
  char buf[640];
  if (attr == CU_STREAM_ATTRIBUTE_ACCESS_POLICY_WINDOW && value) {
    const CUaccessPolicyWindow *w = &value->accessPolicyWindow;
    snprintf(buf, sizeof buf,
             "cuStreamSetAttribute stream=%p attr=ACCESS_POLICY_WINDOW "
             "base=%p num_bytes=%zu hitRatio=%.6f hitProp=%d missProp=%d\n",
             (void *)hStream, w->base_ptr, w->num_bytes, w->hitRatio,
             (int)w->hitProp, (int)w->missProp);
  } else {
    snprintf(buf, sizeof buf,
             "cuStreamSetAttribute stream=%p attr=%d\n", (void *)hStream,
             (int)attr);
  }
  append_log(buf);
  if (!real) return CUDA_ERROR_UNKNOWN;
  return real(hStream, attr, value);
}

CUresult cuCtxSetLimit(CUlimit limit, size_t value) {
  static setlimit_fn_t real = NULL;
  if (!real) real = (setlimit_fn_t)resolve_sym("cuCtxSetLimit");
  char buf[256];
  snprintf(buf, sizeof buf, "cuCtxSetLimit limit=%d value=%zu\n", (int)limit,
           value);
  append_log(buf);
  if (!real) return CUDA_ERROR_UNKNOWN;
  return real(limit, value);
}

CUresult cuCtxResetPersistingL2Cache(void) {
  static reset_fn_t real = NULL;
  if (!real) real = (reset_fn_t)resolve_sym("cuCtxResetPersistingL2Cache");
  append_log("cuCtxResetPersistingL2Cache\n");
  if (!real) return CUDA_ERROR_UNKNOWN;
  return real();
}
