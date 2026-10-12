#include "route.h"
#include "region_config.h"
#include FLY_REGION_CONFIG_INCLUDE
#define NODE_LIMIT 256
#define HASH_SIZE 512
#define NOT_FOUND NODE_LIMIT
struct Node { FlyU8 group,num,direction,type; FlyU16 parent,pad; FlyS32 offset; };
struct Candidate { FlyU8 group,num,type,used; };
struct Workspace {
    struct Node nodes[NODE_LIMIT];
    FlyU16 slots[HASH_SIZE];
    struct Candidate candidates[NODE_LIMIT];
    unsigned count,capped;
};
struct Connection { FlyU8 direction,pad[3]; FlyS32 offset; FlyU8 group,num,pad2[2]; };
struct Connections { FlyS32 count; const struct Connection *entries; };
struct Layout {
    FlyS32 width,height;
    const void *border,*map,*primary,*secondary;
};
struct Header { const struct Layout *layout; const void *events,*scripts; const struct Connections *connections; FlyU16 music,layoutId; FlyU8 section,cave,weather,type; };
typedef void *(*AllocFn)(FlyU32);
typedef void (*FreeFn)(void *);
static int rom(const void *p,FlyU32 size) {
    FlyU32 a=(FlyU32)p;
    return a>=0x08000000u && a<=0x0A000000u-size;
}
const void *FlyMapHeader(FlyU8 group,FlyU8 num) {
    /* Expanded ROMs may repoint this getter literal. Do not cache its root. */
    const struct Header *const *const *root=*(const struct Header *const *const *const *)0x08054B0C;
    const struct Header *const *bank;
    const struct Header *h;
    if(!rom(root,(group+1u)*4u)) return 0;
    bank=root[group];
    if(!rom(bank,(num+1u)*4u)) return 0;
    h=bank[num];
    if(!rom(h,28) || !rom(h->layout,28)) return 0;
    if(h->layout->width<=0 || h->layout->height<=0 || h->layout->width>4096 || h->layout->height>4096) return 0;
    if(!rom(h->layout->primary,24)) return 0;
    return h;
}
static int outdoor(const struct Header *h) { return h && (h->type==1 || h->type==2 || h->type==3 || h->type==6); }
static unsigned slot(struct Workspace *w,FlyU8 group,FlyU8 num) {
    unsigned s=((unsigned)group*131u+num)&(HASH_SIZE-1u);
    while(w->slots[s] && (w->nodes[w->slots[s]-1u].group!=group || w->nodes[w->slots[s]-1u].num!=num)) s=(s+1u)&(HASH_SIZE-1u);
    return s;
}
/* stop=0 collects the reachable destination component. */
static unsigned search(struct Workspace *w,FlyU8 sg,FlyU8 sn,FlyU8 dg,FlyU8 dn,int stop) {
    const struct Header *first=FlyMapHeader(sg,sn);
    unsigned head=0,i,s;
    for(i=0;i<HASH_SIZE;i++) w->slots[i]=0;
    w->count=1; w->capped=0;
    w->nodes[0]=(struct Node){sg,sn,0,first?first->type:0,0,0,0};
    w->slots[slot(w,sg,sn)]=1;
    if(stop && sg==dg && sn==dn) return 0;
    while(head<w->count) {
        const struct Header *h=FlyMapHeader(w->nodes[head].group,w->nodes[head].num);
        const struct Connections *c=h?h->connections:0;
        if(outdoor(h) && rom(c,8) && c->count>0 && c->count<=32 && rom(c->entries,c->count*12u)) {
            for(i=0;i<(unsigned)c->count;i++) {
                const struct Connection *e=&c->entries[i];
                const struct Header *next;
                if(e->direction<1 || e->direction>4) continue;
                s=slot(w,e->group,e->num);
                if(w->slots[s]) continue;
                next=FlyMapHeader(e->group,e->num);
                if(!outdoor(next)) continue;
                /* The native camera transition reloads secondary graphics only.
                 * A changed primary requires a full map load behind the fade. */
                if(h->layout->primary!=next->layout->primary) continue;
                /* A connection without an overlapping border would expose
                 * filler metatiles. Treat it as a fade-only discontinuity. */
                if(e->direction==3 || e->direction==4) {
                    if(e->offset>=h->layout->height || e->offset<=-next->layout->height) continue;
                } else if(e->offset>=h->layout->width || e->offset<=-next->layout->width) continue;
                if(w->count==NODE_LIMIT) { w->capped=1; continue; }
                w->nodes[w->count]=(struct Node){e->group,e->num,e->direction,next->type,(FlyU16)head,0,e->offset};
                w->slots[s]=(FlyU16)(w->count+1u);
                if(stop && e->group==dg && e->num==dn) return w->count++;
                w->count++;
            }
        }
        head++;
    }
    return NOT_FOUND;
}
static unsigned absolute(FlyS32 x) { return x<0?(unsigned)-x:(unsigned)x; }
/* Center-to-center distance estimate, computed once. */
static void estimate(struct FlyRoute *out) {
    unsigned i;
    out->distanceTiles=0;
    for(i=1;i<out->count;i++) {
        const struct FlyRouteStep *a=&out->maps[i-1],*b=&out->maps[i];
        const struct Header *ha=FlyMapHeader(a->group,a->num),*hb=FlyMapHeader(b->group,b->num);
        if(!ha || !hb || !b->direction) continue;
        if(b->direction==3 || b->direction==4)
            out->distanceTiles+=(ha->layout->width+hb->layout->width)/2+absolute(b->offset+(hb->layout->height-ha->layout->height)/2);
        else
            out->distanceTiles+=(ha->layout->height+hb->layout->height)/2+absolute(b->offset+(hb->layout->width-ha->layout->width)/2);
    }
}
static int emit(struct FlyRoute *out,struct Workspace *w,unsigned found) {
    unsigned i,j,path=0;
    for(i=found;;i=w->nodes[i].parent) { if(++path>FLY_ROUTE_MAX || i==0) break; }
    if(path>FLY_ROUTE_MAX) { out->flags|=FLY_ROUTE_CAP_EXCEEDED; return 0; }
    out->count=(FlyU8)path; out->disconnected=0;
    for(i=found,j=path;j;i=w->nodes[i].parent) {
        struct Node *n=&w->nodes[i];
        out->maps[--j]=(struct FlyRouteStep){n->group,n->num,n->direction,0,n->offset};
    }
    estimate(out);
    return 1;
}
static unsigned direct(struct FlyRoute *out,FlyU8 sg,FlyU8 sn,FlyU8 dg,FlyU8 dn) {
    out->count=sg==dg && sn==dn?1:2;
    out->disconnected=out->count==2; out->preEntryFade=0;
    out->entryX=out->entryY=-1; out->distanceTiles=0;
    out->maps[0]=(struct FlyRouteStep){sg,sn,0,0,0};
    out->maps[out->count-1]=(struct FlyRouteStep){dg,dn,0,0,0};
    return out->count;
}
static int entry(struct FlyRoute *out,struct Workspace *w,FlyU8 eg,FlyU8 en,FlyU8 dg,FlyU8 dn,FlyS16 x,FlyS16 y) {
    const struct Header *h=FlyMapHeader(eg,en);
    unsigned found;
    if(!outdoor(h)) return 0;
    if(x<0 && y<0) { x=(FlyS16)(h->layout->width/2); y=(FlyS16)(h->layout->height/2); }
    if(x<0 || y<0 || x>=h->layout->width || y>=h->layout->height) return 0;
    found=search(w,eg,en,dg,dn,1);
    if(found==NOT_FOUND || !emit(out,w,found)) { if(w->capped) out->flags|=FLY_ROUTE_CAP_EXCEEDED; return 0; }
    out->preEntryFade=1; out->entryX=x; out->entryY=y;
    return 1;
}
unsigned FlyPlanRoute(struct FlyRoute *out,FlyU8 sg,FlyU8 sn,FlyU8 dg,FlyU8 dn) {
    struct Workspace *w;
    unsigned found,i,j,candidates=0;
    int ok=0;
    if(!out) return 0;
    out->flags=0;
    direct(out,sg,sn,dg,dn);
    if(out->count==1 || !FlyMapHeader(sg,sn) || !FlyMapHeader(dg,dn)) return out->count;
    w=((AllocFn)0x08002BB1)(sizeof(struct Workspace));
    if(!w) return out->count;
    found=search(w,sg,sn,dg,dn,1);
    if(found!=NOT_FOUND) {
        /* A connected but overlong path must not become a foreign-region trip. */
        ok=emit(out,w,found);
    } else if(w->capped) out->flags|=FLY_ROUTE_CAP_EXCEEDED;
    else {
        search(w,dg,dn,0,0,0);
        if(w->capped) out->flags|=FLY_ROUTE_CAP_EXCEEDED;
        else {
            /* First matching JSON anchor wins. Bad settings never auto-replace. */
            for(i=0;i<(unsigned)FLY_REGION_CONFIG_COUNT;i++) {
                const struct FlyRegionEntry *r=&flyRegionEntries[i];
                if(!w->slots[slot(w,r->anchorGroup,r->anchorNum)]) continue;
                ok=entry(out,w,r->entryGroup,r->entryNum,dg,dn,r->x,r->y);
                if(ok) out->flags|=FLY_ROUTE_CONFIG_ENTRY;
                else out->flags|=FLY_ROUTE_BAD_CONFIG;
                goto done;
            }
            for(i=0;i<w->count;i++) if(w->nodes[i].type==1 || w->nodes[i].type==2) {
                struct Node *n=&w->nodes[i];
                w->candidates[candidates++]=(struct Candidate){n->group,n->num,n->type,0};
            }
            /* Town first, city fallback, then stable bank/map order.
             * This determines an entry, not a claim about story order. */
            for(i=0;i<candidates;i++) {
                unsigned best=NOT_FOUND,bestRank=0xFFFFFFFFu;
                for(j=0;j<candidates;j++) {
                    struct Candidate *c=&w->candidates[j];
                    unsigned rank=(c->type==1?0u:65536u)+(unsigned)c->group*256u+c->num;
                    if(!c->used && rank<bestRank) { best=j; bestRank=rank; }
                }
                if(best==NOT_FOUND) break;
                w->candidates[best].used=1;
                if(entry(out,w,w->candidates[best].group,w->candidates[best].num,dg,dn,-1,-1)) {
                    out->flags&=(FlyU8)~FLY_ROUTE_CAP_EXCEEDED;
                    out->flags|=FLY_ROUTE_AUTO_ENTRY; ok=1; break;
                }
            }
        }
    }
done:
    ((FreeFn)0x08002BC5)(w);
    if(!ok) direct(out,sg,sn,dg,dn);
    return out->count;
}

