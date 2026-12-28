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
    fprintf(out,"%s %.4f %zu %zu",name,(double)t.QuadPart*1000/f.QuadPart,m.PrivateUsage,m.PeakPagefileUsage);
    if (strcmp(name,"targets")==0 || strcmp(name,"opened")==0 || strcmp(name,"blood_ui_measure_text")==0 ||
        strcmp(name,"layout")==0 || strcmp(name,"presented")==0) {
        MEMORY_BASIC_INFORMATION v,s;
        VirtualQuery(&v,&s,sizeof(s));
        size_t r=0,c=0,x=0,h=0,t=0;
        uintptr_t pos=0;
        while(VirtualQuery((void*)pos,&v,sizeof(v))==sizeof(v)) {
            if(v.Type==MEM_PRIVATE){
                if(v.State==MEM_RESERVE)r+=v.RegionSize;
                if(v.State==MEM_COMMIT){
                    c+=v.RegionSize;
                    if(v.Protect&0xf0)x+=v.RegionSize;
                    if(v.AllocationBase==s.AllocationBase)t+=v.RegionSize;
                    if(v.AllocationBase==GetProcessHeap())h+=v.RegionSize;
                    if(v.RegionSize>=262144)fprintf(out," %zu",v.RegionSize>>10);
                }
            }
            if(pos+v.RegionSize<=pos)break;
            pos+=v.RegionSize;
        }
        fprintf(out," KB_reserve=%zu KB_private=%zu KB_exec=%zu KB_heap_base=%zu KB_thread_stack=%zu",r>>10,c>>10,x>>10,h>>10,t>>10);
    }
    fprintf(out,"\n");
    fclose(out);
}
#define PROBE(name) do {static int once; if(!once++)probe_hit_private(name);} while(0)
