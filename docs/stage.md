# Shared lab stage
Load labs/stage.js as a classic script after scenes.js and before the scene packs and UI. Each pack calls window.LabStage.register(meta, frame) once per row. Appends and returns scene. meta as in scenes.js (seconds for duration, diagnosticTime and markers[].t, presets [{name,values}], controls [{key,label,min,max,step,unit}], plus pack, mechanism, limits, renderer:'G' or 'P', revision:1). Adds durationTicks, diagnosticTick, markers[].tick, draw(ctx,t,values,overlay,seed) returning metric array, createSide(side,shared={},lock={}). The example assumes the pack supplies meta.
```js
const S=window.LabStage;
S.register(meta, f=>{
  const {s,v,t,metric}=f;
  s.camera({eye:[2,1.6,4],target:[0,.8,0],fov:38});
  s.light({position:[-2,3,2],power:1});
  s.coast({house:false,basalt:true,water:true,floor:true});
  s.box([0,.6,0],[.7,1.2,.5],'slate',[0,t,0]);
  s.rod([0,1,0],[v.reach,1.3,0],.05,'brass');
  s.sphere([v.reach,1.3,0],.12,{color:'#ffc457',roughness:.3,metal:.5});
  f.annotate(c=>{let [x,y]=s.project([v.reach,1.3,0]); c.fillStyle='white';c.fillText('Tip',x,y)});
  return {metrics:[metric('Reach',v.reach,'m',3,'simulated'),metric('Height',1.3,'m')],description:'The tip moves outward.'};
});
```
f has v (values), seed, tick, t seconds, w,h (measurement grid), camera (shared overrides), overlay boolean, gpu boolean, state (mutable per side cleared on reset/backward), random() deterministic per tick, metric(label,value,unit='',precision=2,provenance='simulated') where null means unavailable. Return object as above. Frame is synchronous, deterministic at any tick, called again on redraw. For incremental simulation only, meta.step(f) mutates f.state for ticks 0..tick inclusive once on seek (same fields except drawing). For history needing every rendered tick set meta.temporal=true, frame runs also on intervening ticks, f.first true on first frame at tick only (guard history writes). Keep CPU paths meaningful, never use side as input.

## Scene coordinates and geometry

G uses s (metres, right handed Y up, +Z toward camera, rotations XYZ radians, sizes full, positions centres). Defaults eye [2.6,1.9,4], target [0,.85,0], near .05 far 80. s.camera({eye,target,fov,near,far,jitter:[dx,dy]}) jitter in pixels, s.light({position,power,fill,rim}), s.clear('#rrggbb') before drawing. s.project(point) returns [x,y,depth01] top left. s.box(center,size,mat,rotation?,bevel?) default small bevel, 0 sharp. s.sphere(center,radiusOrXYZRadii,mat,rotation?), s.rod(a,b,radius,mat,segments=12), s.mesh({positions,indices?,normals?,uv?,colors?},mat) flat numeric arrays triangles, colors RGB 0..1 multiplicative, auto vertex normals. s.group(position,rotation,()=>{...}) local transform hierarchy. Material hex #rrggbb or chalk/slate/copper/brass/amber/canvas/water/basalt or {color,roughness,metal,unlit,shader,uniforms}. s.coast({floor,water,house,basalt}) all default true, floor y=0. s.shadow([x,y,z],rx,rz) decorative contact. s.gauge(base,angle), s.vane(base,t), s.mannequin(base,t,{yaw:0,stride:1}) returns world joints. No scenery automatic.

## Shader passes

GPU custom GLSL ES 300 fragment BODY strings, no main/version. Material shader modifies vec3 color (lit), inputs vec3 world, normal, view (toward eye), base, vec2 uv, vec3 eye, lightPos, float time. s.post(body,uniforms={}) fullscreen pass after queued geometry, repeatable, modifies vec3 color, inputs vec2 uv (bottom left), sampler2D source, depth (original non-linear), vec2 resolution, float time, nearPlane, farPlane, float linearDepth(float d). Uniforms auto-declared by key, numbers float, arrays vec2/3/4, s.texture(width,height,rgbaUint8Array) sampler2D (bottom row first). s.pixels() returns current RGBA Uint8Array bottom row first; s.depth() returns Float32Array depth01 same convention. Call after geometry. s.sourceSize(w,h) before geometry for scale experiments, passes resolve to measurement size. No drawing geometry after post. Gate GPU reads/effects on f.gpu. GPU-free diagram automatically projects same triangles; supplement or replace via f.paint(c=>...) for CPU fallback. P uses f.paint directly (2D context grid coordinates). f.annotate(c=>...) runs only if overlay after presentation, never measured.

