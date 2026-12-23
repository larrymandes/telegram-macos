/* Fork-only reference: only U/V conversion is exercised, not FFmpeg decode, luma/alpha, metadata or the app. */
#include <Accelerate/Accelerate.h>
#include <math.h>
#include <stdint.h>
#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

typedef struct { uint8_t *data[3]; int linesize[3],height; } Planes;
static Planes *scale(const Planes *frame, Planes *target, int sourceChromaWidth, int chromaWidth,int chromaHeight) {
#include "scale_chroma.inc"
    return target;
}
static void check(int ok,const char *msg) { if(!ok){fprintf(stderr,"FAIL: %s\n",msg);exit(2);} }
typedef struct { uint8_t *base,*p; size_t len,pre; int stride,w,h; } Buf;
static Buf buf(int w,int h,int pad,int off) {
    Buf b={0}; b.w=w;b.h=h;b.stride=w+pad;b.pre=(size_t)(64+off); b.len=b.pre+(size_t)b.stride*h+64;
    void *mem=NULL;check(posix_memalign(&mem,64,b.len)==0,"posix_memalign");b.base=mem;memset(b.base,0xbd,b.len);b.p=b.base+b.pre;return b;
}
static void guard(Buf b) {
    for(size_t i=0;i<b.pre;i++) check(b.base[i]==0xbd,"prefix");
    for(size_t i=b.pre+(size_t)b.stride*b.h;i<b.len;i++) check(b.base[i]==0xbd,"suffix");
}
typedef struct {Buf a,b; Planes planes;} Pair;
static Pair pair(int w,int h,int pad,int off) {Pair p={0};p.a=buf(w,h,pad,off);p.b=buf(w,h,pad,off);
    p.planes=(Planes){{NULL,p.a.p,p.b.p},{0,p.a.stride,p.b.stride},h};return p;}
static void drop(Pair p){guard(p.a);guard(p.b);free(p.a.base);free(p.b.base);}
static int same(Buf a,Buf b){for(int y=0;y<a.h;y++)if(memcmp(a.p+(size_t)y*a.stride,b.p+(size_t)y*b.stride,a.w))return 0;return 1;}
static uint32_t mix(uint32_t x){x^=x>>16; x*=UINT32_C(0x7feb352d);x^=x>>15;x*=UINT32_C(0x846ca68b);return x^(x>>16);}
enum {BLACK,WHITE,MID,CHECK,BARS,RAMP,NOISE,STEP,SMOOTH,IMP,VECTOR7};
static int pixel(int p,int x,int y,int w,int h,int k,int amp){
    switch(p){
    case BLACK:return 0;case WHITE:return 255;case MID:return 128;
    case CHECK:return (x+y)%2?255:0;case BARS:return ((x/3+y/5)%2)?240:16;
    case RAMP:return 16+((5*x+7*y)%220);case NOISE:return (int)(mix((uint32_t)(x+4099*y+17))>>24);
    case VECTOR7:{static const uint8_t test[7]={160,64,128,192,128,128,64};return test[(w==1?y:x)%7];}
    case STEP:return 24+208*(2*x>=w||2*y>=h);
    case SMOOTH:{double xx=(x-0.43*w)/(0.18*w), yy=(y-0.58*h)/(0.22*h);return (int)(32+190*exp(-0.5*(xx*xx+yy*yy))+0.5);}
    default:return 128+(y*w+x==k?amp:0);}
}
static void fill(Pair p,int pattern,int k,int amp){for(int y=0;y<p.a.h;y++)for(int x=0;x<p.a.w;x++){
    int val=pixel(pattern,x,y,p.a.w,p.a.h,k,amp);p.a.p[(size_t)y*p.a.stride+x]=(uint8_t)val;p.b.p[(size_t)y*p.b.stride+x]=(uint8_t)(255-val);}}
static void hex(FILE*f,Buf b){static const char digits[]="0123456789abcdef";for(int y=0;y<b.h;y++)for(int x=0;x<b.w;x++){
    uint8_t v=b.p[(size_t)y*b.stride+x];fputc(digits[v>>4],f);fputc(digits[v&15],f);}}
static void record(FILE*f,const char*id,char plane,Buf src,Buf dst){
    fprintf(f,"%s_%c\t%d\t%d\t%d\t%d\t%d\t%d\t",id,plane,src.w,src.h,dst.w,dst.h,src.stride,dst.stride);
    hex(f,src);fputc('\t',f);hex(f,dst);fputc('\n',f);}
