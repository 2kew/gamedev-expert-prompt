// Light experiments at the pump house. All dimensions are in metres.
(() => {
  'use strict';
  const {PI, abs, min, max, floor, round, sin, cos, exp, sqrt, hypot, tan} = Math;
  const clamp = n => min(1, max(0,n));
  const sub = (p,q) => p.map((a,i)=>a-q[i]);
  const dot = (p,q) => p[0]*q[0]+p[1]*q[1]+p[2]*q[2];
  const unit = p => p.map(a=>a/hypot(...p));
  const cross = ([x,y,z],[u,v,w]) => [y*w-z*v,z*u-x*w,x*v-y*u];
  const wave = t => sin(PI*(t-1.5)/3);
  const control = (key,label,min,max,step,unit='') => ({key,label,min,max,step,unit});
  const unlit = color => ({color,unlit:true});
  const dark = '#142236', warm = '#ffcc7b', cool = '#8ef3de';
  const sweeps=[
    'Sweep the sun behind fixed shutters.',
    'Move the far post 16 cm either side of its mark.',
    'Move the far post through the mist below the sill.',
    'Move the sun from left to right behind the frame.',
    'Sweep sunlight across a line 50 cm inside the shutters.',
    'Sweep a patch of light across the left wall.',
    'Sweep a patch of light across the painted wall.',
    'Move the cart between stops 3.6 m apart.',
    'Vary the incident angle above a fixed blade.',
    'Change the slope of rays crossing the blade.',
    'Move the projected edge across the shadow cells.',
    'Sweep the wall key while keeping the sky fixed.',
    'Traverse the overhead lamp along a 1.1 m rail.',
    'Sweep the lamp 32 cm either side of the left card.',
    'Drop the input by four stops at 1 s.',
    'Vary all five marks by the same fraction.'
  ];

  function experiment(n,title,question,terms,action,mechanism,limits,controls,pair,draw,
    events=['Start','Midpoint','Far limit'],diagnosticTime=1.5) {
    const presets=pair.map(([name,...settings])=>({
      name,values:Object.fromEntries(controls.map(({key},i)=>[key,settings[i]]))
    }));
    const markers=[0,diagnosticTime,n===15?4.5:3].map((t,i)=>({t,label:events[i]}));
    if(n===15) markers.splice(1,0,{t:1,label:'Doorway'});
    window.LabStage.register({
      id:'light-'+String(n).padStart(2,'0'),pack:'light',title,question,terms,
      prompt:action,input:sweeps[n-1],mechanism,limits,controls,presets,markers,
      renderer:n>14?'P':'G',revision:1,duration:6,diagnosticTime
    },draw);
  }

  function stroke(c,points,color,width=1.5) {
    c.beginPath();
    points.forEach(([x,y],i)=>i?c.lineTo(x,y):c.moveTo(x,y));
    c.strokeStyle=color; c.lineWidth=width; c.stroke();
  }

  // Show the same diagnostic profile in the interactive diagram even with
  // annotations off. Normalized display only, never sampled back for metrics.
  function profile(f,label,values,marker) {
    (f.gpu?f.annotate:f.paint)(c=>{
      const {w,h}=f, x=40, y=h-8, span=w-x-10, height=h*.145;
      c.fillStyle='rgba(12,18,32,.92)';
      c.fillRect(x-5,y-height-19,span+10,height+24);
      c.font='12px sans-serif'; c.fillStyle='#fff'; c.fillText(label,x,y-height-5,span);
      stroke(c,values.map((v,i)=>[x+i*span/(values.length-1),y-clamp(v)*height]),warm);
      if(marker!==undefined) {
        const k=x+span*clamp(marker);
        stroke(c,[[k,y],[k,y-height]],cool,2);
      }
    });
  }
  const line = (n,fn) => Array.from({length:n},(_,i)=>fn(i/(n-1),i));

  // World rays have an axial length of one. Multiplication by linear depth
  // reconstructs the visible point, including on an off-axis view.
  function lens(f,eye,target) {
    const camera={eye,target,fov:38,...f.camera};
    f.s.camera(camera);
    const forward=unit(sub(camera.target,camera.eye));
    const right=unit(cross(forward,!forward[0]&&!forward[2]?[0,0,-1]:[0,1,0]));
    const y=tan(camera.fov*PI/360);
    return {origin:camera.eye,forward,right,up:cross(right,forward),
      extent:[y*f.w/f.h,y],shift:camera.jitter||[0,0]};
  }
  const worldRay=`
    vec2 offset=(2.*uv-1.+vec2(-2.,2.)*shift/resolution)*extent;
    vec3 ray=forward+right*offset.x+up*offset.y;
    float z=linearDepth(texture(depth,uv).r);
    float path=z*length(ray);
  `;
  function dock(s) {
    s.coast({house:false,basalt:false,water:false});
    for(const x of [-2.82,2.82]) {
      s.box([x,1.5,-2],[.23,3,.25],'slate');
      s.box([x,.19,-2],[.28,.38,.29],'copper');
    }
    s.box([0,2.91,-2],[5.8,.21,.27],'slate');
    s.box([0,.32,-2],[5.6,.64,.18],'slate');
    s.box([0,.65,-2],[5.54,.05,.24],'brass');
  }

  // A thin louver plane is shared by the geometric blades, the floor and
  // the shadow test at every midpoint of a view ray.
  const aperture=`
    vec2 q=p.xy+(p.z+2.)*slope;
    float gap=abs(mod(q.x+.5*pitch,pitch)-.5*pitch);
    bool sunlit=gap>halfBlade && abs(q.x)<2.705 && q.y>.675 && q.y<2.805;
  `;
  function shafts(f) {
    const {s,t,v,metric}=f;
    const camera=lens(f,[1.45,1.57,3.6],[0,1.29,-.9]);
    const steps=v.steps??32, pitch=v.pitch??.55, halfBlade=pitch*(1-(v.open??32)/100)/2;
    const slope=[-.53+.12*wave(t),.42], extinction=v.extinction??.34;
    const uniforms={slope,pitch,halfBlade};
    s.clear(f.gpu?'#111e32':'#ffe2a5');
    s.light({position:[-2,3,2],power:.92,fill:.42,rim:.08,shadows:false});
    dock(s);
    if(f.gpu) s.box([0,1.74,-2.21],[6,2.3,.04],unlit('#ffe2a5'));
    const last=floor((2.705+halfBlade)/pitch);
    for(let i=-last;i<=last;i++) {
      s.box([i*pitch,1.74,-2],[halfBlade*2,2.21,.04],'copper',undefined,.005);
    }
    s.box([0,.003,0],[5.8,.004,4.33],{color:'#485f71',shader:`
      vec3 p=world;
      ${aperture}
      if(sunlit) color+=vec3(.85,.61,.34);
    `,uniforms});
    s.gauge([1.42,.006,-.75],.6*wave(t));
    s.post(worldRay+`
      vec3 dir=normalize(ray);
      float enter=clamp((1.9-origin.z)/min(dir.z,-.0001),0.,path);
      float reach=min(path-enter,4.);
      float ds=reach/steps;
      float throughput=1., illumination=0.;
      float attenuation=exp(-extinction*ds);
      for(int i=0;i<64;i++) {
        if(float(i)>=steps) break;
        vec3 p=origin+dir*(enter+(float(i)+.5)*ds);
        ${aperture}
        if(sunlit && p.z>=-2.) illumination+=throughput*(1.-attenuation);
        throughput*=attenuation;
      }
      color=color*throughput+vec3(.11,.17,.25)*(1.-throughput)
            +vec3(1.92,1.39,.75)*illumination;
    `,{...camera,...uniforms,steps,extinction});
    const lit=([x,y,z])=>{
      const q=x+(z+2)*slope[0], h=y+(z+2)*slope[1];
      return abs(q-round(q/pitch)*pitch)>halfBlade && abs(q)<2.705 && h>.675 && h<2.805 && z>=-2;
    };
    if(v.steps!==undefined) {
      const stride=4/steps;
      const enter=max(0,(1.9-camera.origin[2])/min(camera.forward[2],-.0001));
      let sum=0;
      const values=Array.from({length:steps},(_,i)=>{
        const p=camera.origin.map((a,j)=>a+(enter+(i+.5)*stride)*camera.forward[j]);
        if(!lit(p)) return 0;
        sum+=exp(-i*extinction*stride)*(1-exp(-extinction*stride));
        return exp(-i*extinction*stride);
      });
      profile(f,'Centre ray • transmitted light at each step',values);
      return {samples:steps,metrics:[metric('Sample spacing',stride,'m',3),metric('Scattered fraction',100*sum,'%',2)],
        description:steps<12?'The beam breaks into bands as samples pass the blades.':'Closely spaced samples smooth the light between the blades.'};
    }
    const values=line(481,x=>+lit([x*4.8-2.4,1,-1.5]));
    const count=values.filter((a,i)=>a&&!values[i-1]).length;
    profile(f,'Lit gaps • 4.8 m across the bay',values);
    return {samples:steps,metrics:[metric('Lit intervals',count,'gaps',0),metric('Lit span',100*values.reduce((a,b)=>a+b)/values.length,'%',1)],
      description:count+' shafts cross the scan line half a metre inside the shutters.'};
  }
  experiment(1,'Volumetric light steps','How many samples keep a shaft smooth?',
    ['God rays','Light shafts','Volumetric lighting','Ray marching'],'Sweep sunlight across the gauge and compare bands.',
    'March the visible part of each ray through 4 m of mist. Test the shutter at every midpoint. More steps cost more shadow tests.',
    'One scattering event per sample. The readout uses an unobstructed 4 m centre ray through mist.',
    [control('steps','Ray steps',2,64,1),control('extinction','Extinction',.1,.8,.02,'/m')],
    [['Coarse',4,.34],['Fine',40,.34]],shafts);

  function mist(f) {
    const {s,v,t,metric}=f, height=v.falloff!==undefined;
    const camera=lens(f,[1.6,1.4,4.65],[0,1.08,-.9]);
    const k=v.falloff??0, sigma=v.extinction;
    s.clear('#98b7ca');
    if(height) dock(s);
    else s.coast({house:false,basalt:false,water:false});
    if(height) s.box([0,.98,-2],[5.5,.62,.16],'slate');
    const far=[-1.3,0,-(v.range??1.7)+.16*wave(t)];
    s.box([0,-.23,-4],[6,.4,5],'slate');
    for(const [x,,z] of [far,[.6,0,-.9],[1.75,0,1]]) {
      s.rod([x,2.12,z],[x,2.23,z],.19,'brass',20);
      for(let i=0;i<5;i++) {
        const y=i*.4;
        s.rod([x,y,z],[x,.22+y,z],.16,'slate',20);
        s.rod([x,.22+y,z],[x,.4+y,z],.165,'chalk',20);
      }
      s.rod([x,2,z],[x,2.12,z],.16,'slate',20);
    }
    s.post(worldRay+`
      float dy=ray.y*z*k;
      float density=sigma*exp(-k*origin.y);
      float tau=density*path*(abs(dy)<.0001?1.:(1.-exp(-dy))/dy);
      color=mix(vec3(.68,.8,.88),color,exp(-tau));
    `,{...camera,k,sigma});
    const transmission=y=>{
      const p=[far[0],y,far[2]], delta=sub(p,camera.origin), d=k*delta[1];
      return exp(-sigma*hypot(...delta)*exp(-k*camera.origin[1])*(abs(d)<.0001?1:(1-exp(-d))/d));
    };
    if(height) {
      const top=transmission(2),bottom=transmission(.2);
      profile(f,'Far post • contrast retained from foot to cap',line(90,x=>transmission(.2+x*1.8)));
      return {metrics:[metric('Top − bottom',100*(top-bottom),'pp'),metric('Foot contrast',100*bottom,'%')],
        description:'Mist dims the bottom stripe. The top retains '+round(100*top)+'% of its contrast.'};
    }
    const range=hypot(...sub([far[0],1,far[2]],camera.origin));
    profile(f,'Transmission • camera to far post',line(120,x=>exp(-sigma*range*x)));
    return {metrics:[metric('Far transmission',100*transmission(1),'%'),metric('Half-distance',Math.log(2)/sigma,'m')],
      description:'At '+range.toFixed(1)+' m the far post retains '+round(100*transmission(1))+'% of its contrast.'};
  }
  const fog=control('extinction','Ground extinction',.02,1,.02,'/m');
  experiment(2,'Fog extinction','When does the far post disappear?',['Fog','Volumetric lighting'],
    'Compare the striped posts along a receding pier.','The fraction of contrast left falls exponentially with distance. Denser air shortens the readable range.',
    'Homogeneous fog. Distance is measured to the far post axis 1 m above the deck.',
    [fog,control('range','Far post setback',1.5,6,.25,'m')],[['Clear',.04,4],['Sea fog',.38,4]],mist);
  experiment(3,'Height fog','Can the cap stay readable above the mist?',['Height fog','Volumetric lighting'],
    'Compare the top and bottom stripes against the sill.','Integrate exponential density along each visible ray. Steeper falloff clears the air above the deck.',
    'Contrast retention at 2 and 0.2 m on the far post axis. The difference is in percentage points.',
    [control('falloff','Height falloff',0,4,.1,'/m'),fog],[['Uniform',0,.54],['Low mist',2,.54]],mist);

  experiment(4,'Scattering direction','What tightens the halo around the sun?',['Anisotropy','Volumetric lighting'],
    'Track the bright core across the open bay.','A Henyey–Greenstein phase function directs light toward the viewer. Higher anisotropy narrows its forward peak.',
    'Single scattering with peak normalized to one. Width spans the two half-maximum directions before depth attenuation.',
    [control('g','Anisotropy',.3,.95,.05),control('extinction','Extinction',.02,.5,.02,'/m')],
    [['Wide',.5,.24],['Narrow',.9,.24]],f=>{
      const {s,v:{g,extinction},t,metric}=f;
      const camera=lens(f,[1,1.5,3.8],[0,1.4,-1.2]);
      const sun=unit([-.2+.25*wave(t),.042,-1]);
      dock(s);
      s.clear('#243b53');
      s.gauge([1.37,0,-.42],wave(t));
      s.post(worldRay+`
        float mu=clamp(dot(normalize(ray),sun),-1.,1.);
        float phase=pow((1.-g)*(1.-g)/(1.+g*g-2.*g*mu),1.5);
        float opacity=1.-exp(-path*extinction);
        color=mix(color,vec3(.10,.16,.26)+phase*vec3(1.,.75,.38),opacity);
        if(mu>.99991 && z>12.) color=vec3(1.,1.,.9);
      `,{...camera,sun,g,extinction});
      const half=Math.acos(1-(2**(2/3)-1)*(1-g)**2/(2*g));
      const phase=a=>((1-g)**2/(1+g*g-2*g*cos(a)))**1.5;
      const scatter=a=>phase(a)*(1-exp(-6*extinction));
      profile(f,'Scatter at 6 m • −90° to +90°',line(201,x=>scatter((x-.5)*PI)),.5+half/PI);
      return {metrics:[metric('Peak width',360*half/PI,'°'),metric('10° scatter at 6 m',100*scatter(PI/18),'%')],
        description:'At '+round(half*180/PI)+'° from the sun, forward scattering falls to half its peak.'};
    });
  experiment(5,'Slatted light','Which opening separates the shafts?',['Light shafts','Volumetric lighting','Occlusion'],
    'Watch the bright intervals cross the rear of the bay.','Periodic blades block sunlight at each sample. A wider pitch separates fewer beams.',
    'Thin blades and directional light. Count runs at 1 cm spacing, 1 m above the floor.',
    [control('pitch','Slat pitch',.2,1,.05,'m'),control('open','Open fraction',10,85,5,'%')],
    [['Close',.3,35],['Spaced',.8,35]],shafts);

  // Four mutually visible surfaces of a convex, open bay. Each patch is a
  // 25 cm square. Form factors include both cosines and projected solid angle.
  function buildBay() {
    const faces=[
      {width:12,n:[0,1,0],point:(u,v)=>[u-1.5,0,v-1]},
      {width:12,n:[0,0,1],point:(u,v)=>[u-1.5,v,-1]},
      {width:8,n:[1,0,0],point:(u,v)=>[-1.5,v,u-1]},
      {width:8,n:[-1,0,0],point:(u,v)=>[1.5,v,u-1]}
    ];
    const patches=[];
    for(const face of faces) {
      face.start=patches.length;
      for(let j=0;j<8;j++) for(let i=0;i<face.width;i++)
        patches.push({p:face.point((i+.5)/4,(j+.5)/4),normal:face.n,face});
    }
    const factors=patches.map(({p,normal})=>Float32Array.from(patches,other=>{
      const d=sub(other.p,p), r2=dot(d,d);
      return r2?max(0,dot(d,normal))*max(0,-dot(d,other.normal))/(16*PI*r2*r2):0;
    }));
    return {faces,patches,factors};
  }
  function exchange({faces,patches,factors},t,red,bounces,windowSize) {
    const n=patches.length, direct=new Float32Array(n);
    const tint=patches.map(({p:[,y,z],face},i)=>{
      // A shutter admits direct light only on the painted left wall.
      if(face!==faces[2]) return [.82,.82,.82];
      const d=hypot(y-1.12,z-.36*wave(t))/windowSize;
      direct[i]=clamp(4-4*d)*1.6;
      return [red,.16,.09];
    });
    const irradiance=new Float32Array(n*3);
    let flux=new Float32Array(n*3);
    for(let i=0;i<n;i++) for(let c=0;c<3;c++) {
      irradiance[i*3+c]=direct[i];
      flux[i*3+c]=direct[i]*tint[i][c];
    }
    for(let pass=0;pass<bounces;pass++) {
      const reflected=new Float32Array(n*3);
      for(let i=0;i<n;i++) {
        const row=factors[i];
        let r=0,g=0,b=0;
        for(let j=0;j<n;j++) {
          const a=row[j];
          if(!a) continue;
          r+=a*flux[3*j]; g+=a*flux[3*j+1]; b+=a*flux[3*j+2];
        }
        const incoming=[r,g,b];
        for(let c=0;c<3;c++) {
          irradiance[3*i+c]+=incoming[c];
          reflected[3*i+c]=incoming[c]*tint[i][c];
        }
      }
      flux=reflected;
    }
    return {direct,irradiance,tint};
  }
  function bay(f) {
    const {s,v,t,metric,state}=f;
    const model=state.bay??=buildBay();
    const {faces}=model;
    const {direct,irradiance,tint}=exchange(model,t,v.red??.86,v.bounces??3,v.windowSize);
    s.camera({eye:[.88,1.95,4.2],target:[0,.79,-.1]});
    s.clear(dark);
    s.light({position:[1,1.5,2],power:.96,fill:0,rim:0});
    const lightmaps=[
      'vec2(world.x/3.+.5,world.z/2.+.5)',
      'vec2(world.x/3.+.5,world.y/2.)',
      'vec2(world.z/2.+.5,world.y/2.)'
    ];
    // Convert linear patch radiance to the fixed display curve once per texel.
    for(const [j,{start,width}] of faces.entries()) {
      const pixels=new Uint8Array(width*8*4);
      for(let k=0;k<width*8;k++) {
        const i=k+start;
        for(let c=0;c<3;c++) {
          const e=irradiance[3*i+c]*tint[i][c];
          pixels[k*4+c]=round(255*sqrt(e/(e+.27)));
        }
        pixels[k*4+3]=255;
      }
      const mat={shader:`
        vec2 st=${lightmaps[min(2,j)]};
        vec2 edge=abs(fract(st*vec2(cols,8.))-.5);
        color=texture(mapRGB,st).rgb*(1.-.24*smoothstep(.45,.5,max(edge.x,edge.y)));
      `,uniforms:{mapRGB:s.texture(width,8,pixels),cols:width}};
      const centers=[[0,-.045,0],[0,1,-1.045],[-1.545,1,0],[1.545,1,0]];
      const sizes=[[3,.09,2],[3,2,.09],[.09,2,2],[.09,2,2]];
      if(f.gpu) s.box(centers[j],sizes[j],mat,undefined,0);
      else for(let k=0;k<width*8;k++) {
        const {p,normal}=model.patches[start+k];
        const rgb=[0,1,2].map(i=>pixels[4*k+i]/255);
        s.box(p,normal.map(a=>a?.002:.245),unlit(rgb),undefined,0);
      }
    }
    s.box([0,-.08,1.04],[3.16,.16,.08],'copper');
    for(const x of [-1.54,1.54]) {
      s.box([x,1,1.04],[.1,2,.08],'slate');
      for(const y of [.12,1.87]) s.box([x,y,1.04],[.12,.06,.1],'brass');
    }
    s.scaleBar([-.5,.02,.84],[.5,.02,.84],'1 m');
    const luma=i=>.2126*irradiance[3*i]+.7152*irradiance[3*i+1]+.0722*irradiance[3*i+2];
    const row=Array.from({length:12},(_,i)=>luma(i+48));
    const tile=49, ratio=luma(tile)/max(...direct);
    const redExcess=irradiance[tile*3]-(irradiance[tile*3+1]+irradiance[tile*3+2])/2;
    profile(f,'Indirect light • floor row 5, test tile 2',row.map(a=>a*4),1/11);
    const bounce=metric('Indirect / peak direct',ratio*100,'%',2);
    const bleed=metric('Red excess',redExcess,'rel.',3);
    return {metrics:v.red!==undefined?[bleed,bounce]:[bounce,bleed],
      description:'The shaded floor tile receives '+(ratio*100).toFixed(1)+'% of peak wall illuminance via reflection.'};
  }
  const windowSize=control('windowSize','Light patch radius',.35,1,.05,'m');
  experiment(6,'Diffuse bounces','How does a shaded bay fill with light?',['Global illumination','Radiosity'],
    'Compare the floor beneath the moving patch of light.','At each bounce, all 320 tiles send their reflected energy to the other surfaces. Each pass costs another exchange.',
    'Diffuse centre-to-centre form factors in an open bay. Compare floor tile 2 in row 5 with the brightest direct patch.',
    [control('bounces','Bounces',0,5,1),windowSize],[['Direct only',0,.85],['Three bounces',3,.85]],bay);
  experiment(7,'Wall color bleed','How far does red light spill onto white tile?',['Albedo','Color bleeding','Global illumination'],
    'Follow the reflection from the painted wall to the floor.','Only the red reflectance changes. Three diffuse bounces carry the tint onto the unpainted floor.',
    'Red excess is R minus the mean of G and B in linear relative irradiance on tile 2, row 5. No specular transport.',
    [control('red','Wall red albedo',.05,.95,.05),windowSize],[['Muted',.15,.85],['Vivid',.9,.85]],bay);

  experiment(8,'Probe seams','When does the gauge jump in brightness?',['Light probes','Indirect lighting'],
    'Roll the gauge through the pool of light.','The moving carriage takes the value of the closest light probe. Wider spacing saves samples but creates larger jumps.',
    'A one-dimensional probe rail with no interpolation. Peak jump is measured over the full pass in linear light.',
    [control('pitch','Probe spacing',.1,1,.1,'m'),control('spread','Pool width σ',.25,1,.05,'m')],
    [['Dense',.1,.55],['Sparse',.9,.55]],f=>{
      const {s,v:{pitch,spread},t,metric}=f;
      const level=x=>.075+.92*exp(-.5*(x/spread)**2);
      const sample=x=>level(round(x/pitch)*pitch);
      const x=wave(t)*1.8, k=sample(x);
      s.camera({eye:[.55,1.48,4.28],target:[0,.8,0]});
      s.light({position:[0,2.3,1.65],power:1.55*k,rim:0,fill:0});
      s.clear(dark);
      s.box([0,.02,0],[5.4,.14,1.2],unlit('#344b58'));
      for(const z of [-.3,.3]) s.rod([-2.6,.125,z],[2.6,.125,z],.044,unlit('#9a7458'));
      s.box([0,1.18,-.6],[5.4,2.22,.07],{shader:`
        float dx=world.x/spread;
        color=vec3(.08,.14,.2)+vec3(.7,.53,.26)*exp(-.5*dx*dx);
      `,uniforms:{spread}});
      const count=floor(2.5/pitch);
      for(let i=-count;i<=count;i++) {
        const p=i*pitch, value=level(p);
        s.sphere([p,.2,.47],.043,unlit([value,value*.86,value*.64]));
      }
      s.box([x,.205,0],[.91,.11,.77],'copper');
      s.gauge([x,.26,0],wave(t));
      s.box([x,.27,.32],[.52,.13,.05],unlit([k,k,k]));
      const values=line(361,u=>sample(3.6*u-1.8));
      const peak=max(...values.map((a,i)=>abs(a-(values[i-1]??a))));
      profile(f,'Probe light • carriage position',values,.5+x/3.6);
      return {metrics:[metric('Peak jump',100*peak,'pp'),metric('Carriage level',100*k,'%')],
        description:'The gray plate reads '+round(k*100)+'% at the nearest probe, '+(round(x/pitch)*pitch).toFixed(1)+' m from centre.'};
    },['Left stop','Approach','Right stop'],1.25);

  // A vertical blade casts onto a level receiver. Orthographic rays travel
  // along local +X at a slope in metres per metre of vertical drop.
  function shadow(f) {
    const {s,v,t,metric}=f;
    const angle=(v.yaw??20)*PI/180, a=cos(angle), b=sin(angle);
    const height=v.height??1.1, slope=(v.slope??1.28)+.18*wave(t);
    const bias=v.bias??0, radius=v.radius??0, texel=v.resolution?4/v.resolution:0;
    const ground=(x,z)=>[a*x+b*z,.003,-b*x+a*z];
    s.camera({eye:[3.2,3.6,3.25],target:[0,.12,0]});
    s.clear('#172636');
    s.light({position:[-a*4*slope,4,b*4*slope],power:1,fill:0,rim:0});
    s.box([0,-.09,0],[4.1,.15,3.5],'copper');
    s.group([0,0,0],[0,angle,0],()=>{
      s.box([-.74,height/2,0],[.08,height,1.66],unlit('slate'),undefined,0);
      for(const z of [-.77,.77]) {
        s.box([-.695,.56*height,z],[.013,.85*height,.038],unlit('copper'));
        for(const y of [.16,.92]) s.rod([-.7,height*y,z],[-.68,height*y,z],.032,unlit('brass'));
      }
      s.box([-.74,height-.028,0],[.083,.05,1.66],'brass');
    });
    // For the resolution test, rasterize one height field in sheared light
    // space. Texel centres hold caster height; the shader uses nearest lookup.
    let depth;
    if(texel) {
      const n=v.resolution;
      depth=new Uint8Array(n*n*4);
      for(let j=0;j<n;j++) for(let i=0;i<n;i++) {
        const x=(i+.5)*texel-2, z=(j+.5)*texel-2;
        const y=(a*x-b*z+.7)/slope;
        if(y>0 && y<=height && abs(b*x+a*z)<.83) depth[(j*n+i)*4]=max(1,round(255*y/height));
      }
    }
    const uniforms={axis:[a,-b],height,slope,bias,radius};
    if(texel) uniforms.occluder=s.texture(v.resolution,v.resolution,depth);
    const shader=texel?`
      ivec2 cell=ivec2((world.xz*.25+.5)*vec2(textureSize(occluder,0)));
      float blocked=texelFetch(occluder,cell,0).r>0.?1.:0.;
    `:`
      float dx=dot(world.xz,axis)+.7;
      float y=dx/slope;
      float blocked=0.;
      if(abs(dot(world.xz,vec2(-axis.y,axis.x)))<.83 && y>bias) {
        // Integrate the uniform line emitter over the visible blade edge.
        if(radius>0.) blocked=clamp(.5+(height*slope-dx)/(height*radius),0.,1.);
        else if(y<=height) blocked=1.;
      }
    `;
    s.box([0,-.01,0],[4,.02,3.4],{uniforms,shader:shader+`
      color=mix(vec3(.92,.83,.65),vec3(.115,.19,.27),blocked);
    `},undefined,0);
    const edge=height*slope, width=height*radius;
    const sample=(d,z)=>{
      const p=ground(d-.7,z);
      if(texel) {
        return +!depth[4*(floor((p[2]+2)/texel)*v.resolution+floor((p[0]+2)/texel))];
      }
      if(d<=bias*slope||abs(z)>.83) return 1;
      return width?clamp(.5+(d-edge)/width):+(d>edge);
    };
    if(!f.gpu) floorPlan(f,(x,z)=>{
      const dx=a*x-b*z+.7, dz=b*x+a*z;
      if(dx<0&&dx>-.08&&abs(dz)<.83) return -1;
      return sample(dx,dz);
    });
    const section=line(321,u=>sample(u*2.5,0));
    if(f.gpu) s.scaleBar(ground(-.55,1),ground(.45,1),'1 m');
    if(texel) {
      // Use the bisector of the allowed 5?45? yaw range on both sides.
      // Split the radial error between the middle and extreme blade angles.
      const mid=25*PI/180, distance=2*(edge-.7)/(1+cos(20*PI/180));
      const [x,y]=s.project([distance*cos(mid),0,-distance*sin(mid)]);
      if(f.gpu) s.inset(round(x)-14,round(y)-11,28,22);
      if(!f.gpu) profile(f,'Light-map cells • receiver centre line',section);
      const start=s.project(ground(edge-.7,-.01));
      const end=s.project([ground(edge-.7,-.01)[0]+texel,.003,ground(edge-.7,-.01)[2]]);
      return {metrics:[metric('Projected texel',texel*100,'cm',2),metric('Screen span',hypot(...sub(start,end).slice(0,2)),'px',2)],
        description:'One shadow cell covers '+(texel*100).toFixed(2)+' cm on the receiver. Look for steps along the diagonal.'};
    }
    profile(f,'Receiver light • from blade to far edge',section,edge/2.5);
    if(v.bias!==undefined) {
      const gap=bias*slope;
      return {metrics:[metric('Contact gap',gap*100,'cm',2),metric('Shadow length',100*(edge-gap),'cm',1)],
        description:'The height comparison rejects the first '+(gap*100).toFixed(1)+' cm of shadow.'};
    }
    return {metrics:[metric('10–90% edge',.8*width*100,'cm',1),metric('Full shadow',100*(edge-width/2),'cm',1)],
      description:'The penumbra spans '+round(width*100)+' cm from full shade to direct light.'};
  }
  experiment(9,'Soft shadow edge','How wide is the penumbra?',['Area light','Soft shadows','Penumbra'],
    'Watch the far edge as the sun moves across a vertical blade.','A line emitter 2 m above the blade casts a fan of parallel directions. A taller blade spreads the fan farther.',
    'Uniform line source with a fixed angular extent. Edge width spans 10% to 90% direct light on the centre line.',
    [control('radius','Source radius',0,.8,.02,'m'),control('height','Blade height',.6,1.3,.05,'m')],
    [['Pin light',.02,1.1],['Wide light',.66,1.1]],shadow);
  experiment(10,'Shadow bias','When does a shadow lose contact?',['Shadow bias','Peter panning'],
    'Check the bright strip at the foot of the blade.','A height bias discards near-coplanar occluders. A grazing angle stretches this error across the deck.',
    'Analytic height comparison at the front face. No filtering, added contact darkening or self-shadow noise.',
    [control('bias','Height bias',0,.25,.005,'m'),control('slope','Ray slope',.65,1.65,.05,'m/m')],
    [['Grounded',0,1.25],['Detached',.18,1.25]],shadow);
  experiment(11,'Shadow resolution','Why does the shadow stair-step?',['Shadow map','Aliasing'],
    'Inspect the diagonal edge while the ray angle changes.','A square light map records caster height. Increasing its width sharpens the edge but squares the storage cost.',
    'Fixed 4 m orthographic footprint on level ground. Nearest comparison with no blur. Screen span uses the projected X axis.',
    [control('resolution','Map side',16,512,16,'texels'),control('yaw','Blade yaw',5,45,5,'°')],
    [['Blocky',32,30],['Fine',256,30]],shadow);

  // In diagram mode, replace intersecting receiver geometry with a plan view.
  function floorPlan(f,sample) {
    f.paint(c=>{
      const size=floor(f.h*.66),w=round(size*1.55),image=c.createImageData(w,size);
      for(let j=0;j<size;j++) for(let i=0;i<w;i++) {
        const value=sample(4*(i+.5)/w-2,2.6*(j+.5)/size-1.3);
        const k=4*(j*w+i);
        image.data[k]=value<0?69:30+200*value;
        image.data[k+1]=value<0?160:49+161*value;
        image.data[k+2]=value<0?147:72+95*value;
        image.data[k+3]=255;
      }
      c.fillStyle=dark; c.fillRect(0,0,f.w,f.h);
      c.putImageData(image,round((f.w-w)/2),21);
    });
  }
  // Cosine-weighted hemisphere samples, traced against two perpendicular
  // walls. Every hit on either plane before the radius counts exactly once.
  function occlusion(radius) {
    const size=128, distances=new Uint8Array(size*size*4);
    const count=64, scale=size/2.4;
    for(let i=0;i<count;i++) {
      const r=radius*sqrt((i+.5)/count), phi=i*2.39996323;
      const x=-r*cos(phi)*scale,z=-r*sin(phi)*scale;
      for(let j=0;j<size;j++) for(let k=0;k<(j+.5<z?size:x-.5);k++) {
        distances[4*(j*size+k)]+=3;
      }
    }
    return {size,distances};
  }
  experiment(12,'Occlusion radius','How far does a dark crease spread?',['Ambient occlusion','Contact shadows'],
    'Compare the shaded strips along both walls.','Trace 64 cosine-weighted sky rays per floor sample. A larger search radius lets farther walls block more sky.',
    'Two 1.3 m walls, treated as continuous past the deck ends. Count darkening above 10% of open sky on a 128² grid.',
    [control('radius','Search radius',.05,1.2,.05,'m'),control('strength','Occlusion strength',.3,1.5,.1,'×')],
    [['Tight',.15,1.2],['Broad',1,1.2]],f=>{
      const {s,state,v:{radius,strength},metric,t}=f;
      const {size,distances}=state.ao??=occlusion(radius);
      s.camera({eye:[2.5,2.85,3.1],target:[0,.37,0]});
      s.clear(dark);
      s.light({position:[1+wave(t),2,1],power:.8,fill:0,rim:0});
      const shader=`
        float hits=texture(field,world.xz/2.4+.5).r*255./192.;
        color=vec3(.85,.88,.84)*(1.-hits*strength);
      `;
      s.box([0,-.075,0],[2.4,.15,2.4],{shader,uniforms:{field:s.texture(size,size,distances),strength}},undefined,0);
      for(let i=0;i<2;i++) s.group([0,0,0],[0,i*PI/2,0],()=>{
        s.box([0,.65,-1.27],[2.47,1.3,.14],'#64878f');
        s.box([0,1.3,-1.27],[2.49,.045,.16],'brass');
        for(let j=-5;j<6;j++) s.box([j*.2,1.2,-1.19],[.014,j%5?.04:.095,.016],'canvas');
      });
      let area=0,total=0;
      for(let i=0;i<distances.length;i+=4) {
        const shade=clamp(distances[i]*strength/192);
        area+=+(shade>.1); total+=shade;
      }
      area*=2.4**2/(size*size);
      if(f.gpu) s.scaleBar([-.95,.01,.6],[.05,.01,.6],'1 m');
      else floorPlan(f,(x,z)=>{
        if(abs(x)>=1.2||abs(z)>=1.2) return -1;
        const i=floor((x+1.2)/2.4*size),j=floor((z+1.2)/2.4*size);
        return 1-clamp(distances[(j*size+i)*4]*strength/192);
      });
      profile(f,'Sky blocked • from left wall across floor',line(size,(_,i)=>distances[(size*64+i)*4]*strength/192));
      return {samples:64,metrics:[metric('Affected area',area,'m²'),metric('Mean darkening',100*total/(size*size),'%')],
        description:area.toFixed(2)+' square metres of floor lose more than a tenth of the open sky contribution.'};
    });

  function lamp(s,x,y,z) {
    s.rod([x,y,z],[x,y+.055,z],.132,unlit('#fff1b0'),24);
    s.rod([x,y+.055,z],[x,y+.17,z],.159,'copper',24);
    s.rod([x,y+.06,z],[x,y+.094,z],.163,'brass',24);
    s.rod([x,y+.17,z],[x,y+.23,z],.107,'slate',24);
    s.rod([x,y+.23,z],[x,y+.23,-1.44],.035,'brass');
    s.rod([x,0,-1.44],[x,y+.23,-1.44],.052,'copper');
  }
  experiment(13,'Spotlight footprint','How much deck fits in the cone?',['Spotlight','Light falloff'],
    'Read the diameter of the moving pool on the gridded deck.','The cone intersects a horizontal plane. A higher lamp broadens coverage at the same angle.',
    'Full opening angle with a hard cutoff and fixed brightness at the centre. Area is measured on the receiver.',
    [control('cone','Full cone',15,65,1,'°'),control('height','Lamp height',.8,2.2,.1,'m')],
    [['Focused',22,1.8],['Flood',62,1.8]],f=>{
      const {s,t,v:{cone,height},metric}=f;
      const x=wave(t)*.55,radius=height*tan(cone*PI/360);
      s.camera({eye:[1.45,3.4,4],target:[0,.64,0]});
      s.clear(dark);
      lamp(s,x,height,0);
      s.box([0,-.08,0],[4.2,.16,3.2],{...unlit('slate'),shader:`
        float r=length(world.xz-vec2(centre,0.));
        float light=step(r,radius)*pow(height/length(vec2(height,r)),3.);
        float line=max(abs(fract(world.x*4.)-.5),abs(fract(world.z*4.)-.5));
        color=(vec3(.11,.18,.24)+light*vec3(.86,.65,.32))*(1.-.24*smoothstep(.46,.5,line));
      `,uniforms:{centre:x,height,radius}},undefined,0);
      s.scaleBar([-.5,0,1.25],[.5,0,1.25],'1 m');
      (f.gpu?f.annotate:f.paint)(c=>{
        const left=s.project([x-radius,0,0]),right=s.project([x+radius,0,0]);
        stroke(c,[left,s.project([x,height,0]),right,left],warm);
        stroke(c,line(64,u=>s.project([x+radius*cos(2*PI*u),0,radius*sin(2*PI*u)])),cool);
      });
      return {metrics:[metric('Pool diameter',radius*2,'m'),metric('Lit area',PI*radius*radius,'m²')],
        description:'The cone spans '+(radius*8).toFixed(1)+' quarter-metre squares at its widest point.'};
    });
  experiment(14,'Light distance','Can two cards share one lamp evenly?',['Inverse square law','Irradiance'],
    'Compare the centres of the two ceramic targets.','For a point light above the left card, irradiance falls with distance squared and the cosine of incidence.',
    'Unit intensity point source and fixed display curve. Samples use the card centres, with no ambient light or interreflection.',
    [control('height','Light distance',.45,2.7,.05,'m'),control('separation','Card spacing',.95,2,.05,'m')],
    [['Close',.7,1.5],['High',2.3,1.5]],f=>{
      const {s,v:{height,separation},t,metric}=f;
      const z=.32*wave(t), x=-separation/2;
      s.camera({eye:[1.64,3.72,4.56],target:[0,1.18,0]});
      s.clear(dark);
      lamp(s,x,height,z);
      s.box([0,-.16,0],[3.85,.14,3.2],'slate');
      for(const centre of [x,-x]) {
        s.box([centre,-.065,0],[.93,.08,1.28],'brass');
        s.box([centre,-.019,0],[.85,.038,1.19],{shader:`
          float d=length(emitter-world);
          float e=max(0.,dot(normal,emitter-world))/(d*d*d);
          color=vec3(1.,.96,.84)*sqrt(e/(.44+e));
        `,uniforms:{emitter:[x,height,z]}});
      }
      const irradiance=r=>height/hypot(r,height,z)**3;
      const near=irradiance(0),far=irradiance(separation);
      if(f.gpu) s.scaleBar([-.5,0,.87],[.5,0,.87],'1 m');
      else floorPlan(f,(u,w)=>{
        if(abs(abs(u)+x)>.425||abs(w)>.595) return 0;
        const e=height/hypot(u-x,height,w-z)**3;
        return sqrt(e/(.44+e));
      });
      profile(f,'Relative irradiance • left to right centre',line(100,u=>irradiance(u*separation)/near));
      return {metrics:[metric('Near / far',near/far,'×'),metric('Far irradiance',far,'rel.',3)],
        description:'The near card receives '+(near/far).toFixed(2)+' times as much light at its centre.'};
    });

  // The final pair deliberately uses planar signals. Plot points are exposed
  // to the host separately from the two diagnostic readings.
  experiment(15,'Doorway adaptation','How long before the marks become legible?',['Exposure','Auto exposure'],
    'Step through the doorway at 1 s and watch the gray ladder return.','The input falls by four stops at 1 s. After a delay, exposure closes a fixed fraction of the remaining stop error per second.',
    'A calibrated planar chart. Settling time runs from the step to 95% recovery of the four-stop error. Starting exposure is identical.',
    [control('tau','Time constant',.1,1.4,.05,'s'),control('delay','Response delay',0,.7,.05,'s')],
    [['Rapid',.15,.1],['Slow',1.15,.1]],f=>{
      const {w,h,t,v:{tau,delay},metric}=f;
      const error=time=>time<1?0:4*exp(-max(0,time-1-delay)/tau);
      const stops=error(t), recovery=delay+tau*Math.log(20);
      const scale=2**(-stops);
      const values=line(121,x=>2**(-error(x*6)));
      f.paint(c=>{
        c.fillStyle=dark; c.fillRect(0,0,w,h);
        c.fillStyle='#090e1b'; c.fillRect(.105*w,.1*h,.79*w,.57*h);
        for(let i=0;i<9;i++) {
          const luma=sqrt(scale*2**((i-8)/2));
          c.fillStyle='rgb('+[255,245,222].map(a=>round(a*luma)).join(',')+')';
          c.fillRect(w*(.13+.083*i),.17*h,.076*w,.43*h);
        }
        c.fillStyle='#f7f5ff'; c.font='12px sans-serif'; c.textAlign='center';
        c.fillText(t<1?'Outside  •  reference':'Inside  •  −4 stops',w/2,h*.095);
      });
      profile(f,'White signal • 0 to 6 s',values,t/6);
      f.annotate(c=>{
        const x=40+(w-50)*(1+recovery)/6;
        stroke(c,[[x,h-8],[x,h-8-h*.145]],'#fff',2);
      });
      return {metrics:[metric('Settling time',recovery,'s'),metric('Exposure error',stops,'EV')],
        description:t<1?'The chart is still outside.':'The brightest mark retains '+round(scale*100)+'% of its reference luminance.',
        series:values};
    },['Outside','Inside','Recovery'],1.75);

  // The convolution of a rectangular mark with a separable Gaussian is
  // the product of two one-dimensional sums. The prefix table keeps work
  // independent of blur radius, including on the CPU-only path.
  function gaussian(sigma) {
    const r=Math.ceil(3*sigma), sums=new Float64Array(2*r+2);
    for(let i=-r;i<=r;i++) sums[i+r+1]=sums[i+r]+exp(-.5*(i/sigma)**2);
    const total=sums[2*r+1];
    const cdf=i=>sums[max(0,min(2*r+1,i+r))]/total;
    return (n,a,b)=>Float32Array.from({length:n},(_,i)=>cdf(b-i)-cdf(a-i));
  }
  experiment(16,'Bloom threshold','Which luminous marks acquire halos?',['Bloom','Threshold'],
    'Watch the chart as all five marks brighten together.','Subtract the threshold in linear light, blur the excess with a Gaussian and add it back. A lower threshold can hide dark gaps.',
    'Count background pixels receiving at least 0.025 extra linear light before the fixed display curve. Kernel support is three standard deviations.',
    [control('threshold','Threshold',0,2.5,.05,'rel.'),control('sigma','Blur σ',2,18,1,'px')],
    [['Selective',1.8,10],['Broad',.35,10]],f=>{
      const {w,h,t,v:{threshold,sigma},metric}=f;
      const blur=gaussian(sigma), source=new Float32Array(w*h), glow=new Float32Array(w*h);
      const y0=round(h*.29),y1=round(h*.65), vertical=blur(h,y0,y1);
      const levels=[.35,.65,1,1.55,2.4].map(v=>v*(1+.28*wave(t)));
      levels.forEach((value,i)=>{
        const x0=round(w*(.13+.175*i)),x1=round(w*(.17+.175*i)),horizontal=blur(w,x0,x1);
        for(let y=0;y<h;y++) {
          if(y>=y0&&y<y1) source.fill(value,w*y+x0,w*y+x1);
          const row=.85*vertical[y]*max(0,value-threshold);
          if(!row) continue;
          for(let x=0;x<w;x++) glow[y*w+x]+=horizontal[x]*row;
        }
      });
      let halo=0, peak=0;
      for(let i=0;i<glow.length;i++) if(!source[i]) {
        halo+=+(glow[i]>=.025); peak=max(peak,glow[i]);
      }
      f.paint(c=>{
        const image=c.createImageData(w,h),pixels=image.data;
        for(let i=0;i<source.length;i++) {
          const l=source[i]+glow[i];
          pixels[i*4]=14+241*sqrt(l/(l+.32));
          pixels[i*4+1]=22+233*sqrt(l/(l+.7));
          pixels[i*4+2]=36+219*sqrt(l/(l+1.6));
          pixels[i*4+3]=255;
        }
        c.putImageData(image,0,0);
      });
      const series=Array.from(glow.subarray(w*floor(h*.5),w*(floor(h*.5)+1)));
      f.annotate(c=>{
        c.font='12px sans-serif'; c.textAlign='center'; c.fillStyle='#fff';
        levels.forEach((v,i)=>c.fillText(v.toFixed(2),w*(.15+.175*i),h*.19));
        stroke(c,series.map((v,i)=>[i,h*.94-min(1,v)*h*.2]),warm);
      });
      return {metrics:[metric('Halo pixels',halo,'px',0,'measured'),metric('Peak off-mark glow',peak,'rel.',3,'measured')],
        description:levels.filter(v=>v>threshold).length+' of five marks exceed the threshold and feed the blur.',series};
    },['Dim','Reference','Bright']);
})();
