// Wet calibration bench. World dimensions are metres. Each material field is
// sampled once for the instrument, its readings and the unwrapped CPU diagram.
(() => {
  'use strict';
  const {PI,abs,cos,sin,exp,sqrt,hypot,min,max,round,floor,atan,asin,tan}=Math;
  const rad=PI/180, clamp=x=>max(0,min(1,x)), fract=x=>x-floor(x);
  const unit=([x,y,z])=>{const d=hypot(x,y,z)||1;return [x/d,y/d,z/d];};
  const cross=([a,b,c],[x,y,z])=>[b*z-c*y,c*x-a*z,a*y-b*x];
  const diff=(p,q)=>p.map((x,i)=>x-q[i]);
  const mix=(a,b,k)=>a.map((x,i)=>x+(b[i]-x)*k);
  const gauss=x=>exp(-.5*x*x);
  const wave=t=>sin((t-1.5)*PI/3);
  const unlit=color=>({color,unlit:true});
  const control=(key,label,min,max,step,unit='')=>({key,label,min,max,step,unit});
  function row(n,title,question,terms,prompt,input,mechanism,limits,controls,pair,frame) {
    const presets=pair.map(([name,a,b])=>({name,values:{[controls[0].key]:a,[controls[1].key]:b}}));
    window.LabStage.register({
      id:'surface-'+String(n).padStart(2,'0'),pack:'surface',renderer:'G',revision:1,
      title,question,terms,prompt,input,mechanism,limits,controls,presets,
      duration:6,diagnosticTime:1.5,markers:[{t:0,label:'Near stop'},{t:1.5,label:'Center'},{t:3,label:'Far stop'}]
    },f=>frame(f,n));
  }

  // Sampling stays independent of presentation size.
  function field(w=192,h=112) {
    const data=new Uint8ClampedArray(w*h*4);
    return {w,h,data,texture:s=>s.texture(w,h,new Uint8Array(data.buffer)),
      sample(fn) {
        for(let j=0,k=0;j<h;j++) for(let i=0;i<w;i++,k+=4) {
          const c=fn((i+.5)/w,(j+.5)/h,i,j);
          data[k]=255*c[0];data[k+1]=255*c[1];data[k+2]=255*c[2];data[k+3]=255*(c[3]??1);
        }
      }
    };
  }
  function report(f,map,metrics,caption,series,description) {
    const {w,h}=f;
    if(!f.gpu) f.paint(c=>{
      const sheet=document.createElement('canvas');
      sheet.width=map.w;sheet.height=map.h;
      sheet.getContext('2d').putImageData(new ImageData(map.data,map.w,map.h),0,0);
      c.fillStyle='#142236';c.fillRect(0,0,w,h);
      c.translate(w*.13,h*.96);c.scale(1,-1);
      c.drawImage(sheet,0,0,w*.74,h*.83);
    });
    f.annotate(c=>{
      const width=w*.46,x=w-width-6,y=h-7;
      c.fillStyle='rgba(8,24,40,.91)';c.fillRect(x-5,y-45,width+10,51);
      c.fillStyle='white';c.font='11px sans-serif';c.fillText(caption,x,y-31,width);
      c.beginPath();
      series.forEach((a,i)=>c.lineTo(x+i*width/(series.length-1),y-25*clamp(a)));
      c.lineWidth=1.6;c.strokeStyle='#ffc372';c.stroke();
    });
    return {metrics,description:description+' '+metrics.map(m=>
      m.label+' '+(m.value===null?'unavailable':m.value.toFixed(m.precision)+' '+m.unit)).join(', ')+'.'};
  }

  function setup(f,eye,target,light) {
    const camera={eye,target,fov:38,...f.camera};
    f.s.camera(camera);
    f.s.clear('#182c40');
    f.s.light({position:light,power:.95,fill:.42,rim:.12,shadows:false});
    return camera;
  }

  // A submerged slate tray with a striped luminous fence. For each wet texel
  // reflect the eye ray across y=0 and intersect the fence's front plane.
  // Confirm its projected depth before accepting a sample from scene color.
  function reflections(f,n) {
    const {s,v,t,gpu,metric,w,h}=f;
    const cam=setup(f,[.24,1.32,3.5],[0,.24,0],[-1+wave(t),2,1]);
    const [ex,ey,ez]=cam.eye, offset=.12*wave(t), pitch=v.pitch??.42;
    const span=n===2?3.15:v.span??2.24, top=v.height??1.18;
    const base=[.052,.16,.21], map=field(256,96);
    if(gpu) {
      s.box([0,-.09,.2],[5.4,.18,2.4],unlit(base),undefined,0);
      for(const x of [-2.7,2.7]) s.box([x,-.05,.2],[.05,.16,2.45],'brass');
      s.box([0,-.11,1.41],[5.44,.18,.04],'copper');
      s.box([offset,(top+.05)/2,-1.04],[2*span,top-.05,.08],{
        shader:`float k=step(0.,sin(6.2831853*(world.x-shift)/period));
          color=mix(vec3(.07,.18,.23),vec3(1.,.78,.36),k);`,
        uniforms:{period:pitch,shift:offset}
      },undefined,0);
      for(const y of [.026,top+.025]) s.box([offset,y,-1.04],[2*span+.08,.046,.09],'brass');
      for(const x of [-span,span]) s.box([x+offset,top/2,-1.04],[.055,top,.11],'copper');
    }
    const depth=gpu?s.depth():null, rgba=gpu?s.pixels():null;
    let hits=0,energy=0,eligible=0,peak=0,low=1;
    const profile=new Float32Array(n===1?map.h:map.w);
    const blur=round((v.roughness??0)*16);
    map.sample((u,r,i,j)=>{
      const x=(u-.5)*5.4,z=1.4-2.4*r,k=(z+1)/(ez-z);
      const X=x+k*(x-ex),Y=k*ey;
      if(k<=0||abs(X-offset)>span||Y<.05||Y>top) return base;
      eligible++;
      const length=hypot(X-x,Y,z+1);
      if(length>(v.reach??8)) return base;
      const [px,py,d]=s.project([X,Y,-1]);
      const col=floor(px),line=h-1-floor(py),p=line*w+col;
      if(col<0||col>=w||line<0||line>=h||d<0||d>1||(gpu&&abs(depth[p]-d)>.00015)) return base;
      hits++;
      const fade=n===2?clamp(min(px,w-px,py,h-py)/v.fade):1;
      let luma=0;
      for(let a=-blur;a<=blur;a++) {
        const q=p+max(-col,min(w-1-col,a));
        const lateral=X+a*(ez+1)*2*tan(cam.fov*rad/2)/h;
        luma+=gpu?rgba[4*q]/255:(sin(2*PI*(lateral-offset)/pitch)>0?1:.07);
      }
      luma/=2*blur+1;
      energy+=luma*fade;
      if(n===1) profile[j]+=1/map.w;
      else if(j===map.h/2) {
        profile[i]=n===2?fade:luma;
        if(abs(X-offset)<span*.7) { peak=max(peak,luma);low=min(low,luma); }
      }
      return mix(base,[luma,.14+.62*luma,.22+.18*luma],.88*fade);
    });
    if(gpu) {
      const forward=unit(diff(cam.target,cam.eye)),right=unit(cross(forward,[0,1,0]));
      const y=tan(cam.fov*rad/2);
      s.post(`vec2 q=(2.*uv-1.+vec2(-2.,2.)*shift/resolution)*extent;
        vec3 ray=forward+q.x*right+q.y*up;
        vec3 p=origin+ray*linearDepth(texture(depth,uv).r);
        if(abs(p.y)<.001 && abs(p.x)<2.7 && p.z>=-1. && p.z<=1.4)
          color=texture(wet,vec2(p.x/5.4+.5,(1.4-p.z)/2.4)).rgb;`,
        {forward,right,up:cross(right,forward),extent:[y*w/h,y],origin:cam.eye,
          shift:cam.jitter||[0,0],wet:map.texture(s)});
    }
    s.scaleBar([-1.65,0,1],[-.65,0,1]);
    const primary=n===1?metric('Hit fraction',100*hits/max(1,eligible),'%',2):
      n===2?metric('Fade width',v.fade,'px',0):
      metric('Stripe contrast',100*max(0,peak-low)/max(.001,peak+low),'%',2);
    return report(f,map,[primary,metric('Reflected signal',100*energy/(map.w*map.h),'%',3)],
      ['','Hits by tray depth','Edge weight across tray','Reflected stripes'][n],profile,
      gpu?'The wet tray reflects visible fence samples.':'The unfolded tray predicts hits on the striped plane without scene depth.');
  }
  const reflectionInput='Slide the striped rail 12 cm each way.';
  const reflectionLimits='Single planar intersection with a screen depth check. Hidden and offscreen detail is missing. The CPU diagram uses an ideal rail.';
  row(1,'SSR trace reach','Where does a short reflection ray stop?',['Screen space reflections','Ray tracing'],
    'Extend the trace until the near end of the tray fills.',reflectionInput,
    'A reflected ray must reach the rail and pass its screen depth test. Short traces lose distant hits.',reflectionLimits,
    [control('reach','Trace reach',.3,4,.1,'m'),control('span','Rail half-width',.6,2.6,.1,'m')],
    [['Short',1,1.9],['Long',3.4,1.9]],reflections);
  row(2,'Screen edge fade','How can a reflection leave the frame gradually?',['Screen space reflections','Screen space'],
    'Widen the fade and compare both ends of the rail.',reflectionInput,
    'Weight each hit by its distance to the closest screen edge. A wide fade also dims valid hits.',reflectionLimits,
    [control('fade','Fade width',2,100,2,'px'),control('height','Rail height',.4,1.2,.05,'m')],
    [['Abrupt',4,1.1],['Feathered',86,1.1]],reflections);
  row(3,'Reflection roughness','When do reflected stripes merge?',['Roughness','Screen space reflections'],
    'Blur the reflection, then change stripe spacing.',reflectionInput,
    'Average neighboring screen samples horizontally. The center section gives Michelson contrast.',reflectionLimits+' Box blur approximates a rough lobe.',
    [control('roughness','Roughness',0,1,.1),control('pitch','Stripe period',.16,.8,.04,'m')],
    [['Polished',0,.4],['Scuffed',.9,.4]],reflections);

  // Vertical specimens are extruded from a sampled cross-section. Seal the
  // ends and sides back to a common plane, keeping the optical face separate.
  function specimen(f,section,light,options={}) {
    const {s,t}=f;
    const {eye= [1.04,1.14,2.65],half=.96,back=-.23,open=false}=options;
    const cam=setup(f,eye,[0,.64,0],light);
    const point=(u,r)=>[half*(2*u-1),.14+r,section(u,r)];
    function draw(map) {
      if(!f.gpu) return;
      s.box([0,-.11,0],[4.6,.21,2.7],'slate');
      s.shadow([0,0,0],half*1.3,.44);
      s.box([0,.045,0],[2*half+.32,.09,.61],'copper');
      s.box([0,.112,0],[2*half+.22,.055,.48],'brass');
      for(const sign of [-1,1]) {
        const x=sign*(half+.042);
        s.rod([x,.14,0],[x,1.19,0],.034,'copper');
        s.rod([x,1.16,0],[x,1.21,0],.041,'brass');
        s.rod([x,.142,0],[x,.21,0],.045,'brass');
      }
      for(let i=-9;i<=9;i++) s.box([i*.1,.094,.308],[.009,i%5===0?.073:.036,.006],unlit('#f2dfb8'));
      if(options.chart) options.chart(s,t);
      const positions=[],indices=[],uv=[],shell=[];
      function quad(a,b,c,d) { shell.push(...a,...b,...c,...a,...c,...d); }
      for(let i=0;i<=72;i++) {
        const u=i/72,a=point(u,0),b=point(u,1),k=i*2;
        positions.push(...a,...b);uv.push(u,0,u,1);
        const rear=p=>[p[0],p[1],back];
        if(!i||i===72) quad(a,b,rear(b),rear(a));
        if(i) {
          indices.push(k-2,k,k+1,k-2,k+1,k-1);
          const c=point((i-1)/72,1),d=point((i-1)/72,0);
          quad(c,b,rear(b),rear(c));quad(a,d,rear(d),rear(a));
        }
      }
      if(!open) {
        quad([-half,.14,back],[half,.14,back],[half,1.14,back],[-half,1.14,back]);
        s.mesh({positions:shell},options.edge||'copper');
      }
      s.mesh({positions,indices,uv},{shader:`
        vec4 sampleColor=texture(coating,uv);
        if(sampleColor.a<.5) discard;
        color=sampleColor.rgb;`,uniforms:{coating:map.texture(s)}});
      // Measure horizontal span on the front rail, independent of specimen curvature.
      s.scaleBar([-.8,.094,.308],[-.3,.094,.308],'50 cm');
    }
    return {point,eye:cam.eye,draw};
  }

  // Convex enamel, brushed alloy and lacquer share a goniometer. Varying
  // tangent slopes here changes shading alone, never the mesh silhouette.
  function finish(f,n) {
    const {v,t,metric}=f, map=field(), sweep=wave(t);
    const light=[-1.16+1.35*sweep,.32,1.72];
    const bow=v.bow??.34;
    const plate=specimen(f,u=>.11-bow*(2*u-1)**2,light,{back:-.49});
    const angle=(v.angle??0)*rad,c=cos(angle),s=sin(angle);
    const profile=[], copper=[.35,.137,.061], sparkle=[1,.91,.68];
    let total=0,peak=0,center=0;
    map.sample((u,r,i,j)=>{
      const p=plate.point(u,r),view=unit(diff(plate.eye,p)),L=unit(diff(light,p));
      const H=unit(L.map((x,k)=>x+view[k]));
      const slope=2*bow*(2*u-1)/.96;
      const ripple=n===9?v.amplitude*sin(2*PI*(v.cycles*u+.29*r+.16*sweep)):0;
      const N=unit([slope+ripple,0,1]);
      const a=N[2]*H[0]-N[0]*H[2],b=H[1];
      const gloss=gauss(hypot(a,b)/.21), ndv=clamp(N[0]*view[0]+N[2]*view[2]);
      let value,color;
      if(n===4) {
        const f0=((v.index-1)/(v.index+1))**2;
        value=f0+(1-f0)*(1-ndv)**5;
        const sky=.67+.33*gauss((ndv-.3-.12*sweep)/.22);
        color=mix([.025,.11,.16],[.93,1,1],clamp(2.5*sky*value));
      } else if(n===7) {
        value=gauss((a*c+b*s)/.34)*gauss((b*c-a*s)/v.width);
        const brush=.055*cos(350*(r*c-u*1.92*s));
        color=mix([.33+brush,.44+brush,.46+brush],sparkle,value);
      } else if(n===8) {
        value=v.strength*gauss(hypot(a,b)/v.width);
        color=copper.map((x,k)=>x*(.8+gloss)+value*sparkle[k]);
      } else {
        value=abs(atan(slope+ripple)-atan(slope))/rad;
        color=mix([.046,.21,.22],sparkle,gauss(hypot(a,b)/.105)+.18*gloss);
      }
      total+=value;peak=max(peak,value);
      if(j===map.h/2) {
        profile.push(n===9?value/38:n===4?value*2:value);
        if(i===map.w/2) center=value;
      }
      return color;
    });
    plate.draw(map);
    const mean=total/(map.w*map.h);
    const readings={
      4:[metric('Peak reflectance',peak*100,'%',2),metric('Center reflection',center*100,'%',2)],
      7:[metric('Lobe axis',v.angle,'°',0),metric('Mean glint',mean*100,'%',3)],
      8:[metric('Peak coat',peak*100,'%',2),metric('Mean coat',mean*100,'%',3)],
      9:[metric('Mean normal tilt',mean,'°',2),metric('Peak tilt',peak,'°',2)]
    };
    const labels={4:'Fresnel response',7:'Brushed highlight',8:'Clear coat only',9:'Normal deviation'};
    return report(f,map,readings[n],labels[n]+' across face',profile,labels[n]+' on a bowed sample.');
  }
  const sweepInput='Sweep a warm lamp across the sample.';
  row(4,'Fresnel index','How bright is a reflection near the rim?',['Fresnel','Index of refraction'],
    'Change the index and compare the center with the curved edge.','Move a bright band through the reflected sky.',
    'Schlick reflectance increases toward grazing incidence. A higher index also lifts head-on reflection.',
    'Single air interface with an illustrative sky and boosted display gain.',
    [control('index','Refractive index',1.05,2.45,.05),control('bow','Edge setback',.1,.55,.05,'m')],
    [['Low index',1.15,.5],['Dense glass',2.25,.5]],finish);

  function wax(f,n) {
    const {v,t,metric}=f, map=field(), x0=.28*wave(t);
    const lip=u=>.12+.88*u**1.6;
    const thickness=u=>v.thickness*(n===5?1:lip(u));
    const plate=specimen(f,u=>thickness(u)/1000, [x0,.64,-.55],{back:0,edge:'#cb7744'});
    const profile=[],radius=(v.radius??220)/1000;
    let total=0,brightest=0,spread=0;
    map.sample((u,r,i,j)=>{
      const x=1.92*(u-.5),path=thickness(u)/1000;
      const trans=exp(-(v.absorption??8)*path);
      const sigma=sqrt(.018**2+radius**2*path/.08);
      const seam=gauss((x-x0)/sigma);
      const light=n===5?trans*seam*sqrt(.12/sigma):trans*(.88+.12*gauss((x-x0)/.24));
      const beam=light*(.6+.4*gauss((r-.5)/.36));
      total+=trans;brightest=max(brightest,beam);
      if(j===map.h/2) {
        if(seam>=.5) spread+=1.92/map.w;
        profile.push(beam);
      }
      // The narrow slit concentrates light above the unit reference. Use
      // the same two-unit display range for both wax specimens and presets.
      const level=beam/2;
      return [.21+.79*level,.063+.84*level,.045+.38*level**2];
    });
    plate.draw(map);
    const flux=metric('Mean transmission',100*total/(map.w*map.h),'%',2);
    return report(f,map,[n===5?metric('Half-peak width',spread*1000,'mm',0):flux,
      metric('Peak signal',brightest,'rel.',3)],'Wax · 0–2 relative signal',profile.map(x=>x/2),
      n===5?'A narrow rear slit spreads through wax.':'The thin left lip passes more backlight than the thick heel.');
  }
  const waxInput='Sweep a backlight behind a wax casting.';
  const waxLimits='Beer–Lambert attenuation and a prescribed light profile omit internal bounces and spectral absorption.';
  row(5,'Wax scattering radius','How wide does a backlit seam become?',['Subsurface scattering','Diffusion'],
    'Increase scattering and compare the peak with the width.',waxInput,
    'A Gaussian spreads the slit with scattering radius and the square root of thickness. Width counts samples above half the peak.',waxLimits,
    [control('radius','Scattering radius',30,300,10,'mm'),control('thickness','Slab thickness',30,150,5,'mm')],
    [['Fine seam',40,80],['Soft seam',220,80]],wax);
  row(6,'Wax thickness','Which part of a casting stays luminous?',['Transmission','Subsurface scattering'],
    'Thicken the heel and watch the tapered lip.',waxInput,
    'The optical path grows from 12% to full thickness. Higher absorption shortens the distance light can travel.',waxLimits,
    [control('thickness','Heel thickness',20,180,5,'mm'),control('absorption','Absorption',3,32,1,'/m')],
    [['Thin',30,16],['Thick',165,16]],wax);
  row(7,'Brushed grain angle','How does grain steer a highlight?',['Anisotropy','Specular reflection'],
    'Rotate the grain and narrow the highlight.',sweepInput,
    'Rotate the long axis of an elliptical highlight in the local tangent plane. Width controls the short axis.',
    'Gaussian half-vector lobe with procedural grain. Axis refers to the tangent plane.',
    [control('angle','Grain angle',-80,80,5,'°'),control('width','Cross-grain width',.02,.2,.01)],
    [['Diagonal',-45,.05],['Across',55,.05]],finish);
  row(8,'Clear coat strength','Can you separate a sharp coat from the base sheen?',['Clear coat','Roughness'],
    'Add a coat over the broad copper highlight.',sweepInput,
    'A narrow colorless lobe adds a second gleam. Spreading it covers more of the material.',
    'Additive Gaussian highlights omit energy conservation and layer refraction.',
    [control('strength','Coat strength',.05,1,.05),control('width','Coat width',.02,.15,.01)],
    [['Barely coated',.1,.06],['Lacquered',.95,.06]],finish);
  row(9,'Normal amplitude','How far can a ripple bend a glint?',['Normal map','Specular reflection'],
    'Increase normal tilt and check the unchanged silhouette.',sweepInput,
    'A sine slope perturbs the geometric normal before lighting. More cycles split the highlight into more bands.',
    'Analytic normal perturbation with no displacement or self-shadowing.',
    [control('amplitude','Slope amplitude',.02,.8,.02),control('cycles','Ripple cycles',2,16,1)],
    [['Still',.04,7],['Ruffled',.58,7]],finish);

  function engraving(f) {
    const {v,t,metric}=f, map=field(), shift=.18*wave(t);
    const plate=specimen(f,()=>.035,[-1+shift,2,2]);
    const profile=[];
    let sum=0,peak=0;
    map.sample((u,r,i,j)=>{
      const p=plate.point(u,r), eye=diff(plate.eye,p);
      const depth=v.depth/1000*(.5+.5*cos(2*PI*(r-shift)));
      const dx=depth*eye[0]/eye[2],dy=depth*eye[1]/eye[2];
      const travel=hypot(dx,dy);
      peak=max(peak,travel);sum+=travel;
      const x=(p[0]-dx)*v.density, y=(p[1]-dy)*v.density;
      const line=min(abs(fract(x)-.5),abs(fract(y)-.5));
      const score=clamp((.12-line)*28);
      if(i===map.w/2) profile.push(travel*10);
      const guide=abs(fract(p[0]*v.density)-.5)<.025;
      return mix(guide?[1,.81,.39]:[.34,.56,.51],[.045,.11,.16],score);
    });
    plate.draw(map);
    return report(f,map,[metric('Peak displacement',peak*1000,'mm',2),
      metric('Mean shift in periods',sum*v.density/(map.w*map.h),'cycles',3)],
      'Shift up center line',profile,'Dark engraved lines shift beneath fixed brass guides.');
  }
  row(10,'Parallax depth','How far do recessed marks slide below their guides?',['Parallax mapping','Height map'],
    'Increase recess depth and follow the dark grid against the gold guides.','Move a band of deeper relief vertically.',
    'Offset the grid along each view ray using a sinusoidal height field. Dense marks make a given shift more conspicuous.',
    'One height lookup per ray. No silhouette change or occlusion search.',
    [control('depth','Cut depth',5,180,5,'mm'),control('density','Marks per metre',3,12,1,'/m')],
    [['Etched',10,7],['Recessed',170,7]],engraving);

  // A continuous backboard pattern outside and through the wedge. Trace the
  // two interfaces in horizontal section with Snell's law.
  function prism(f,n) {
    const {v,t,metric}=f,map=field(256,128),angle=v.angle*rad;
    const z0=-.69, shift=.12*wave(t);
    const section=u=>.02+1.92*u*tan(angle);
    function chart(s) {
      s.box([0,.75,z0-.045],[3.8,1.5,.09],{
        shader:`float d=abs(fract((world.x-offset)/.38+.5)-.5);
          color=mix(vec3(.048,.105,.16),vec3(1.),1.-smoothstep(.055,.08,d));`,
        uniforms:{offset:shift}
      },undefined,0);
    }
    const plate=specimen(f,section,[1,2,2],{eye:[.58,1.06,2.88],back:0,edge:'#72b7c3',chart});
    const profile=[];
    let separation=0,offset=0;
    // The wedge section and all three rays are constant down a column.
    const columns=Array.from({length:map.w},(_,i)=>{
      const u=(i+.5)/map.w;
      const [x,,z]=plate.point(u,.5),incidence=atan((x-plate.eye[0])/(plate.eye[2]-z));
      const direct=x+(z-z0)*tan(incidence);
      function ray(index) {
        const inside=angle+asin(sin(incidence-angle)/index);
        const outgoing=asin(max(-1,min(1,index*sin(inside))));
        return x+z*tan(inside)-z0*tan(outgoing);
      }
      const green=ray(v.index??1.52), red=ray(1.52-(v.split??0)/2),blue=ray(1.52+(v.split??0)/2);
      const dx=abs((n===11?green:red)-direct),gap=abs(blue-red);
      offset+=dx/map.w;separation+=gap/map.w;
      profile.push(n===11?dx*3:gap*10);
      function stripe(q) {return clamp((.08-abs(fract((q-shift)/.38+.5)-.5))*40);}
      return [.052+.87*stripe(n===11?green:red),.17+.8*stripe(green),
        .24+.75*stripe(n===11?green:blue),.08*gauss((u-.025)/.014)];
    });
    map.sample((u,r,i)=>{
      const column=columns[i],edge=.16*gauss((r-.97)/.018)+column[3];
      return [column[0]+edge,column[1]+edge,column[2]+edge];
    });
    plate.draw(map);
    const bend=metric(n===11?'Apparent offset':'Red offset',1000*offset,'mm',2);
    return report(f,map,[n===11?bend:metric('Channel separation',1000*separation,'mm',2),
      n===11?metric('Thick edge',1000*section(1),'mm',1):bend],
      n===11?'Offset across glass':'Red–blue gap across glass',profile,
      n===11?'The wedge shifts vertical lines relative to the exposed board.':'The wedge sends color channels to different board positions.');
  }
  const wedge=control('angle','Wedge angle',1,14,1,'°');
  const glassInput='Slide the striped backboard behind the wedge.';
  const glassLimits='Horizontal ray section through two ideal interfaces. Ignores secondary reflections and finite side exits.';
  row(11,'Glass wedge angle','How far does the glass shift a background line?',['Refraction','Index of refraction'],
    'Tilt the front face and compare the lines above the glass.',glassInput,
    'Refract a ray into the wedge and back into air. Measure mean absolute shift on the board.',glassLimits,
    [wedge,control('index','Glass index',1.1,1.8,.05)],
    [['Shallow',2,1.55],['Steep',13,1.55]],prism);
  row(12,'Spectral dispersion','When does a white line split into colors?',['Dispersion','Refraction'],
    'Separate the red and blue indices, then tilt the prism.',glassInput,
    'Three rays sample the same moving white line. Their mean red-to-blue separation is measured at the board.',
    glassLimits+' Index differences are exaggerated for visibility.',
    [control('split','Index difference',.01,.3,.01),wedge],
    [['Narrow spectrum',.02,12],['Wide spectrum',.28,12]],prism);

  function film(f) {
    const {v,t,metric}=f,map=field(), phase=.16*wave(t);
    const plate=specimen(f,u=>.34-.48*(2*u-1)**2,[1,2,2],{edge:'#7bb6c1'});
    const profile=[];
    let best=-1,dominant=0,mean=0;
    map.sample((u,r,i,j)=>{
      const p=plate.point(u,r),view=unit(diff(plate.eye,p)),normal=unit([2*u-1,0,1]);
      const mu=clamp(view[0]*normal[0]+view[2]*normal[2]);
      const thickness=v.thickness*(1+v.drain*(.5-r+phase));
      const path=2*thickness*sqrt(1.33**2-1+mu*mu);
      const response=nm=>.5-.5*cos(2*PI*path/nm);
      if(i===map.w/2&&j===map.h/2) for(let nm=400;nm<=700;nm+=2) {
        const strength=response(nm);
        if(strength>best) {best=strength;dominant=nm;}
      }
      const rgb=[response(640),response(535),response(450)];
      const signal=(rgb[0]+rgb[1]+rgb[2])/3;
      mean+=signal;
      if(i===map.w/2) profile.push(signal);
      return rgb.map((k,d)=>.065+.05*d+.73*k+.26*(1-mu)**3);
    });
    plate.draw(map);
    return report(f,map,[metric('Peak wavelength',dominant,'nm',0,'illustrative'),
      metric('Mean RGB signal',100*mean/(map.w*map.h),'%',2)],
      'Interference up center',profile,'Bands mark changing optical path on the curved film.');
  }
  row(13,'Film thickness','Why does a draining film cycle through hues?',['Thin film interference','Iridescence'],
    'Change thickness, then steepen the drainage gradient.','Rock the thickness gradient up and down.',
    'A phase reversal and the refracted path through soap set the response. Search the center from 400 to 700 nm in 2 nm steps.',
    'Three display wavelengths approximate hue. The strongest sampled peak can jump between orders and is only an estimate.',
    [control('thickness','Center thickness',100,950,10,'nm'),control('drain','Drain gradient',.1,1,.05)],
    [['Pearl',310,.55],['Oil slick',720,.55]],film);

  function pools(f) {
    const {s,v,t,metric}=f,map=field(160,96), {w,h}=map;
    const cam=setup(f,[.52,2.48,1.32],[0,0,0],[-1+wave(t),2,1]);
    const wet=new Uint8Array(w*h),profile=[];
    let area=0,count=0;
    map.sample((u,r,i,j)=>{
      const x=2*u-1,y=2*r-1;
      const basin=.47+.22*cos(3*PI*x)*cos(2*PI*y)+.1*sin(7*x+4*y)+.09*sin(12*y-2*x)
        +v.grade*x+.03*wave(t);
      const active=basin<v.level;
      if(active) {wet[i+w*j]=1;area++;}
      if(j===h/2) profile.push(active?1:0);
      const grain=.032*sin(127*x+sin(42*y))*cos(93*y);
      const gleam=gauss((x+.38-.4*wave(t)+.08*sin(10*y))/ .14);
      const facing=cam.eye[1]/hypot(cam.eye[0]-x,cam.eye[1],cam.eye[2]+.6*y);
      return active?[.04+.65*gleam,.32+.45*gleam,.44+.36*gleam+.2*(1-facing)]:
        [.32+grain+.2*basin,.29+grain+.16*basin,.25+grain+.13*basin];
    });
    // Four-neighbor fill on exactly the mask used by the texture.
    const queue=new Int32Array(w*h);
    for(let k=0;k<wet.length;k++) if(wet[k]) {
      count++;wet[k]=0;queue[0]=k;
      let tail=1;
      function add(i) { if(wet[i]) {wet[i]=0;queue[tail++]=i;} }
      for(let head=0;head<tail;head++) {
        const p=queue[head];
        if(p%w) add(p-1);
        if(p%w!==w-1) add(p+1);
        add(p-w);add(p+w);
      }
    }
    if(f.gpu) {
      s.box([0,-.13,0],[2.13,.22,1.33],'copper');
      s.box([0,-.045,0],[2,.09,1.2],{shader:`
        if(normal.y>.98) color=texture(stone,vec2(.5+world.x*.5,.5-world.z/1.2)).rgb;`,
        uniforms:{stone:map.texture(s)},color:'basalt'},undefined,0);
      for(const x of [-1.03,1.03]) for(const z of [-.62,.62])
        s.rod([x,-.02,z],[x,.008,z],.023,'brass');
      s.scaleBar([-.9,.01,.52],[-.4,.01,.52]);
    }
    return report(f,map,[metric('Connected pools',count,'pools',0),metric('Wet area',100*area/(w*h),'%',2)],
      'Wet mask across stone',profile,'Adjacent wet cells form pools on the stone sample.');
  }
  row(14,'Wetting threshold','When do the isolated pools connect?',['Wetness','Height map'],
    'Raise the waterline, then tilt the drainage gradient.','Oscillate the waterline over fixed hollows.',
    'Threshold a sampled height field and count four-connected wet regions. A rising level can both reveal and join pools.',
    'A 160 × 96 static mask on a slab. No flow, volume conservation or wave simulation.',
    [control('level','Waterline',.15,.85,.01),control('grade','Drainage slope',-.3,.3,.02)],
    [['Beads',.32,0],['Flooded',.64,0]],pools);

  function corner(f) {
    const {v,t,metric}=f,map=field(216,128),phase=.16*wave(t);
    // A rounded arris with slight vertical grain. X, Y and Z projections
    // use the same procedural mineral pattern in different coordinate pairs.
    const section=(u,r)=>.47-1.25*hypot((2*u-1)*.82,.21)-.16*(r-.5);
    const plate=specimen(f,section,[-1,2,2],{eye:[.55,1.5,2.84],half:.82,back:-.72,edge:'basalt'});
    let contrast=0,weight=0;
    const profile=[];
    for(let j=0;j<map.h;j++) {
      const r=(j+.5)/map.h;
      let previous=0;
      for(let i=0;i<map.w;i++) {
        const u=(i+.5)/map.w,[x,y,z]=plate.point(u,r);
        const nx=1.25*x/hypot(x,.21),ny=.16;
        const power=1/v.blend;
        const a=abs(nx)**power,b=ny**power,c=1,den=a+b+c;
        const grain=(p,q)=>.5+.5*sin(2*PI*(p*v.scale+phase)+1.5*sin(12*q));
        const value=(a*grain(z,y)+b*grain(x,z)+c*grain(x,y))/den;
        // At x = .28 m the side and front normals have equal magnitude.
        if(i===round(map.w*(.5+.28/1.64))) contrast+=abs(value-previous);
        weight+=a/den;
        previous=value;
        if(j===map.h/2) profile.push(value);
        const k=(i+j*map.w)*4;
        map.data[k]=38+159*value;map.data[k+1]=66+128*value;
        map.data[k+2]=76+86*value;map.data[k+3]=255;
      }
    }
    plate.draw(map);
    return report(f,map,[metric('Seam contrast',100*contrast/map.h,'%',3),
      metric('Mean side weight',100*weight/(map.w*map.h),'%',2)],
      'Grain across corner',profile,'Projection weights blend the mineral grain across a rounded corner.');
  }
  row(15,'Triplanar blend','How can grain wrap around a corner?',['Triplanar mapping','Texture mapping'],
    'Soften projection weights, then inspect finer grain.','Slide the grain through the corner.',
    'Raise absolute normal components to a shared exponent. Compare adjacent samples at the shoulder of the rounded block.',
    'Procedural grain on a tilted, rounded block. Contrast samples one fixed vertical seam.',
    [control('blend','Blend width',.02,1,.02),control('scale','Grain cycles',2,10,.5,'/m')],
    [['Sharp',.04,4],['Soft',.86,4]],corner);

  function perforations(f) {
    const {v,t,metric}=f,map=field(256,144),phase=.32*wave(t);
    function chart(s) {
      s.box([0,.65,-.35],[2.45,1.39,.08],'slate');
      for(let i=-5;i<=5;i++) s.box([i*.21+phase*.3,.65,-.26],[.085,1.23,.05],unlit('#ffbd60'));
    }
    const plate=specimen(f,()=>.045,[-1,2,2],{open:true,chart});
    const profile=[];
    let covering=0,holes=0;
    map.sample((u,r,i,j)=>{
      const x=(u-.5)*1.92,y=r-.5;
      const a=fract(x*v.pitch+.5)-.5,b=fract(y*v.pitch+.5)-.5;
      const alpha=clamp(1.65*hypot(a,b));
      const keep=alpha>=v.cutoff;
      if(keep) covering++;
      if(j===map.h/2) {
        profile.push(keep?1:0);
        if(!keep&&(!i||profile[i-1])) holes++;
      }
      if(!f.gpu&&!keep) {
        // Show the translating backing through the unwrapped binary mask.
        return abs(fract((x-phase*.3)/.21+.5)-.5)<.085/.42?[1,.74,.38]:[.14,.23,.32];
      }
      return [.16+.32*alpha,.46+.37*alpha,.43+.33*alpha,keep?1:0];
    });
    plate.draw(map);
    return report(f,map,[metric('Coverage',100*covering/(map.w*map.h),'%',2),metric('Open runs',holes,'gaps',0)],
      'Surviving center samples',profile,'Discarded samples reveal the striped board behind the screen.');
  }
  row(16,'Alpha cutoff','When do perforations open through a metal screen?',['Alpha testing','Alpha clipping'],
    'Raise the cutoff and compare the exposed stripes.','Slide a striped backing behind the screen.',
    'Reject low values in a radial opacity pattern. More openings reduce coverage and can erase thin webs.',
    'Binary cutout on a thin sheet. Coverage counts mask texels before display filtering and excludes the frame.',
    [control('cutoff','Alpha cutoff',.1,.95,.05),control('pitch','Hole rows',3,14,1,'/m')],
    [['Pinholes',.2,7],['Open mesh',.75,7]],perforations);
})();
