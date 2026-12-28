#include <time.h>
#include <stdio.h>
int main(void) {
    struct timespec t;
    if (clock_gettime(CLOCK_MONOTONIC,&t)) return 1;
    printf("%lld.%09ld\n",(long long)t.tv_sec,t.tv_nsec);
}
