"""Conservative UV sampling checks for automatic, unique, square atlases."""
import numpy as np


def raster(triangles, size):
    """Union of triangle interiors at pixel centers. Do not count UV-border samples."""
    mask=np.zeros((size,size),dtype=bool)
    low=np.maximum(np.ceil(triangles.min(axis=1)-.5).astype(int),0)
    high=np.minimum(np.floor(triangles.max(axis=1)-.5).astype(int)+1,size)
    grid=np.arange(size,dtype=float)+.5
    for t,(x,y),(r,b) in zip(triangles,low,high):
        if r<=x or b<=y:
            continue
        px,py=grid[x:r],grid[y:b,None]
        (u,v),(j,k),(l,m)=t
        d=(j-u)*(m-v)-(k-v)*(l-u)
        sign=1 if d>0 else -1
        inside=(((j-u)*(py-v)-(k-v)*(px-u))*sign>1e-9)
        inside&=(((l-j)*(py-k)-(m-k)*(px-j))*sign>1e-9)
        inside&=(((u-l)*(py-m)-(v-m)*(px-l))*sign>1e-9)
        mask[y:b,x:r]|=inside
    return mask


def holes(t, mask, padding):
    """Return triangles with unpainted centroids or edges sampled at one-pixel intervals."""
    n=len(mask)
    # Square dilation used for a conservative approximation of available bake padding.
    covered=mask.copy()
    for _ in range(padding):
        old=covered.copy()
        covered[1:]|=old[:-1]
        covered[:-1]|=old[1:]
        old=covered.copy()
        covered[:,1:]|=old[:,:-1]
        covered[:,:-1]|=old[:,1:]
    def empty(p):
        x,y=np.clip(p.astype(int),0,n-1).T
        return ~covered[y,x]
    bad=empty(t.mean(1))
    for start,end in zip(t.transpose(1,0,2),np.roll(t,-1,1).transpose(1,0,2)):
        steps=np.maximum(1,np.ceil(np.linalg.norm(end-start,axis=1)).astype(int))
        for offset in range(0,len(t),8192):
            counts=steps[offset:offset+8192]
            idx=np.repeat(np.arange(offset,offset+len(counts)),counts)
            amounts=np.arange(len(idx))-np.repeat(np.cumsum(counts)-counts,counts)
            samples=start[idx]+(end[idx]-start[idx])*(amounts/steps[idx])[:,None]
            bad[idx[empty(samples)]]=True
    return np.flatnonzero(bad)


def blocks(t,size,step):
    """Reserve triangle boxes on a coarse grid. New islands go only into unused space."""
    n=size//step
    low=np.maximum(0,np.floor(t.min(1)/step).astype(int))
    high=np.minimum(n,np.floor(t.max(1)/step).astype(int)+1)
    used=np.zeros((n,n),bool)
    for (x,y),(r,b) in zip(low,high):
        used[y:b,x:r]=True
    return used


def protect(group,xy,size,gutter):
    """Give undersampled automatic faces a private patch without shifting good charts."""
    entries=[]
    for o,row in group:
        m=o.data
        loops=np.empty(3*len(m.loop_triangles),dtype='i')
        m.loop_triangles.foreach_get('loops',loops)
        entries.append((o,row,loops.reshape(-1,3)))
    step=max(4,size//512)
    changes=0
    for attempt in range(5):
        t=np.concatenate([xy[o.name][ids] for o,r,ids in entries]).astype(float)*size
        if not np.isfinite(t).all() or t.min() < -1e-3 or t.max()>size+.001:
            raise ValueError('Inspect out-of-tile UVs before pixel repair')
        mask=raster(t,size)
        bad=holes(t,mask,min(2,max(0,gutter//2-1)))
        if not len(bad):
            return dict(isolated_polygons=changes,uncovered_triangles=0,covered_texels=int(mask.sum()))
        used=blocks(t,size,step)
        jobs=[]
        offset=0
        for o,row,ids in entries:
            faces={o.data.loop_triangles[int(i)-offset].polygon_index for i in bad
                   if offset<=i<offset+len(ids)}
            offset+=len(ids)
            if faces and row['method']!='smart':
                raise ValueError('Manually enlarge undersampled artist charts on '+o.name)
            for index in sorted(faces):
                indices=list(o.data.polygons[index].loop_indices)
                coords=xy[o.name][indices].astype(float)*size
                coords-=coords.mean(0)
                _,_,basis=np.linalg.svd(coords,full_matrices=False)
                if np.linalg.det(basis)<0:
                    basis[-1]*=-1
                points=coords @ basis.T
                points-=points.min(0)
                span=points.max(0)
                if span.min()<1e-8:
                    raise ValueError('Collapsed UV on '+o.name)
                # Increase only the short dimensions, retaining chart orientation.
                points*=np.maximum(1,(6+attempt*3)/span)
                width,height=np.ceil((points.max(0)+2*gutter)/step).astype(int)
                jobs.append((width,height,points,indices,o,row,index))
        starts={}
        for width,height,points,indices,o,row,index in sorted(jobs,key=lambda item:-item[0]*item[1]):
            key=(width,height)
            for y in range(starts.get(key,0),len(used)-height+1):
                empty=~used[y:y+height].any(0)
                total=np.concatenate(([0],empty.cumsum()))
                xs=np.flatnonzero(total[width:]-total[:-width]==width)
                if len(xs):
                    x=xs[0]
                    starts[key]=y
                    used[y:y+height,x:x+width]=True
                    xy[o.name][indices]=(points+[x*step+gutter,y*step+gutter])/size
                    row.setdefault('pixel_repairs',[]).append(index)
                    changes+=1
                    break
            else:
                raise RuntimeError('Insufficient unused area. Split the atlas or increase resolution.')
        print('Pixel coverage pass',attempt+1,len(bad),'undersampled triangles,',len(jobs),'patches')
    raise RuntimeError('Persistent thin UV faces need manual seams or a larger texture set')
