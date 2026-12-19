// Shared instrument stage. No imports, fetches, timers or persistent browser storage.
(() => {
  'use strict';
  const {sin, cos, PI, hypot, max, min, round} = Math;
  const origin = [0,0,0], up = [0,1,0], unit = [1,1,1];
  const add = (a,b) => [a[0]+b[0],a[1]+b[1],a[2]+b[2]];
  const sub = (a,b) => [a[0]-b[0],a[1]-b[1],a[2]-b[2]];
  const mul = (a,k) => [a[0]*k,a[1]*k,a[2]*k];
  const dot = (a,b) => a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
  const cross = (a,b) => [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
  const norm = a => mul(a,1/(hypot(...a)||1));
  const triple = a => typeof a === 'number' ? [a,a,a] : a;
  // Affine frames store three basis columns and the local origin.
  function pose(p,[x,y,z]=origin,size=unit) {
    const a=cos(x), b=sin(x), c=cos(y), d=sin(y), e=cos(z), g=sin(z);
    return [mul([c*e,c*g,-d],size[0]),mul([b*d*e-a*g,b*d*g+a*e,b*c],size[1]),
      mul([a*d*e+b*g,a*d*g-b*e,a*c],size[2]),p];
  }
  const vector = (m,p) => add(add(mul(m[0],p[0]),mul(m[1],p[1])),mul(m[2],p[2]));
  const point = (m,p) => add(vector(m,p),m[3]);
  const compose = (m,n) => [vector(m,n[0]),vector(m,n[1]),vector(m,n[2]),point(m,n[3])];

  function lens({eye,target,fov,near,far,jitter},w,h) {
    const back=norm(sub(eye,target));
    const right=norm(cross(!back[0]&&!back[2] ? [0,0,-1] : up,back));
    const top=cross(back,right), scale=1/Math.tan(fov*PI/360);
    const row=(a,k=0)=>[...a,k-dot(a,eye)];
    const rows=[row(sub(mul(right,scale*h/w),mul(back,2*jitter[0]/w))),
      row(add(mul(top,scale),mul(back,2*jitter[1]/h))),
      row(mul(back,(far+near)/(near-far)),2*near*far/(near-far)),row(mul(back,-1))];
    return {
      matrix:rows.flatMap((_,i)=>rows.map(r=>r[i])),
      project(p) {
        const k=dot(rows[3],p)+rows[3][3];
        const axis=i=>(dot(rows[i],p)+rows[i][3])/k;
        return [(1+axis(0))*w/2,(1-axis(1))*h/2,(1+axis(2))/2];
      }
    };
  }

  const palette = {
    chalk:['#e9e3cf',.46,.04], slate:['#32475d',.72,.12], copper:['#408e86',.39,.55],
    brass:['#db9c46',.29,.82], amber:['#ffac3d',.12,.15], canvas:['#f5dca8',.85,0],
    water:['#297c90',.2,.24], basalt:['#435565',.94,.02]
  };
  function rgb(hex) {
    if (typeof hex !== 'string') return hex;
    const n=parseInt(hex.slice(1),16);
    return [(n>>16)/255,((n>>8)&255)/255,(n&255)/255];
  }
  function material(m='chalk') {
    if(typeof m === 'string') m={color:m};
    const [color,rough,metal]=palette[m.color] || [m.color || '#ffffff',.55,0];
    return {...m,rgba:[...rgb(color),m.opacity??1],props:[m.roughness??rough,m.metal??metal,+!!m.unlit]};
  }

  // Interleaved P/N/UV/tint and indexed triangles, shared by the diagram and GL.
  function geometry({positions:p,indices,uv,normals,colors}) {
    const n=p.length/3;
    const ids=new Uint32Array(indices || Array.from({length:n},(_,i)=>i));
    const vertices=new Float32Array(n*11);
    if(!normals) {
      normals=new Float32Array(p.length);
      for(let i=0;i<ids.length;i+=3) {
        const a=3*ids[i],b=3*ids[i+1],c=3*ids[i+2];
        const x=p[b]-p[a],y=p[b+1]-p[a+1],z=p[b+2]-p[a+2];
        const u=p[c]-p[a],v=p[c+1]-p[a+1],w=p[c+2]-p[a+2];
        for(const j of [a,b,c]) {
          normals[j]+=y*w-z*v; normals[j+1]+=z*u-x*w; normals[j+2]+=x*v-y*u;
        }
      }
    }
    for(let i=0;i<n;i++) {
      const j=3*i,k=11*i;
      const inv=1/(hypot(normals[j],normals[j+1],normals[j+2])||1);
      for(let d=0;d<3;d++) {
        vertices[k+d]=p[j+d]; vertices[k+3+d]=normals[j+d]*inv;
        vertices[k+8+d]=colors?.[j+d]??1;
      }
      vertices[k+6]=uv?.[i*2]??p[j]; vertices[k+7]=uv?.[i*2+1]??p[j+2];
    }
    return {vertices,ids};
  }
  function builder() {
    const positions=[],normals=[],uv=[],indices=[];
    function vertex(p,n,u,v) {
      positions.push(...p); normals.push(...n); uv.push(u,v);
      return positions.length/3-1;
    }
    function quad(a,b,c,d) { indices.push(a,b,c,a,c,d); }
    return {vertex,quad,indices,finish:()=>geometry({positions,normals,uv,indices})};
  }
  // Face centres, edge strips and corner triangles share an inset box.
  // Extruding each face along its normal gives metric chamfers after scaling.
  function cube(beveled) {
    const {vertex,quad,indices,finish}=builder();
    const corners=[];
    for(let i=0;i<8;i++) {
      const p=[0,1,2].map(j=>(i & (1<<j)) ? .5 : -.5);
      corners.push(p.map((s,j)=>{
        const n=[0,0,0]; n[j]=s*2;
        return vertex(p,n,.5+p[(j+1)%3],.5+p[(j+2)%3]);
      }));
    }
    for(let j=0;j<3;j++) {
      const u=(j+1)%3,v=(j+2)%3;
      for(const side of [0,1<<j]) {
        const face=[side,side^(1<<u),side^(1<<u)^(1<<v),side^(1<<v)].map(i=>corners[i][j]);
        quad(...(side?face:face.reverse()));
      }
      if(beveled) for(let i=0;i<8;i++) if(!(i&(1<<j))) {
        const a=corners[i],b=corners[i^(1<<j)];
        quad(a[u],b[u],b[v],a[v]);
      }
    }
    if(beveled) for(const ids of corners) indices.push(...ids);
    return finish();
  }
  function lathe(sides,ball=false) {
    const {vertex,quad,indices,finish}=builder(),rings=ball?10:1;
    for(let j=0;j<=rings;j++) for(let i=0;i<=sides;i++) {
      const a=2*PI*i/sides,b=PI*(j/rings-.5);
      const r=ball?cos(b):1,x=cos(a)*r,z=sin(a)*r;
      const p=[x,ball?sin(b):j-.5,z];
      const k=vertex(p,ball?p:[x,0,z],i/sides,j/rings);
      if(i&&j) quad(k-sides-2,k-1,k,k-sides-1);
    }
    if(!ball) for(const sign of [-1,1]) {
      const n=[0,sign,0],k=vertex([0,sign*.5,0],n,.5,.5);
      for(let i=0;i<=sides;i++) {
        const a=2*PI*i/sides,x=cos(a),z=sin(a);
        const t=vertex([x,.5*sign,z],n,.5+.5*x,.5+.5*z);
        if(i) indices.push(k,t-1,t);
      }
    }
    return finish();
  }
  const plain=cube(false),rounded=cube(true),ball=lathe(16,true),cylinders=new Map();
  function cylinder(n) {
    n=max(3,min(128,round(n)));
    if(!cylinders.has(n)) cylinders.set(n,lathe(n));
    return cylinders.get(n);
  }

  const header = `#version 300 es
precision highp float;
precision highp sampler2D;
`;
  const solidVertex = header+`
layout(location=0) in vec3 p;
layout(location=1) in vec3 n;
layout(location=2) in vec2 texCoord;
layout(location=3) in vec3 tint;
layout(location=4) in mat3 axes;
layout(location=7) in vec3 offset;
layout(location=8) in vec4 pigment;
layout(location=9) in vec4 props;
uniform mat4 vp;
out vec3 world, N, base, surface;
out vec2 uv;
out float opacity;
void main(){
  N=normalize(transpose(inverse(axes))*n);
  world=axes*p+offset+N*props.w;
  base=tint*pigment.rgb;
  surface=props.xyz;
  opacity=pigment.a;
  uv=texCoord;
  gl_Position=vp*vec4(world,1.);
}`;
  const solidFragment = `
in vec3 world, N, base, surface;
in vec2 uv;
in float opacity;
uniform vec3 eye,lightPos;
uniform float power,fill,rim,time;
uniform mat4 lightVP;
uniform sampler2D shadowMap;
uniform float shadowBias, shadowRadius, shadowStrength;
out vec4 frag;
float visibility(vec3 p) {
  if(shadowStrength<=0.) return 1.;
  vec4 clip=lightVP*vec4(p,1.);
  vec3 q=clip.xyz/clip.w*.5+.5;
  if(clip.w<=0. || any(lessThan(q,vec3(0.))) || any(greaterThan(q,vec3(1.)))) return 1.;
  vec2 stepUV=shadowRadius/vec2(textureSize(shadowMap,0));
  float blocked=0.;
  for(int y=-1;y<=1;y++) for(int x=-1;x<=1;x++) {
    float d=texture(shadowMap,q.xy+vec2(x,y)*stepUV).r;
    blocked+=float(q.z-shadowBias>d);
  }
  return 1.-shadowStrength*blocked/9.;
}
void main(){
  vec3 view=normalize(eye-world);
  vec3 normal=normalize(N);
  if(dot(normal,view)<0.) normal=-normal;
  vec3 L=normalize(lightPos-world);
  float diffuse=max(dot(normal,L),0.);
  float gloss=1.-clamp(surface.x,.04,1.);
  float spec=pow(max(dot(normal,normalize(L+view)),0.),4.+180.*gloss*gloss);
  vec3 sun=vec3(1.06,.94,.78)*power*visibility(world);
  vec3 sky=fill*vec3(.69,.86,1.1)*(.72+.28*normal.y);
  vec3 color=base*(sky+sun*diffuse*(1.-surface.y*.35))
    +sun*spec*mix(vec3(.07),base,surface.y)*(.35+gloss)*step(.001,diffuse)
    +vec3(.65,.85,1.)*rim*pow(1.-max(0.,dot(normal,view)),3.);
  if(surface.z>.5) color=base;
  {
  BODY
  }
  frag=vec4(color,opacity);
}`;
  const screenVertex=header+`
out vec2 uv;
void main(){
  uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
  gl_Position=vec4(uv*2.-1.,0.,1.);
}`;
  const screenFragment=`
in vec2 uv;
uniform sampler2D source,depth;
uniform vec2 resolution;
uniform float time, nearPlane, farPlane;
out vec4 frag;
float linearDepth(float d){return nearPlane*farPlane/(farPlane-d*(farPlane-nearPlane));}
void main(){
  vec3 color=texture(source,uv).rgb;
  {
  BODY
  }
  frag=vec4(color,1.);
}`;
  const encodeDepth=`
    uint z=uint(round(texture(depth,uv).r*16777215.));
    color=vec3(z>>16,(z>>8)&255u,z&255u)/255.;`;

  // One pool for live side canvases, retained buffers and shared GL targets.
  const limit=48*1024*1024;
  let device, lost=false, used=0, peak=0, sides=0;
  function reserve(bytes) {
    if(used+bytes>limit) device?.evict();
    if(used+bytes>limit) throw RangeError('Stage render targets exceed 48 MiB');
    used+=bytes;
    peak=max(peak,used);
  }
  function retainedBytes(state,buffers) {
    const seen=new Set();
    function count(value) {
      if(!value || typeof value!=='object' || seen.has(value)) return 0;
      seen.add(value);
      if(ArrayBuffer.isView(value)) return count(value.buffer);
      if(value instanceof ArrayBuffer) { buffers.add(value); return value.byteLength; }
      if(value instanceof HTMLCanvasElement) return 4*value.width*value.height;
      let bytes=0;
      const children=value instanceof Map || value instanceof Set?value.values():Object.values(value);
      for(const child of children) bytes+=count(child);
      return bytes;
    }
    return count(state);
  }
  function getDevice() {
    if(device || lost) return device;
    const canvas=document.createElement('canvas');
    canvas.width=canvas.height=0;
    const gl=canvas.getContext('webgl2',{alpha:false,antialias:false,depth:false});
    if(!gl) { lost=true; return null; }
    canvas.addEventListener('webglcontextlost',event=>{
      event.preventDefault();
      if(device?.canvas!==canvas) return;
      device.release(); lost=true; device=null;
      window.dispatchEvent(new Event('labstagecontextlost'));
    });
    device=createDevice(canvas,gl);
    return device;
  }
  function createDevice(canvas,g) {
    const programs=new Map(), slots=[], uploads=[];
    // Never bind the active framebuffer's attachment as its own sampler.
    const white=g.createTexture();
    const vertices=g.createBuffer(), instances=g.createBuffer(), indices=g.createBuffer();
    const vao=g.createVertexArray();
    const tex=g.TEXTURE_2D, fb=g.FRAMEBUFFER;
    g.bindVertexArray(vao);
    function layout(buffer,start,sizes,divisor) {
      g.bindBuffer(g.ARRAY_BUFFER,buffer);
      const stride=4*sizes.reduce((a,b)=>a+b);
      let offset=0;
      sizes.forEach((n,i)=>{
        g.enableVertexAttribArray(start+i);
        g.vertexAttribPointer(start+i,n,g.FLOAT,false,stride,offset);
        g.vertexAttribDivisor(start+i,divisor);
        offset+=4*n;
      });
    }
    layout(vertices,0,[3,3,2,3],0);
    layout(instances,4,[3,3,3,3,4,4],1);
    g.bindBuffer(g.ELEMENT_ARRAY_BUFFER,indices);
    g.bindVertexArray(null);

    function program(post,body,uniforms) {
      const types=Object.entries(uniforms).map(([k,v])=>{
        const type=v?.pixels?'sampler2D':typeof v==='number'?'float':'vec'+v.length;
        return 'uniform '+type+' '+k+';\n';
      }).join('');
      const fragment=header+types+(post?screenFragment:solidFragment).replace('BODY',()=>body);
      if(programs.has(fragment)) return programs.get(fragment);
      const p=g.createProgram();
      try {
        for(const [type,source] of [[g.VERTEX_SHADER,post?screenVertex:solidVertex],[g.FRAGMENT_SHADER,fragment]]) {
          const shader=g.createShader(type);
          g.shaderSource(shader,source);
          g.compileShader(shader);
          g.attachShader(p,shader);
          g.deleteShader(shader);
          if(!g.getShaderParameter(shader,g.COMPILE_STATUS)) throw Error(g.getShaderInfoLog(shader));
        }
        g.linkProgram(p);
        if(!g.getProgramParameter(p,g.LINK_STATUS)) throw Error(g.getProgramInfoLog(p));
      } catch(error) { g.deleteProgram(p); throw error; }
      if(programs.size>=40) {
        const key=programs.keys().next().value;
        g.deleteProgram(programs.get(key).p); programs.delete(key);
      }
      const entry={p,locations:new Map()};
      programs.set(fragment,entry);
      return entry;
    }
    function allocate(texture,w,h,isDepth=false,data=null) {
      g.bindTexture(tex,texture);
      const filter=isDepth?g.NEAREST:g.LINEAR;
      g.texParameteri(tex,g.TEXTURE_MIN_FILTER,filter);
      g.texParameteri(tex,g.TEXTURE_MAG_FILTER,filter);
      g.texParameteri(tex,g.TEXTURE_WRAP_S,g.CLAMP_TO_EDGE);
      g.texParameteri(tex,g.TEXTURE_WRAP_T,g.CLAMP_TO_EDGE);
      g.texImage2D(tex,0,isDepth?g.DEPTH_COMPONENT24:g.RGBA8,w,h,0,
        isDepth?g.DEPTH_COMPONENT:g.RGBA,isDepth?g.UNSIGNED_INT:g.UNSIGNED_BYTE,data);
    }
    allocate(white,1,1,false,new Uint8Array([255,255,255,255]));
    const active=new Set();
    let screenBytes=0, scratch=0;
    // One allocation can be read back, sampled again and retained by a
    // temporal experiment. Transfer ownership instead of billing each view.
    const pending=new Set();
    function transient(bytes,buffer){
      if(buffer&&pending.has(buffer)) return;
      reserve(bytes);
      scratch+=bytes;
      if(buffer) pending.add(buffer);
    }
    function allocateView(Type,length){
      transient(length*Type.BYTES_PER_ELEMENT);
      const view=new Type(length);
      pending.add(view.buffer);
      return view;
    }
    function retain(buffers){
      for(const buffer of buffers) if(pending.delete(buffer)){
        used-=buffer.byteLength;
        scratch-=buffer.byteLength;
      }
    }
    function end(){
      used-=scratch; scratch=0; pending.clear();
      active.clear();
    }
    function drop(i) {
      const slot=slots[i];
      if(!slot) return;
      g.deleteFramebuffer(slot.fbo);
      g.deleteTexture(slot.texture);
      if(slot.depth) g.deleteTexture(slot.depth);
      used-=slot.bytes;
      slots[i]=null;
    }
    function evict() {
      slots.forEach((slot,i)=>{if(!active.has(i)) drop(i);});
      uploads.forEach((slot,i)=>{
        if(!slot||active.has(slot))return;
        g.deleteTexture(slot.texture);
        used-=slot.bytes;
        uploads[i]=null;
      });
      if(!active.has('screen') && screenBytes) {
        canvas.width=canvas.height=0;
        used-=screenBytes;
        screenBytes=0;
      }
    }
    function release() { end(); evict(); }
    function screen(w,h) {
      active.add('screen');
      if(canvas.width===w && canvas.height===h) return;
      reserve(4*w*h-screenBytes);
      screenBytes=4*w*h;
      canvas.width=0; canvas.height=h; canvas.width=w;
    }
    function target(i,w,h) {
      active.add(i);
      if(slots[i]?.w===w && slots[i].h===h) return slots[i];
      drop(i);
      const depth=i===0||i===4, bytes=w*h*(depth?8:4);
      reserve(bytes);
      const slot=slots[i]={w,h,bytes,fbo:g.createFramebuffer(),texture:g.createTexture(),
        depth:depth?g.createTexture():null};
      try {
        if(!slot.fbo || !slot.texture || (depth&&!slot.depth)) throw Error('Stage allocation failed');
        g.bindFramebuffer(fb,slot.fbo);
        allocate(slot.texture,w,h);
        g.framebufferTexture2D(fb,g.COLOR_ATTACHMENT0,tex,slot.texture,0);
        if(depth) {
          allocate(slot.depth,w,h,true);
          g.framebufferTexture2D(fb,g.DEPTH_ATTACHMENT,tex,slot.depth,0);
        }
        if(g.checkFramebufferStatus(fb)!==g.FRAMEBUFFER_COMPLETE) throw Error('Stage framebuffer unavailable');
        return slot;
      } catch(error) { drop(i); throw error; }
    }
    function bind(post,body,uniforms={},builtins) {
      const {p,locations}=program(post,body,uniforms);
      g.useProgram(p);
      let unit=0;
      for(const [k,v] of Object.entries({...builtins,...uniforms})) {
        if(!locations.has(k)) locations.set(k,g.getUniformLocation(p,k));
        const loc=locations.get(k);
        if(loc===null) continue;
        if(typeof v==='number') g.uniform1f(loc,v);
        else if(v.texture || v.pixels) {
          g.activeTexture(g.TEXTURE0+unit);
          if(v.pixels){
            const slot=uploads[unit]??={texture:g.createTexture(),bytes:0};
            active.add(slot);
            const bytes=4*v.width*v.height;
            reserve(bytes-slot.bytes);
            slot.bytes=bytes;
            allocate(slot.texture,v.width,v.height,false,v.pixels);
          }
          else g.bindTexture(tex,v.texture);
          g.uniform1i(loc,unit++);
        } else if(v.length===16) g.uniformMatrix4fv(loc,false,v);
        else g['uniform'+v.length+'fv'](loc,v);
      }
      g.activeTexture(g.TEXTURE0);
    }
    function begin(slot,solid,clear) {
      g.bindFramebuffer(fb,slot?.fbo??null);
      g.viewport(0,0,slot?.w??canvas.width,slot?.h??canvas.height);
      g.disable(g.BLEND); g.disable(g.CULL_FACE); g.disable(g.SCISSOR_TEST); g.disable(g.DITHER);
      g.depthMask(true); g.depthFunc(g.LESS);
      if(solid) g.enable(g.DEPTH_TEST); else g.disable(g.DEPTH_TEST);
      if(clear) {
        g.clearColor(...clear,1); g.clearDepth(1);
        g.clear(g.COLOR_BUFFER_BIT | (solid?g.DEPTH_BUFFER_BIT:0));
      }
      g.bindVertexArray(solid?vao:null);
    }
    function draw(slot,batches,builtins,clear) {
      begin(slot,true,clear);
      for(const {shape,mat,data} of batches) {
        const transparent=mat.rgba[3]<1;
        if(transparent) {
          g.enable(g.BLEND); g.blendFunc(g.SRC_ALPHA,g.ONE_MINUS_SRC_ALPHA); g.depthMask(false);
        } else { g.disable(g.BLEND); g.depthMask(true); }
        bind(false,mat.shader||'',mat.uniforms,{shadowMap:{texture:white},shadowStrength:0,...builtins});
        g.bindBuffer(g.ARRAY_BUFFER,vertices);
        g.bufferData(g.ARRAY_BUFFER,shape.vertices,g.STREAM_DRAW);
        g.bufferData(g.ELEMENT_ARRAY_BUFFER,shape.ids,g.STREAM_DRAW);
        g.bindBuffer(g.ARRAY_BUFFER,instances);
        g.bufferData(g.ARRAY_BUFFER,new Float32Array(data),g.STREAM_DRAW);
        g.drawElementsInstanced(g.TRIANGLES,shape.ids.length,g.UNSIGNED_INT,0,data.length/20);
      }
    }
    function pass(input,output,body,uniforms,builtins) {
      begin(output,false,origin);
      bind(true,body,uniforms,{...builtins,source:input,depth:{texture:slots[0].depth}});
      g.drawArrays(g.TRIANGLES,0,3);
    }
    function read(slot) {
      g.bindFramebuffer(fb,slot.fbo);
      const bytes=allocateView(Uint8Array,slot.w*slot.h*4);
      g.readPixels(0,0,slot.w,slot.h,g.RGBA,g.UNSIGNED_BYTE,bytes);
      return bytes;
    }
    return {canvas,target,draw,pass,read,screen,evict,release,end,transient,allocateView,retain};
  }

  // A painter's diagram is intentionally approximate. It never supplies GPU samples.
  function diagram(ctx,items,project,light,clear,w,h) {
    ctx.fillStyle=clear; ctx.fillRect(0,0,w,h);
    const faces=[];
    for(const {shape:{vertices:v,ids},m,mat,bevel} of items) {
      const pts=[],ink=[];
      const axes=m.slice(0,3).map(a=>mul(a,1/(dot(a,a)||1)));
      for(let i=0;i<v.length;i+=11) {
        const n=norm(vector(axes,v.subarray(i+3,i+6)));
        const p=add(point(m,v.subarray(i,i+3)),mul(n,bevel));
        pts.push(project(p));
        const k=mat.unlit?1:light.fill+light.power*Math.abs(dot(n,norm(sub(light.position,p))));
        ink.push('rgba('+[0,1,2].map(j=>round(255*k*mat.rgba[j]*v[i+8+j])).join(',')+','+mat.rgba[3]+')');
      }
      for(let i=0;i<ids.length;i+=3) {
        const a=pts[ids[i]],b=pts[ids[i+1]],c=pts[ids[i+2]];
        if(min(a[2],b[2],c[2])<0 || max(a[2],b[2],c[2])>1) continue;
        faces.push({a,b,c,z:a[2]+b[2]+c[2],ink:ink[ids[i]]});
      }
    }
    faces.sort((a,b)=>b.z-a.z);
    for(const {a,b,c,ink} of faces) {
      ctx.beginPath(); ctx.moveTo(a[0],a[1]); ctx.lineTo(b[0],b[1]); ctx.lineTo(c[0],c[1]);
      ctx.closePath(); ctx.fillStyle=ink; ctx.fill();
    }
  }

  function stage(f,dev,lock,retained) {
    const {w,h,t}=f;
    const camera={eye:[2.6,1.9,4],target:[0,.85,0],fov:38,near:.05,far:80,jitter:[0,0],...f.camera};
    const light={position:[-2.7+sin(t)*.65,3.6,2],power:.87,fill:.39,rim:.13};
    const items=[],batches=[],byShape=new Map(),insets=[];
    let parent=pose(origin),projection=lens(camera,w,h),background='#a6cbd5';
    let sw=w,sh=h,current,postIndex=0;
    const options=()=>({time:t,resolution:[w,h],nearPlane:camera.near,farPlane:camera.far});
    function emit(shape,m,materialSpec,bevel=0) {
      if(postIndex) throw Error('Geometry after a stage post pass');
      const mat=material(materialSpec);
      m=compose(parent,m);
      if(!dev) { items.push({shape,m,mat,bevel}); return; }
      const simple=!mat.shader && mat.rgba[3]===1;
      let batch=simple && byShape.get(shape);
      if(!batch) {
        batch={shape,mat,data:[]}; batches.push(batch);
        if(simple) byShape.set(shape,batch);
      }
      batch.data.push(...m[0],...m[1],...m[2],...m[3],...mat.rgba,...mat.props,bevel);
    }
    function flush() {
      if(!dev) throw Error('GPU samples unavailable in CPU diagram');
      if(!current || batches.length) {
        const clear=current?null:rgb(background);
        current=dev.target(0,sw,sh);
        const {position,power,fill,rim}=light;
        batches.sort((a,b)=>b.mat.rgba[3]-a.mat.rgba[3]);
        const uniforms={
          vp:projection.matrix,eye:camera.eye,lightPos:position,power,time:t,
          fill:lock.calibration?0:fill,rim:lock.calibration?0:rim
        };
        if(light.shadows) {
          const n=min(1024,dimension(light.shadowSize??512));
          const buffer=dev.target(4,n,n);
          const lightVP=lens({eye:position,target:light.target??camera.target,
            near:.25,far:40,fov:light.shadowFov??84,jitter:[0,0]},n,n).matrix;
          dev.draw(buffer,batches.filter(b=>b.mat.rgba[3]===1),{...uniforms,vp:lightVP},unit);
          Object.assign(uniforms,{lightVP,shadowStrength:light.shadowStrength??.8,
            shadowMap:{texture:buffer.depth},shadowRadius:light.shadowRadius??1,
            shadowBias:light.shadowBias??.00085});
        }
        dev.draw(current,batches,uniforms,clear);
        batches.length=0; byShape.clear();
      }
      return current;
    }
    const s={
      camera(values) {
        Object.assign(camera,values,f.camera);
        projection=lens(camera,w,h);
      },
      light(values) { Object.assign(light,values); },
      clear(hex) { background=hex; },
      sourceSize(width,height) {
        if(current) throw Error('Source size changed during pass');
        sw=dimension(width); sh=dimension(height);
      },
      project:p=>projection.project(point(parent,p)),
      scaleBar(a,b,label) {
        const start=s.project(a),end=s.project(b);
        f.annotate(c=>{
          const [x,y]=start,[u,v]=end;
          if(start[2]<0 || end[2]<0 || start[2]>1 || end[2]>1) return;
          c.translate(x,y); c.rotate(Math.atan2(v-y,u-x));
          const length=hypot(u-x,v-y);
          c.beginPath(); c.moveTo(0,-3); c.lineTo(0,3); c.moveTo(0,0); c.lineTo(length,0);
          c.moveTo(length,-3); c.lineTo(length,3);
          c.strokeStyle='#122433'; c.lineWidth=3; c.stroke();
          c.strokeStyle='#fff'; c.lineWidth=1; c.stroke();
          c.textAlign='center'; c.font='11px sans-serif';
          const text=label??(hypot(...sub(b,a)).toFixed(2)+' m');
          c.strokeStyle='#122433'; c.lineWidth=3; c.strokeText(text,length/2,-6);
          c.fillStyle='#fff'; c.fillText(text,length/2,-6);
        });
      },
      inset(x,y,width=24,height=16,dx=w-width*4-6,dy=6) {
        if(f.overlay) insets.push({x,y,width,height,dx,dy});
      },
      group(p,r,callback) {
        const previous=parent; parent=compose(parent,pose(p,r));
        try { return callback(); } finally { parent=previous; }
      },
      box(p,size,mat,r,bevel=.014) {
        size=triple(size);
        const b=max(0,min(bevel,.18*min(...size)));
        emit(b?rounded:plain,pose(p,r,size.map(x=>x-2*b)),mat,b);
      },
      sphere(p,radius,mat,r) { emit(ball,pose(p,r,triple(radius)),mat); },
      rod(a,b,radius,mat,n=12) {
        const dy=sub(b,a);
        if(!hypot(...dy)) return;
        const y=norm(dy), x=norm(cross(Math.abs(y[1])>.98?[0,0,1]:up,y));
        emit(cylinder(n),[mul(x,radius),dy,mul(cross(x,y),radius),mul(add(a,b),.5)],mat);
      },
      mesh(data,mat) { emit(geometry(data),pose(origin),mat); },
      shadow([x,y,z],rx,rz) {
        if(lock.calibration) return;
        for(const k of [1,.78,.55]) s.sphere([x,y+.002,z],[rx*k,.0015,rz*k],
          {color:'#142236',opacity:.15,unlit:true});
      },
      texture(width,height,pixels) {
        if(!Number.isSafeInteger(width)||width<1||!Number.isSafeInteger(height)||height<1||
            pixels?.byteLength!==width*height*4) throw RangeError('Expected RGBA8 texture data');
        if(!retained.has(pixels.buffer)) dev?.transient(pixels.buffer.byteLength,pixels.buffer);
        return {width,height,pixels};
      },
      post(body,uniforms) {
        if(!dev) return;
        const input=flush();
        current=dev.target(1+(postIndex++%2),w,h);
        dev.pass(input,current,body,uniforms,options());
      },
      pixels() { flush(); return dev.read(current); },
      depth() {
        flush();
        const slot=dev.target(3,sw,sh);
        dev.pass(current,slot,encodeDepth,{},options());
        const bytes=dev.read(slot);
        const data=dev.allocateView(Float32Array,sw*sh);
        for(let i=0;i<data.length;i++) data[i]=(bytes[4*i]*65536+bytes[4*i+1]*256+bytes[4*i+2])/16777215;
        return data;
      }
    };
    station(s,p=>point(parent,p),light,lock);
    function finish(c,snapshot) {
      if(!dev) diagram(c,items,projection.project,lock.calibration?{...light,fill:0}:light,background,w,h);
      else {
        const canvas=dev.canvas;
        dev.screen(w,h);
        dev.pass(flush(),null,'',{},options());
        c.drawImage(canvas,0,0);
      }
      // Copy from an untouched presentation snapshot before any locator or text.
      if(insets.length) {
        const rw=current?.w??w,rh=current?.h??h;
        const raw=snapshot(rw,rh);
        raw.width=rw; raw.height=rh;
        // Resolve the diagnostic image at native resolution. Only the final
        // crop resamples it, even for supersampling and fractional ratios.
        if(dev&&(rw!==w||rh!==h)){
          dev.screen(rw,rh);
          dev.pass(current,null,'color=texelFetch(source,ivec2(gl_FragCoord.xy),0).rgb;',{},options());
          raw.getContext('2d').drawImage(dev.canvas,0,0);
        }else raw.getContext('2d').drawImage(c.canvas,0,0);
        for(const {x,y,width,height,dx,dy} of insets) f.annotate(ctx=>{
          ctx.imageSmoothingEnabled=false;
          ctx.drawImage(raw,x*rw/w,y*rh/h,width*rw/w,height*rh/h,dx,dy,width*4,height*4);
          for(const [a,b,r,q] of [[x,y,width,height],[dx,dy,width*4,height*4]]) {
            ctx.strokeStyle='#152838'; ctx.lineWidth=3; ctx.strokeRect(a-.5,b-.5,r+1,q+1);
            ctx.strokeStyle='#fff'; ctx.lineWidth=1; ctx.strokeRect(a-.5,b-.5,r+1,q+1);
          }
          const ruler=4*w/(current?.w??sw);
          ctx.fillStyle='#152838'; ctx.fillRect(dx,dy+4*height+2,ruler+2,4);
          ctx.fillStyle='#fff'; ctx.fillRect(dx+1,dy+4*height+3,ruler,2);
        });
      }
      return [sw,sh];
    }
    return {s,finish};
  }

  function station(s,worldPoint,light,lock) {
    // Six metre open frontage. The slat gaps and basalt steps are real voids.
    s.coast=({floor=true,water=true,house=true,basalt=true}={})=>{
      light.shadows??=!lock.calibration;
      if(water) s.box([0,-.39,0],[32,.12,32],'water',origin,0);
      if(basalt) for(let i=-6;i<=6;i++) for(let j=0;j<3;j++) {
        const height=.38+j*.68+.31*cos(i*1.9)+.12*sin(i*5+j);
        s.rod([i*1.45,-.5,-6-j*1.22],[i*1.45,height,-6-j*1.22],.97,
          j===0?'#58757b':'basalt',7);
      }
      if(floor) {
        s.box([0,-.21,0],[6,.4,4.5],'slate');
        for(let i=-5;i<=5;i++) {
          s.box([i*.54,-.025,0],[.531,.05,4.48],i%2?'#647987':'#6d828f');
          s.rod([i*.54,.001,2.03],[i*.54,.006,2.03],.023,'brass',8);
        }
      }
      if(house) {
        for(const x of [-2.93,2.93]) {
          for(const z of [-4.5,-2.1]) {
            s.box([x,1.24,z],[.14,3.48,.14],'slate');
            s.box([x,.16,z],[.19,.32,.19],'copper');
          }
          s.box([x,2.8,-3.3],[.16,.22,2.6],'copper');
        }
        s.box([0,3,-3.3],[6.28,.18,2.96],'slate');
        s.box([0,2.82,-2.06],[6,.21,.18],'copper');
        for(let i=-14;i<=14;i++) s.box([i*.2,1.46,-4.5],[.129,2.86,.07],'#a77849',[0,.3,0]);
      }
    };
    s.gauge=(base,angle=0)=>s.group(base,origin,()=>{
      s.shadow(origin,.39,.23);
      s.rod(origin,[0,.09,0],.24,'slate',24);
      s.rod([0,.09,0],[0,.86,0],.064,'copper');
      for(const y of [.1,.74,.82]) s.rod([0,y,0],[0,y+.046,0],.093,'brass');
      s.rod([0,1,-.08],[0,1,.06],.28,'brass',36);
      s.rod([0,1,.06],[0,1,.067],.249,'chalk',36);
      for(let i=-6;i<=6;i++) s.group([0,1,.074],[0,0,i*.32],()=>{
        s.box([0,.205,0],[.012,i%3?.031:.061,.009],'slate',origin,0);
      });
      return s.group([0,1,.094],[0,0,angle],()=>{
        s.box([0,.066,0],[.025,.297,.021],'#ac4227');
        s.rod([0,0,-.03],[0,0,.03],.046,'brass');
        s.rod([0,-.11,0],[0,-.11,.14],.021,'copper');
        s.sphere([0,-.11,.14],.042,'amber');
        return worldPoint([0,-.11,.14]);
      });
    });
    s.vane=(base,t=0)=>s.group(base,origin,()=>{
      s.rod(origin,[0,1.93,0],.027,'brass');
      s.sphere([0,1.94,0],.055,'copper');
      const positions=[],indices=[],uv=[];
      for(let i=0;i<=24;i++) {
        const u=i/24;
        for(let j=0;j<=5;j++) {
          const v=j/5,k=positions.length/3;
          positions.push(u*.92,1.86-.43*v-.1*u*u,.135*u*sin(u*9-t*5+v));
          uv.push(u,v);
          if(i&&j) indices.push(k-7,k-6,k,k-7,k,k-1);
        }
      }
      s.mesh({positions,indices,uv},'canvas');
    });

    // Local joint rotations propagate to the distal links. A supplied hand
    // target is a world-space gauge grip, clamped to the two-link reach.
    s.mannequin=(base,t=0,{yaw=0,stride=1,grip}={})=>s.group(base,[0,yaw,0],()=>{
      const joints={},phase=2*PI*t;
      const joint=(name,p,r)=>{
        joints[name]=worldPoint(p);
        s.sphere(p,r,'copper');
      };
      const link=(a,b,r)=>{
        s.rod(a,b,r*.63,'slate');
        s.rod(add(a,mul(sub(b,a),.12)),add(a,mul(sub(b,a),.87)),r,'chalk');
        s.rod(add(a,mul(sub(b,a),.75)),add(a,mul(sub(b,a),.81)),r*1.03,'brass');
      };
      s.shadow(origin,.35,.23);
      const pelvis=[0,.91-.036*stride*Math.cos(phase)**2,0];
      joints.pelvis=worldPoint(pelvis);
      s.sphere(pelvis,[.176,.107,.125],'slate');
      for(const sign of [-1,1]) {
        const side=sign<0?'left':'right';
        const swing=sign*sin(phase)*stride;
        const flex=.54*max(0,sign*cos(phase))*stride;
        s.group(add(pelvis,[.105*sign,0,0]),[swing*.44-flex*.5,0,0],()=>{
          joint(side+'Hip',origin,.067);
          const knee=[0,-.41,0];
          link(origin,knee,.076);
          s.group(knee,[flex,0,0],()=>{
            joint(side+'Knee',origin,.066);
            const ankle=[0,-.403,0];
            link(origin,ankle,.061);
            joint(side+'Ankle',ankle,.047);
            s.group(ankle,[-swing*.44-flex*.5,0,0],()=>{
              s.box([0,-.046,.047],[.133,.102,.244],'slate');
            });
          });
        });
      }
      s.group(pelvis,[.045,.13*sin(phase)*stride,0],()=>{
        s.rod(origin,[0,.33,0],.077,'brass');
        s.sphere([0,.297,0],[.202,.232,.127],'chalk');
        s.box([0,.334,.121],[.108,.078,.023],'copper');
        s.rod([0,.464,0],[0,.585,0],.064,'slate');
        s.group([0,.648,0],[0,.24*sin(phase),0],()=>{
          joints.head=worldPoint(origin);
          s.sphere(origin,[.118,.142,.121],'chalk');
          s.sphere([0,.008,.078],[.115,.054,.063],'slate');
          s.box([0,.008,.14],[.087,.014,.01],'amber');
        });
        for(const sign of [-1,1]) {
          const side=sign<0?'left':'right',swing=sign*sin(phase)*stride;
          const a=[sign*.21,.421,0];
          joint(side+'Shoulder',a,.076);
          if(grip && sign===1) {
            const shoulder=worldPoint(a),delta=sub(grip,shoulder);
            const dir=hypot(...delta)>0?norm(delta):up;
            const d=min(.56,max(.04,hypot(...delta)));
            const pole=Math.abs(dir[1])>.98?[1,0,0]:[0,-1,0];
            const sideAxis=norm(sub(pole,mul(dir,dot(pole,dir))));
            const along=(d*d+.3**2-.26**2)/(2*d);
            const elbow=add(mul(dir,along),mul(sideAxis,Math.sqrt(max(0,.3**2-along**2))));
            const local=p=>[0,1,2].map(i=>dot(p,sub(worldPoint(unit.map((_,j)=>+(i===j))),worldPoint(origin))));
            const b=add(a,local(elbow)),c=add(a,local(mul(dir,d)));
            link(a,b,.052); link(b,c,.044);
            joint('rightElbow',b,.048); joint('rightHand',c,.06);
          } else s.group(a,[-.39*swing,0,.12*sign],()=>{
            const elbow=[0,-.3,0];
            link(origin,elbow,.052);
            s.group(elbow,[-.37-.17*cos(phase),0,0],()=>{
              const hand=[0,-.26,0];
              joint(side+'Elbow',origin,.048);
              link(origin,hand,.044);
              joint(side+'Hand',hand,.06);
            });
          });
        }
      });
      return joints;
    });
  }

  function dimension(n) {
    if(!Number.isFinite(n) || n<1 || n>2048) throw RangeError('Invalid stage dimension');
    return round(n);
  }
  function metric(label,value,unit='',precision=2,provenance='simulated') {
    return {label,value:Number.isFinite(value)?value:null,unit,precision,provenance};
  }
  function random(seed,tick) {
    let n=(seed^Math.imul(tick+1,0x9e3779b1))>>>0;
    return ()=>((n=(Math.imul(n,1664525)+1013904223)>>>0)/4294967296);
  }
  function sideFor(meta,frame,lock) {
    const w=dimension(lock.width??384),h=dimension(lock.height??216);
    const bytes=4*w*h;
    reserve(bytes);
    sides++;
    const canvas=document.createElement('canvas');
    canvas.width=w; canvas.height=h;
    const ctx=canvas.getContext('2d');
    let dev,values,seed,camera,state,tick,rendered,reading,closed=false;
    let history=0, retained=new Set();
    function accountHistory() {
      const buffers=new Set(), next=retainedBytes(state,buffers);
      dev?.retain(buffers);
      retained=buffers;
      try { reserve(next-history); }
      catch(error) { rewind(); throw error; }
      history=next;
    }
    function rewind() {
      used-=history; history=0; retained.clear();
      tick=-1; rendered=-1; state={}; reading=null;
    }
    function reset(v={},n=1,view={}) {
      if(closed) throw Error('Stage side disposed');
      values=Object.freeze({...v}); seed=n; camera=structuredClone(view||{});
      dev=meta.renderer==='G' && !lock.cpu?getDevice():null;
      rewind();
    }
    function inputs(i) {
      return {v:values,seed,tick:i,t:i/60,w,h,camera,state,gpu:!!dev,metric,random:random(seed,i)};
    }
    function sample(overlay,present) {
      let snapshot,snapshotBytes=0;
      try {
        return drawFrame(overlay,present,(rw,rh)=>{
          reserve(4*rw*rh);
          snapshotBytes=4*rw*rh;
          return snapshot=document.createElement('canvas');
        });
      } catch(error) {
        dev?.release();
        rewind();
        throw error;
      } finally {
        dev?.end();
        if(snapshot) { snapshot.width=snapshot.height=0; used-=snapshotBytes; }
      }
    }
    function drawFrame(overlay,present,snapshot) {
      const f=inputs(tick), annotations=[], paint=[];
      const spatial=meta.renderer==='G';
      const model=spatial?stage(f,dev,lock,retained):null;
      Object.assign(f,{overlay,first:rendered!==tick,s:model?.s,
        annotate:fn=>{if(overlay) annotations.push(fn);},paint:fn=>paint.push(fn)});
      const result=frame(f);
      accountHistory();
      rendered=tick;
      if(!present) return;
      ctx.resetTransform(); ctx.clearRect(0,0,w,h);
      const source=model?model.finish(ctx,snapshot):[w,h];
      const fallback=spatial&&!dev;
      function apply(fn) {
        ctx.save();
        try { fn(ctx); } finally { ctx.restore(); }
      }
      paint.forEach(apply);
      if(lock.calibration && spatial) {
        ctx.fillStyle='#767676'; ctx.fillRect(5,h-16,11,11);
        ctx.fillStyle='#fff'; ctx.fillRect(17,h-16,11,11);
      }
      annotations.forEach(apply);
      if(fallback) {
        ctx.fillStyle='#142236';ctx.fillRect(0,0,101,20);
        ctx.fillStyle='#fff';ctx.font='12px sans-serif';ctx.fillText('CPU diagram',8,14);
      }
      reading={...result,tick,renderer:spatial?(dev?'webgl2':'diagram'):'canvas',
        fallback,grid:[w,h],source,samples:result.samples??lock.samples??1,revision:meta.revision??1};
      return reading;
    }
    function ensureDevice() {
      if(closed) throw Error('Stage side disposed');
      if(dev && dev!==device) {
        dev=null; rewind();
      }
    }
    function seek(to,budget=Infinity) {
      ensureDevice();
      to=min(meta.durationTicks,max(0,round(to)));
      if(!Number.isFinite(to)) throw RangeError('Invalid stage tick');
      if(to<tick) rewind();
      if(to!==tick) reading=null;
      if(!meta.step && !meta.temporal) tick=to;
      while(tick<to && budget-->0) {
        if(meta.temporal && tick>=0 && rendered!==tick) sample(false,false);
        tick++;
        if(meta.step) { meta.step(inputs(tick)); accountHistory(); }
      }
      return tick===to;
    }
    function render(target,overlay=false) {
      const at=tick;
      ensureDevice();
      if(tick<0) seek(max(0,at));
      const out=target.getContext?target.getContext('2d'):target;
      const result=sample(!!overlay,true);
      out.save(); out.resetTransform();
      out.clearRect(0,0,out.canvas.width,out.canvas.height);
      out.drawImage(canvas,0,0,out.canvas.width,out.canvas.height);
      out.restore();
      return result;
    }
    function dispose() {
      if(closed) return;
      used-=bytes+history; retained.clear();
      if(!--sides) device?.release();
      closed=true; state=reading=dev=null; canvas.width=canvas.height=0;
    }
    reset(meta.presets?.[0]?.values);
    return {reset,seek,render,read:()=>reading,dispose};
  }

  function sceneFor(meta,frame,core=false) {
    const ticks=t=>round(t*60);
    const scene={...meta,revision:meta.revision??1,durationTicks:ticks(meta.duration),
      diagnosticTick:ticks(meta.diagnosticTime??meta.duration/2),
      markers:(meta.markers||[]).map(m=>({...m,tick:ticks(m.t)}))};
    const diagnostic=/^(light-(0[6-9]|1[012])|surface-0[56])$/.test(meta.id);
    scene.createSide=(side,shared={},lock={})=>sideFor(scene,frame,{calibration:diagnostic,...lock});
    // Planar pack frames compute their signals before queuing Canvas work.
    // Core scenes instead obtain their readings inside the paint callback.
    if(!core && meta.renderer==='P') scene.sampleSignal=(v,tick,seed,[w,h])=>{
      const result=frame({v,tick,t:tick/60,seed,w,h,samplesOnly:true,
        metric:(label,value,unit,precision)=>metric(label,value,unit,precision),
        paint(){},annotate(){}});
      return result.metrics;
    };
    if(!core) scene.draw=(ctx,t,values,overlay,seed)=>{
      const instance=scene.createSide('A');
      try {
        instance.reset(values,seed);
        instance.seek(ticks(t));
        return instance.render(ctx,overlay).metrics;
      } finally { instance.dispose(); }
    };
    return scene;
  }
  function register(meta,frame) {
    const scene=sceneFor(meta,frame);
    (window.LabScenes??=[]).push(scene);
    return scene;
  }
  function adapt(core) {
    return sceneFor({...core,renderer:'P'},f=>{
      const metrics=[], result={metrics};
      f.paint(c=>{
        c.scale(f.w/480,f.h/270);
        metrics.push(...core.draw(c,f.t,f.v,f.overlay,f.seed).map(m=>({precision:2,provenance:'illustrative',...m})));
        result.description=core.title+' at '+f.t.toFixed(2)+' s. '+
          metrics.map(m=>m.label+' '+m.value+(m.unit?' '+m.unit:'')).join(', ')+'.';
      });
      return result;
    },true);
  }
  function memory(resetPeak=false) {
    if(resetPeak) peak=used;
    return {used,peak,limit};
  }
  window.LabStage=Object.freeze({register,adapt,memory,retry(){ lost=false; return !!getDevice(); }});
})();
