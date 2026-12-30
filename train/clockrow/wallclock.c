/* Moves only the wall clock (CLOCK_REALTIME) of a process and its children by WALL_OFFSET seconds. Timers stay true. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <stdlib.h>
#include <sys/time.h>
#include <time.h>
#include <sys/syscall.h>
#include <unistd.h>
static long off(void){static long o;static int r;if(!r){const char*s=getenv("WALL_OFFSET");o=s?atol(s):0;r=1;}return o;}
int clock_gettime(clockid_t c, struct timespec *t){int r=syscall(SYS_clock_gettime,c,t);if(!r&&(c==CLOCK_REALTIME||c==CLOCK_REALTIME_COARSE))t->tv_sec+=off();return r;}
int gettimeofday(struct timeval *restrict tv, void *restrict z){struct timespec t;int r=syscall(SYS_clock_gettime,CLOCK_REALTIME,&t);if(!r&&tv){tv->tv_sec=t.tv_sec+off();tv->tv_usec=t.tv_nsec/1000;}return r;}
time_t time(time_t *p){struct timespec t;syscall(SYS_clock_gettime,CLOCK_REALTIME,&t);time_t v=t.tv_sec+off();if(p)*p=v;return v;}
int timespec_get(struct timespec *t,int b){if(b!=TIME_UTC)return 0;clock_gettime(CLOCK_REALTIME,t);return b;}