static size_t cases=0,rejected=0;
static void probe(FILE*f,int w,int h,int is444,int p,int k,int amp){
    int dw=(w+1)/2,dh=(h+1)/2,sw=is444?w:dw;char name[100];
    snprintf(name,sizeof name,"%s_%dx%d_p%d_i%d_a%d",is444?"444":"422",w,h,p,k,amp);
    fprintf(stderr,"Start %s\n",name);Pair s=pair(sw,h,9,3), t=pair(dw,dh,7,5), cs=pair(sw,h,0,0),ct=pair(dw,dh,0,0);
    fill(s,p,k,amp);fill(cs,p,k,amp);
    int ok1=scale(&s.planes,&t.planes,sw,dw,dh)!=NULL, ok2=scale(&cs.planes,&ct.planes,sw,dw,dh)!=NULL;
    check(ok1==ok2,"stride-sensitive success status");if(!ok1){fprintf(stderr,"Reference returned NULL: %s\n",name);rejected++;drop(s);drop(t);drop(cs);drop(ct);return;}
    check(same(t.a,ct.a)&&same(t.b,ct.b),"stride-sensitive output");
    record(f,name,'u',s.a,t.a);record(f,name,'v',s.b,t.b);cases+=2;drop(s);drop(t);drop(cs);drop(ct);
}
static uint64_t nanos(void){struct timespec t;check(clock_gettime(CLOCK_MONOTONIC_RAW,&t)==0,"clock");return UINT64_C(1000000000)*t.tv_sec+(uint64_t)t.tv_nsec;}
static int cmp(const void *pa,const void *pb){uint64_t a=*(const uint64_t*)pa,b=*(const uint64_t*)pb;return(a>b)-(a<b);}
static uint64_t checksum(Buf b){uint64_t v=0;for(int y=0;y<b.h;y++)for(int x=0;x<b.w;x++)v=v*31+b.p[(size_t)y*b.stride+x];return v;}
static void bench(FILE*f,int w,int h,int is444){
    int dw=(w+1)/2,dh=(h+1)/2,sw=is444?w:dw;
    Pair s=pair(sw,h,(32-sw%32)%32,0),t=pair(dw,dh,(32-dw%32)%32,0);fill(s,NOISE,0,0);
    uint64_t times[7];for(int i=-2;i<7;i++){uint64_t a=nanos();check(scale(&s.planes,&t.planes,sw,dw,dh)!=NULL,"timed vImage");
        uint64_t b=nanos();if(i>=0)times[i]=b-a;}
    fprintf(f,"%s\t%d\t%d\t",is444?"444":"422",w,h);for(int i=0;i<7;i++)fprintf(f,"%s%" PRIu64,i?",":"",times[i]);
    qsort(times,7,sizeof(*times),cmp);fprintf(f,"\t%" PRIu64 "\t%" PRIu64 "\t%016" PRIx64 "\t%016" PRIx64 "\n",times[3],times[6],checksum(t.a),checksum(t.b));
    drop(s);drop(t);
}
int main(int argc,char **argv){
    check(argc==3,"usage: oracle phase output.tsv");const char *phase=argv[1];FILE*f=fopen(argv[2],"w");check(f!=NULL,"open output");
    /* An explicit exception/trap/timeout never becomes a passing case. */
    setvbuf(f,NULL,_IOLBF,0);setvbuf(stderr,NULL,_IONBF,0);
    if(!strcmp(phase,"bench1080")||!strcmp(phase,"bench2160")){
        int hd=!strcmp(phase,"bench1080"); fputs("format\tw\th\t7_raw_samples_ns\tmedian_ns\tp95_ns\tu_checksum\tv_checksum\n",f);
        for(int m=0;m<2;m++){fprintf(stderr,"Start %s m=%d\n",phase,m);bench(f,hd?1920:3840,hd?1080:2160,m);fflush(f);}
    } else {
        fputs("id\tsw\tsh\tdw\tdh\tsrcStride\tdstStride\tsrcHex\tdstHex\n",f);
        if(!strcmp(phase,"core")){
            /* No degenerate shapes in the first checkpoint. */
            for(int m=0;m<2;m++)for(int i=0;i<2;i++)for(int p=CHECK;p<=NOISE;p++)probe(f,i?17:16,i?13:12,m,p,0,0);
        } else if(!strcmp(phase,"axis")){
            probe(f,7,1,1,VECTOR7,0,0);probe(f,1,7,0,VECTOR7,0,0);
            const int n[]={7,12,13,16,17};const int a[]={-96,96,-1,1};
            for(size_t i=0;i<sizeof(n)/sizeof(n[0]);i++){int k[]={0,1,n[i]/2,n[i]-2,n[i]-1};
                for(size_t kx=0;kx<5;kx++)for(size_t ax=0;ax<4;ax++){
                    probe(f,n[i],1,1,IMP,k[kx],a[ax]);probe(f,1,n[i],0,IMP,k[kx],a[ax]);}}
        } else if(!strcmp(phase,"tiny")){
            const int sz[][2]={{1,1},{1,2},{2,1},{2,2},{2,3},{3,2},{4,5},{5,4}};
            for(int m=0;m<2;m++)for(size_t k=0;k<8;k++)probe(f,sz[k][0],sz[k][1],m,NOISE,0,0);
        } else if(!strcmp(phase,"edges")){
            const int sz[][2]={{17,13},{16,12},{31,29},{65,48}};const int a[]={-96,96};
            for(int m=0;m<2;m++)for(size_t i=0;i<4;i++){int w=sz[i][0],h=sz[i][1],sw=m?w:(w+1)/2;
                int ks[]={0,sw-1,sw,(h/2)*sw+sw/2,h*sw-1};
                for(size_t k=0;k<5;k++)for(int ai=0;ai<2;ai++)probe(f,w,h,m,IMP,ks[k],a[ai]);
                probe(f,w,h,m,SMOOTH,0,0);probe(f,w,h,m,STEP,0,0);}
        } else {check(0,"unknown phase");}
        fprintf(stderr,"%s: %zu emitted U/V rows; %zu native NULL cases.\n",phase,cases,rejected);check(cases>0,"empty fixture phase");
    }
    check(fclose(f)==0,"flush");return 0;
}