## Side lifecycle

UI calls side.reset(values,seed,camera={}), side.seek(integerTick), side.render(canvasOr2DContext,overlayBoolean), side.read() -> {metrics,description,tick,renderer:'webgl2'|'diagram'|'canvas',fallback:boolean,grid:[w,h],source:[w,h],samples,revision}, side.dispose(). render returns same object. lock={width:384,height:216,cpu:false,calibration:false,samples:1}. Optional side.seek(tick,maxSteps) returns false until complete, repeat until true, omit budget for synchronous. window 'labstagecontextlost' event, LabStage.retry() returns boolean, rebuild sides after loss/retry. Keep pair revisions in host. LabStage.adapt(coreScene) returns core scene copy with createSide. UI owns accessible table, controls, playback, comparison and unavailable deltas.

## Running an experiment

Use the same seed, tick, lock and camera on A and B. A side owns its simulation state and rendered readings. The device reuses a single scratch framebuffer set sequentially. Finish all measurements synchronously in the frame callback. Copy any history you need into `f.state` before returning. Never retain a stage object, mutate another side or use the side label as a simulation input.

```js
const lock = {width:384, height:216};
const a = scene.createSide('A', {}, lock);
a.reset(scene.presets[0].values, 1234, {});
a.seek(scene.diagnosticTick);
const reading = a.render(canvas, true);
a.dispose();
```

Use `meta.step` for CPU solvers. The step callback runs once per integer tick including zero. For a temporal filter set `meta.temporal=true` and update state only when `f.first` is true. Cache the output for repeated renders. Seeking backwards clears state and replays from zero. During a bounded seek the caller can supply a new destination on the next turn. Commit a pair only after both calls return true and both readings match the active revision. Always rebuild on a lock change. The legacy draw adapter samples from scratch and can be slow on temporal rows.

## Coastal instruments

All geometry and materials are constructed locally. The slatted pump house spans six metres along X, behind a deck at Y = 0. The vane uses a subdivided cloth strip with prescribed waves. Use a simulated mesh for cloth measurements. The gauge returns the world position of its rotating grip. Pass it to the 1.7 m mannequin to drive its right shoulder, elbow and hand with a two-link reach. The forearm is 0.26 m and the upper arm is 0.30 m. The hand stops at the reachable limit. The default gait is illustrative. Use authored joint tracks for motion measurements.

```js
s.coast();
s.vane([-1.5,0,-.5], t);
const grip = s.gauge([.29,0,.06], .55*Math.sin(t));
const joints = s.mannequin([-.12,0,0], t, {stride:0, grip});
s.scaleBar([-.5,0,.5],[.5,0,.5]);
```

The returned joints include pelvis, head and left/right Hip, Knee, Ankle, Shoulder, Elbow and Hand, for example `joints.rightHand`. A static instrument shot can use just one prop. The camera never orbits automatically. Shared camera fields override the scene lens. Jitter uses display-grid pixels with positive Y down.

## Lighting and calibration

The default material uses a warm moving key, cool fill, roughness-dependent highlights and a grazing rim. This is a display-space approximation with fixed exposure. Use unlit geometry or a custom shader for calibrated radiometry. The stage does not infer optical transmission or energy transport.

The coast enables perspective shadow mapping from the key toward the camera target. For a custom set, enable it explicitly. Shadow size is limited to 1024. Radius is a 3 by 3 filter spacing in shadow texels and bias is in nonlinear depth units. The map covers one light frustum. Opaque geometry casts shadows. Translucent surfaces blend after opaque draws and do not write depth. Submit overlapping translucent surfaces back to front.

