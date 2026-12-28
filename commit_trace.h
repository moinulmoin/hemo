#include <windows.h>
#include <psapi.h>
#include <stdio.h>
#include <stdlib.h>
static void probe_hit_private(const char *name) {
    LARGE_INTEGER t,f;
    QueryPerformanceCounter(&t);
    QueryPerformanceFrequency(&f);
    PROCESS_MEMORY_COUNTERS_EX m = {0};
    m.cb=sizeof(m);
    if(!K32GetProcessMemoryInfo(GetCurrentProcess(),(PROCESS_MEMORY_COUNTERS*)&m,sizeof(m)))abort();
    FILE *out=fopen(getenv("TRACE"),"a");
    if (!out) abort();
    fprintf(out,"%s %.4f %zu %zu\n",name,(double)t.QuadPart*1000/f.QuadPart,m.PrivateUsage,m.PeakPagefileUsage);
    fclose(out);
}
#define PROBE(name) do {static int once; if(!once++)probe_hit_private(name);} while(0)