```js
s.light({position:[-2,3,2], target:[0,.6,0], shadows:true, shadowSize:512,
  shadowFov:84, shadowRadius:1, shadowBias:.00085, shadowStrength:.8});
```

Calibration defaults on for light-06 through light-12 and surface-05 through surface-06. It suppresses fill, rim, decorative contact shadows and implicit coast shadows. Explicitly enable the shadow map when testing it. The 18% gray and white patches are presentation marks. Like annotations, they never enter GPU reads. Use `s.scaleBar(worldStart,worldEnd,label?)` after setting the camera. Use `s.inset(x,y,width,height,dx,dy)` for a fourfold nearest-neighbor crop with a locator and horizontal ruler one source pixel wide (4 times grid width divided by source width). All six arguments refer to the top-left measurement grid. Use identical coordinates on both sides.

## Buffers and effects

The camera uses a perspective matrix and a 24-bit depth texture. Each scene queues geometry before its first read or post pass. Batch compatible primitives by shape using instanced transforms, tints and surface parameters. Vertex normals use the inverse transpose. Triangle meshes without normals receive area-weighted vertex normals. Split vertices at hard edges. Avoid zero scale and degenerate triangles.

```js
if (f.gpu) {
  s.post(`
    float metres = linearDepth(texture(depth, uv).r);
    color = mix(color, mistColor, 1. - exp(-density * metres));
  `, {mistColor:[.6,.75,.85], density:f.v.density});
  const rgba = s.pixels();
}
```

Keep uniform names distinct from built-ins, including power, fill, rim, lightVP, shadowMap, shadowBias, shadowRadius and shadowStrength. Use constant shader strings with uniforms for varying parameters. Program caching is limited to 40 variants. RGBA8 color and uploaded textures use linear filtering with clamped edges. Depth uses nearest filtering. A source-size override affects geometry and raw reads. After a post pass color reads use the measurement grid, while depth reads still use the original geometry size. Depth readback packs the depth value through a separate RGB pass. Expect normal floating-point and byte rounding across devices.

At 384 by 216 the shared geometry color and depth, two post targets and depth readback target use about 1.58 MiB combined. A 512 square shadow target adds 2 MiB. The shared 48 MiB limit covers live side canvases, the WebGL presentation buffer, inset snapshots, pixel uploads and their textures, color and depth readbacks, framebuffer attachments (four bytes each per color or depth pixel) and retained ArrayBuffers, typed array backing stores and HTML canvases in side state. Store histories in typed arrays. The stage checks retained state after each step and frame callback. It counts views sharing a buffer once per side. Caller-owned output canvases, other temporary JavaScript allocations, mesh buffers and driver overhead are outside this render target estimate.

The stage releases idle scratch targets under pressure. If the requested frame still exceeds the limit it raises a RangeError and discards the incomplete frame. Dispose unused sides, reset the failed side and seek again before presenting. Disposing the last side releases the shared targets. Keep uploaded maps at or below 512 square and account for those allocations in each pack. The engine does not automatically lower a locked grid or evict application history.

## Failure and validation

On device loss, pause the pair, invalidate pending results and rebuild the two sides in diagram mode. A bounded seek after loss starts diagram replay from zero within the supplied step count. A direct render without a preceding seek rebuilds the current tick synchronously. Retry with `LabStage.retry()` and reconstruct both sides from saved settings. The CPU diagram sorts projected triangles by mean depth and approximates lighting. Intersecting surfaces or near-plane cuts can be inaccurate. It does not run GLSL, compute shadow maps or reproduce pixel effects. Supply an explanatory CPU drawing and null for each unavailable reading. The host owns accessible fallback text and planar sample tables. A diagram cannot certify a WebGL result.

The integration suite opens local files in offline Chrome and checks real depth occlusion, shader inputs, post passes, source grids, articulated reach, shadows, repeatable seeks, presentation overlays, context loss, retry, CPU-only mode and the nine legacy adapters.

```powershell
$env:NODE_PATH=(Resolve-Path .local/playground-qa/node_modules).Path
$env:GUIDE_CHROME='C:/Program Files/Google/Chrome/Application/chrome.exe'
node --test tests/stage.test.js
```
