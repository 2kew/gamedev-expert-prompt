// Moving gantry. Buffers use WebGL's bottom-up row order throughout.
// The same sample operators run on a schematic section when WebGL is lost.
(() => {
  'use strict';
  const {abs,round,floor,min,max,sin,cos,PI,sqrt}=Math;
  const clamp=(x,b=1)=>max(0,min(b,x)), rad=PI/180;
  const control=(key,label,min,max,step,unit='')=>({key,label,min,max,step,unit});
  const speed=control('speed','Rail speed',.6,3,.1,'m/s');
  const history=control('weight','History weight',.1,.95,.05);
  const key=control('angle','Key angle',-70,70,5,'°');
  const carriage='Watch the brass carriage cross the blue backplate.';
  const fixed='The lens faces the rail. Only the carriage translates.';
  const temporal='Replays each 60 Hz sample. Uses one horizontal vector per moving layer and no camera motion.';
  function row(n,title,question,terms,prompt,mechanism,limits,controls,a,b,input=carriage) {
    const presets=[a,b].map(([name,x,y])=>({name,values:{[controls[0].key]:x,[controls[1].key]:y}}));
    const time=n<=5 ? .2 : n===16 ? .65 : .5;
    window.LabStage.register({
      id:'image-'+String(n).padStart(2,'0'),pack:'image',revision:1,
      renderer:n<14?'G':'P',temporal:n<=5,title,question,terms,prompt,input,mechanism,limits,
      controls,presets,duration:n<=5?1:2,diagnosticTime:time,
      markers:[{t:0,label:'Start'},{t:time,label:'Inspect'},{t:n<=5?.8:1.5,label:'Late sample'}]
    },f=>n<14?spatial(f,n):planar(f,n));
  }
  row(1,'History weight','How long does a bright slat linger?',['Temporal anti-aliasing','Ghosting'],
    'Raise the weight and inspect the trailing edge.',
    'The resolver reprojects half the rail motion. More history smooths noise but preserves missed edges.',
    temporal,[history,speed],['Responsive',.15,2.4],['Persistent',.9,2.4]);
  row(2,'Subpixel cable','Can a sequence rescue a wire narrower than a pixel?',['Jitter','Temporal anti-aliasing'],
    'Lengthen the sequence and compare gaps along the diagonal.',
    'Equally spaced horizontal jitter phases accumulate coverage. Long windows smooth the wire but need more frames.',
    'Static test cables. A rolling box average replaces motion compensation.',
    [control('phases','Sequence length',1,12,1,'frames'),control('width','Cable width',.2,1.8,.1,'px')],
    ['Single',1,.6],['Eight phases',8,.6],'Trace the diagonal cables between the two rails.');
  row(3,'Velocity mismatch','Where does a bad motion vector put the previous frame?',['Motion vectors','Reprojection'],
    'Match the velocity scale to one and watch the double edges close.',
    'A scaled vector interpolates adjacent history samples behind each moving pixel. Underestimates lag and overestimates lead.',
    temporal,[control('scale','Velocity scale',0,2,.05),speed],['Underestimate',.1,2.4],['Matched',1,2.4]);
  row(4,'Depth rejection','When does the revealed plate keep the old slat color?',['Disocclusion','Depth buffer'],
    'Open the depth gate and watch for stale vertical strips.',
    'A depth change larger than the gate discards history. A loose gate keeps samples from the departing layer.',
    temporal,[control('gate','Depth tolerance',0,3,.05,'m'),speed],['Reject',.1,2.4],['Keep',2.8,2.4]);
  row(5,'Neighborhood clamp','How much history falls outside the local range?',['History clamping','Ghosting'],
    'Reduce the margin to trim bright trails on dark metal.',
    'Each history channel is bounded by the current neighborhood plus a margin. Tight bounds can erase valid detail.',
    temporal+' Half-speed vectors expose outliers.',[control('margin','Clamp margin',0,255,5,'codes'),control('radius','Neighborhood radius',1,4,1,'px')],
    ['Loose',200,1],['Tight',0,1]);
  row(6,'Grating resolution','Which bars survive a smaller source grid?',['Render scale','Aliasing'],
    'Lower the source scale while keeping the display grid fixed.',
    'A regular grating is sampled at source resolution and linearly enlarged. A transition counts only when the center line crosses both contrast gates.',
    'Single sample per source pixel. False bars can count as resolved.',
    [control('scale','Render scale',.25,1,.05),control('bars','Grating bars',16,90,1)],
    ['Quarter',.25,61],['Native',1,61],'Inspect the fine slots inside the copper frame.');
  row(7,'Mip bias','Which checks shimmer as the belt advances?',['Mipmaps','Texture filtering'],
    'Increase bias to filter the smallest checks first.',
    'The projected footprint chooses a power-of-two box width. Broad filters suppress temporal contrast and fine detail.',
    'Analytic box integrals approximate mip levels. Contrast compares adjacent 60 Hz belt positions.',
    [control('bias','Mip bias',-3,2,.5),control('pitch','Check pitch',3,16,1,'cm')],
    ['Fine',-2,7],['Coarse',1,7],'Follow the checker belt toward the far rail.');
  row(8,'Oblique markings','How far can you read the narrow tracks?',['Anisotropic filtering','Texture filtering'],
    'Increase taps to narrow the filter across the belt.',
    'Split the long footprint along the belt and average square samples. Narrower footprints preserve stripes at a higher sample cost.',
    'Axis-aligned box filters. Readability requires at least two pixels per stripe and 45% contrast.',
    [control('taps','Anisotropic taps',1,12,1),control('pitch','Stripe pitch',3,12,1,'cm')],
    ['Isotropic',1,5],['Eight taps',8,5],'Compare the painted tracks where the belt recedes.');
  row(9,'Shutter interval','How far does a slat travel during exposure?',['Motion blur','Shutter speed'],
    'Lengthen the shutter and trace one amber slat.',
    'A box exposure averages horizontal positions along the projected travel. Longer exposures hide stepping but merge slats.',
    fixed+' Screen-space gather uses the current plate behind moving samples.',
    [control('shutter','Exposure time',0,120,5,'ms'),speed],['Short',5,2.8],['Long',100,2.8]);
  row(10,'Focus plane','Which wheel is sharp at this distance?',['Depth of field','Focus distance'],
    'Shift focus between the near and far hubs.',
    'A blur disk grows with aperture and the difference in inverse depth. Wider apertures isolate a narrower depth range.',
    'Screen-space disk gather with 24 taps. Background can bleed across edges.',
    [control('focus','Focus distance',2,8,.25,'m'),control('aperture','Aperture diameter',2,36,2,'cm')],
    ['Near',2.5,24],['Far',6,24],'Compare the three slotted hubs at different depths.');
  row(11,'Tone bands','How many tones describe the curved casing?',['Cel shading','Quantization'],
    'Add bands and rotate the key across the housing.',
    'Quantize lit brightness into a fixed set of ceramic tones. Fewer levels make small changes in curvature harder to see.',
    'Display-space brightness steps on the housing only.',[control('bands','Tone bands',2,12,1),key],
    ['Graphic',3,35],['Smooth',10,35],'Follow the bright shoulder of the rounded motor.');
  row(12,'Depth contours','Which seams survive a depth threshold?',['Outlines','Depth buffer'],
    'Raise the threshold until only the silhouette remains.',
    'Compare adjacent linear depths. A high threshold removes shallow seams before deep gaps.',
    'Counts horizontal and vertical pixel boundaries once. No normal edges.',
    [control('threshold','Depth threshold',.01,.8,.01,'m'),control('stroke','Stroke width',1,5,1,'px')],
    ['Seams',.02,2],['Silhouette',.55,2],'Inspect the casing rings and bolt heads.');
  row(13,'Shadow hatching','How much shadow becomes ink?',['Hatching','Stylized rendering'],
    'Tighten the spacing and rotate the key to move the ink.',
    'Dark samples receive diagonal strokes. A second direction crosses the deepest shadows.',
    'Screen-aligned lines can slide over moving surfaces.',[control('spacing','Hatch spacing',3,18,1,'px'),key],
    ['Sparse',15,-35],['Dense',4,-35],'Look below the highlight on the curved motor.');
  row(14,'Palette steps','What does a smaller palette lose?',['Color quantization','Palette'],
    'Count the visible steps and compare the error against the upper ramp.',
    'Space palette entries along a power curve and choose the nearest one. More entries reduce tone error.',
    'One fixed linear color path. Error is absolute distance along that ramp.',
    [control('levels','Palette size',2,32,1),control('gamma','Palette exponent',.5,2,.1)],
    ['Four colors',4,1],['Sixteen colors',16,1],'Compare the smooth reference above the indexed strip.');
  row(15,'Ordered dots','How much local contrast hides a band?',['Ordered dithering','Bayer matrix'],
    'Raise the threshold variation and inspect a four-pixel tile.',
    'A repeating Bayer threshold redistributes rounding error. Stronger patterns trade visible bands for grain.',
    'Fixed 4 × 4 tile. Variance is averaged over complete tiles.',
    [control('strength','Dither strength',0,1.5,.1),control('levels','Tone levels',2,12,1)],
    ['Plain',0,4],['Dithered',1,4],'Inspect the lower strip against the smooth reference.');
  row(16,'Held pointer','How far can one pose jump?',['Stepped animation','Frame rate'],
    'Increase the hold and compare the pointer to the smooth tick.',
    'Sample the circular path at the start of each hold. Longer holds increase the angle between poses.',
    'A planar dial at constant angular speed. Peak jump covers the entire clip.',
    [control('hold','Hold length',1,15,1,'frames'),control('rate','Angular speed',60,300,15,'°/s')],
    ['Every frame',1,195],['On eights',8,195],'Follow the amber needle against the white timing mark.');

  const unlit=color=>({color,unlit:true});
  const focal=(f,h)=>h/(2*Math.tan((f.camera.fov??38)*rad/2));
  const luma=(p,i)=>(p[4*i]+2*p[4*i+1]+p[4*i+2])/4;
  const steel=[32,61,81],cream=[254,230,167],ink=[10,24,39];
  function color(p,i,rgb) {
    for(let k=0;k<3;k++) p[4*i+k]=rgb[k];
    p[4*i+3]=255;
  }
  function motion(f,n,t=f.t) {
    const speed=f.v.speed??2.4;
    return n<=5?(t-.3)*speed:.9*sin((t-.5)*speed/.9);
  }
  function geometry(f,n) {
    const {s,v,t,w,h,tick}=f, x=motion(f,n), F=focal(f,h);
    const jitter=n===2?((tick%v.phases+.5)/v.phases-.5):0;
    s.camera({eye:[0,1,4],target:[0,1,0],fov:38,near:.05,far:80,jitter:[jitter,0]});
    const angle=(v.angle??-40)*rad;
    s.light({position:[3*sin(angle),2.6,3*cos(angle)],power:1.05,fill:.26,rim:.1});
    s.clear('#233b50');
    if(n===6) s.sourceSize(round(w*v.scale),round(h*v.scale));
    if(!f.gpu) return;
    const box=(x,y,z,a,b,c,mat)=>s.box([x,y,z],[a,b,c],mat,undefined,.008);
    box(0,1,n===7||n===8||n===10?-10:-1.6,20,12,.2,'slate');
    for(const sign of n===7||n===8?[1]:[-1,1]) {
      const y=1+sign*.94;
      box(0,y,-.37,6,.13,.18,'copper');
      box(0,y+.06,-.26,6,.025,.025,'brass');
      for(const x of [-1.95,-1.55,1.55,1.95]) s.sphere([x,y,-.275],.044,'brass');
    }
    if(n<=5||n===9) {
      if(n===2) {
        for(let i=-4;i<=4;i++)
          s.rod([i*.39-.34,.12,0],[i*.39+.34,1.88,0],v.width*2/F,unlit('#ffedc3'),8);
      } else {
        for(const y of [.23,1.77]) box(x,y,-.095,1.83,.16,.17,'copper');
        for(let i=-4;i<=4;i++) box(x+i*.2,1,-.06,.082,1.45,.12,unlit('#ffe2a1'));
        for(const dx of [-.76,.76]) {
          s.rod([x+dx,1.82,-.22],[x+dx,1.82,.025],.129,'brass');
          s.sphere([x+dx,1.82,.035],.058,'slate');
        }
      }
    } else if(n===6) {
      box(0,1,-.14,3.44,1.71,.22,'copper');
      box(0,1,-.03,3.2,1.5,.06,unlit('#132b41'));
      for(let i=0;i<v.bars;i++) s.box([(i+.5)*3.2/v.bars-1.6,1,.015],
        [1.6/v.bars,1.44,.03],unlit('#fff0c5'),undefined,0);
    } else if(n===7||n===8) {
      box(0,.38,-1.72,3.5,.14,7.16,unlit('#008137'));
      for(const sign of [-1,1]) box(1.78*sign,.48,-1.6,.09,.2,7.4,'brass');
    } else {
      function motor(cx,cz,r) {
        s.group([cx,1,cz],[0,-.32,0],()=>{
          s.rod([0,0,-.67*r],[0,0,.1*r],r,'copper',40);
          s.sphere([0,0,.08*r],[r,r,.68*r],'chalk');
          for(let i=0;i<10;i++) {
            const a=i*PI/5;
            s.rod([.82*r*cos(a),.82*r*sin(a),.41*r],[.82*r*cos(a),.82*r*sin(a),.55*r],.059*r,'brass');
          }
          s.rod([0,0,.68*r],[0,0,.81*r],.41*r,'slate',32);
          s.rod([0,0,.8*r],[0,0,.9*r],.26*r,'brass',24);
          s.group([0,0,.91*r],[0,0,t*1.7],()=>box(0,0,0,.36*r,.065*r,.03,'slate'));
        });
      }
      if(n===10) {
        motor(-.98,1.15,.38);motor(.14,-.35,.67);motor(2.43,-2.55,.94);
      } else {
        box(0,.23,-.43,2.35,.26,.62,'copper');
        motor(0,0,.86);
      }
    }
  }

  // CPU section: horizontal slices of the same diagnostic layers in metres.
  // Omit rails, fasteners and specular terms. The curved profile is hemispherical.
  function section(f,n,w,h) {
    const {v,tick}=f,F=focal(f,h),pixels=new Uint8Array(w*h*4),z=new Float32Array(w*h);
    const cx=motion(f,n),angle=(v.angle??-40)*rad;
    const hubs=n===10?[[-.98,2.85,.38],[.14,4.35,.67],[2.43,6.55,.94]]:[[0,4,.86]];
    for(let y=0,i=0;y<h;y++) for(let x=0;x<w;x++,i++) {
      const u=(x+.5-w/2)/F,b=(y+.5-h/2)/F,X=u*4,Y=b*4;
      z[i]=n===10?8:5.5;color(pixels,i,steel);
      if(n===2) {
        const p=(X-(((tick%v.phases+.5)/v.phases)-.5)*4/F-Y*.68/1.76)/.39;
        if(abs(Y)<.88&&abs(p)<4.5&&abs(p-round(p))*.39<v.width*2/F) {
          z[i]=4;color(pixels,i,cream);
        }
      } else if(n<=5||n===9) {
        const p=(X-cx)/.2;
        if(abs(Y)<.725&&abs(p)<4.5&&abs(p-round(p))<.205) {
          z[i]=4;color(pixels,i,cream);
        }
      } else if(n===6) {
        if(abs(Y)<.72&&abs(X)<1.6) {
          z[i]=4;color(pixels,i,((X+1.6)*v.bars/3.2)%1<.5?cream:ink);
        }
      } else if(n===7||n===8) {
        const d=-.55/b;
        if(d>1.9&&d<9.3&&abs(d*u)<1.75) {z[i]=d;color(pixels,i,[0,129,55]);}
      } else for(const [a,d,r] of hubs) {
        const lx=(u*d-a)/r,ly=b*d/r,q=lx*lx+ly*ly;
        if(q>=1) continue;
        const nz=sqrt(1-q);
        z[i]=d-r*(.68*nz+(q<.1?.24:0));
        const shade=clamp(.22+.68*(lx*sin(angle)+nz*cos(angle)+ly*.48));
        color(pixels,i,q<.1?cream:cream.map(c=>c*shade));
        if(n===10&&floor(q*15)%2) color(pixels,i,ink);
      }
    }
    return {pixels,z};
  }

  function source(f,n) {
    const scale=n===6?f.v.scale:1,w=round(f.w*scale),h=round(f.h*scale);
    if(!f.gpu) return section(f,n,w,h);
    const pixels=f.s.pixels(),z=f.s.depth();
    const near=f.camera.near??.05,far=f.camera.far??80;
    for(let i=0;i<z.length;i++) z[i]=near*far/(far-z[i]*(far-near));
    return {pixels,z};
  }
  function report(f,metrics,caption) {
    const {w,h}=f;
    f.annotate(c=>{
      c.fillStyle='#0c2034';c.fillRect(5,h-23,w-10,19);
      c.font='12px sans-serif';c.fillStyle='#ffdc93';c.fillText(caption,10,h-9,w-20);
    });
    return {metrics,description:caption+'. '+metrics.map(m=>m.label+' '+m.value.toFixed(m.precision)+' '+m.unit).join(', ')+'.'};
  }
  function inset(f,c,x,y) {
    const width=22,height=14,dx=f.w-width*4-6;
    c.imageSmoothingEnabled=false;
    c.drawImage(c.canvas,x,y,width,height,dx,6,width*4,height*4);
    c.strokeStyle='white';c.lineWidth=1;
    c.strokeRect(x-.5,y-.5,width+1,height+1);c.strokeRect(dx-.5,5.5,width*4+1,height*4+1);
    c.fillStyle='white';c.fillRect(dx,65,4,2);
  }
  function spatial(f,n) {
    const {w,h,state,s,metric}=f;
    geometry(f,n);
    const read=(label,value,unit='',precision=2)=>metric(label,value,unit,precision,f.gpu?'measured':'simulated');
    let result=state.result;
    if(!result||f.first) {
      const {pixels,z}=source(f,n);
      if(n<=5) result=resolve(f,n,pixels,z,read);
      else if(n===6) result=grating(f,pixels,read);
      else if(n<=8) result=belt(f,n,pixels,z,read);
      else if(n===9) result=blur(f,n,pixels,z,read);
      else if(n===10) result=depthOfField(f,pixels,z,read);
      else result=stylize(f,n,pixels,z,read);
      if(n<=5) state.result=result;
    }
    const {out,metrics,caption}=result;
    const x=round(w*(n===10 ? .21 : .5))-11,y=round(h*(n===7||n===8 ? .73 : .5))-7;
    if(f.gpu) {
      s.post('color=texelFetch(resolved,ivec2(gl_FragCoord.xy),0).rgb;',{resolved:s.texture(w,h,out)});
      if(n!==6) s.inset(x,y,22,14);
    } else {
      f.paint(c=>{
        const page=c.createImageData(w,h);
        for(let j=0;j<h;j++) page.data.set(out.subarray(4*j*w,4*(j+1)*w),4*(h-j-1)*w);
        c.putImageData(page,0,0);
      });
      if(n!==6) f.annotate(c=>inset(f,c,x,y));
    }
    if(n===6) f.annotate(c=>{
      inset(f,c,x,y);
      c.fillRect(w-94,65,4*w/round(w*f.v.scale),2);
    });
    const samples=n===2?state.queue.length:n===8?f.v.taps:n===9||n===10?24:1;
    return {...report(f,metrics,caption),samples};
  }

  function resolve(f,n,p,z,read) {
    const {state,v,w,h,t}=f,out=p.slice();
    if(n===2) {
      const queue=state.queue??=[];
      queue.push(p);
      if(queue.length>v.phases) queue.shift();
      const sum=state.sum??=new Uint16Array(p.length);
      for(let i=0;i<p.length;i++) {
        sum[i]+=p[i]-(state.expired?.[i]??0);
        out[i]=round(sum[i]/queue.length);
      }
      state.expired=queue.length===v.phases?queue[0]:null;
      // Integrate the centre wire across a narrow window on each scanline.
      let first=0,second=0,count=0;
      for(let y=round(h*.25);y<round(h*.75);y++) {
        const x=round(w/2+(y+.5-h/2)*.68/1.76);
        let coverage=0;
        for(let k=-3;k<=3;k++) coverage+=clamp((out[(y*w+x+k)*4]-90)/165);
        first+=coverage;second+=coverage*coverage;count++;
      }
      return {out,metrics:[read('Coverage variance',max(0,second/count-(first/count)**2),'px²',4),
        read('Mean width',first/count,'px',3)],caption:queue.length+' jitter phases across the center wire'};
    }
    const prev=state.result?.out,oldZ=state.z;
    state.z=z;
    const dx=(motion(f,n)-motion(f,n,t-1/60))*focal(f,h)/4;
    const scale=n===3?v.scale:n===4?1:.5, weight=n===1?v.weight:.85;
    let residual=0,stale=0,rejected=0,clipped=0,total=0,peak=0;
    if(prev) for(let y=0,i=0;y<h;y++) for(let x=0;x<w;x++,i++) {
      const shift=z[i]<4.23?dx*scale:0;
      const u=clamp(x-shift,w-1),j=y*w+round(u);
      const left=y*w+floor(u),fraction=u-floor(u);
      if(n===3&&z[i]>=4.23&&oldZ[j]<4.23) continue;
      if(n===4&&abs(z[i]-oldZ[j])>v.gate) {rejected++;continue;}
      if(oldZ[j]<4.23&&z[i]>=4.23) stale++;
      let changed=false;
      for(let k=0;k<3;k++) {
        const a=i*4+k;
        let prior=prev[j*4+k];
        if(n===3&&fraction>0) {
          const a=prev[left*4+k];
          prior=a+fraction*(prev[(left+1)*4+k]-a);
        }
        if(n===5&&abs(prior-p[a])>v.margin) {
          let lo=p[a],hi=lo;
          for(let r=max(0,y-v.radius);r<=min(h-1,y+v.radius);r++)
            for(let q=max(0,x-v.radius);q<=min(w-1,x+v.radius);q++) {
              const b=p[4*(r*w+q)+k];lo=min(lo,b);hi=max(hi,b);
            }
          const bounded=max(lo-v.margin,min(hi+v.margin,prior));
          changed||=bounded!==prior;prior=bounded;
        }
        out[a]=round(p[a]+weight*(prior-p[a]));
      }
      if(changed) clipped++;
      const delta=luma(out,i)-luma(p,i);
      if(z[i]>=4.23) residual+=max(0,delta);
      total+=abs(delta);peak=max(peak,delta);
    }
    const change=read('Mean change',total/(w*h),'codes',3);
    const rows={
      1:[read('Residual brightness',residual/(w*h),'codes',3),read('Peak trail',peak,'codes')],
      3:[f.metric('Vector error',prev?abs(dx*(1-scale)):0,'px',3),change],
      4:[read('Stale pixels',stale,'px',0),read('Rejected',rejected,'px',0)],
      5:[read('Clipped samples',clipped,'px',0),change]
    };
    return {out,metrics:rows[n],caption:({1:'Positive trail on the fixed plate',3:'Rail travel '+dx.toFixed(2)+' px per tick',
      4:'Old foreground accepted on the revealed plate',5:'History outside the current color range'})[n]};
  }

  function grating(f,p,read) {
    const {w,h,v}=f,W=round(w*v.scale),H=round(h*v.scale);
    const out=new Uint8Array(w*h*4);
    let high=false,bars=0,contrast=0,previous;
    for(let y=0,i=0;y<h;y++) {
      const b=clamp((y+.5)*H/h-.5,H-1),j=floor(b),r=b-j;
      for(let x=0;x<w;x++,i++) {
        const a=clamp((x+.5)*W/w-.5,W-1),q=floor(a),u=a-q;
        const left=(j*W+q)*4,right=left+(q<W-1?4:0),down=j<H-1?4*W:0;
        for(let k=0;k<4;k++) out[4*i+k]=round(
          (1-r)*((1-u)*p[left+k]+u*p[right+k])+r*((1-u)*p[left+down+k]+u*p[right+down+k]));
        if(y===floor(h/2)&&abs(x+.5-w/2)<focal(f,h)*.4) {
          const tone=luma(out,i);
          if(tone>165&&!high) {bars++;high=true;}
          if(tone<95) high=false;
          contrast+=abs(tone-(previous??tone));previous=tone;
        }
      }
    }
    return {out,metrics:[read('Resolved bars',bars,'bars',0),read('Edge contrast',contrast/255,'steps')],
      caption:W+' × '+H+' source pixels along the grating'};
  }

  // Integral of a unit square wave, with a two-stripe period.
  const triangle=x=>1-abs(x-2*floor(x/2)-1);
  const stripe=(x,width)=>(triangle(x+width/2)-triangle(x-width/2))/width;
  function belt(f,n,p,z,read) {
    const {w,h,v,t}=f,F=focal(f,h),pitch=v.pitch/100;
    let change=0,total=0,readable=0,contrast=0;
    for(let i=0;i<z.length;i++) {
      if(p[4*i]!==0||p[4*i+1]!==129) continue;
      const d=z[i],X=(i%w+.5-w/2)*d/F/pitch;
      const across=d/F/pitch,along=across*d/.55;
      const size=n===7?2**(floor(Math.log2(along))+v.bias):max(across,along/v.taps);
      const a=stripe(X,size);
      let value=0;
      const sample=pos=>a*stripe(pos,size);
      const pos=(d-t*.85)/pitch;
      if(n===7) {
        value=sample(pos);
        change+=abs(value-sample(pos+.85/60/pitch));
      } else {
        for(let k=0;k<v.taps;k++) {
          const offset=((k+.5)/v.taps-.5)*along;
          value+=a*(.8+.2*stripe((pos+offset)/5,size/5))/v.taps;
        }
        if(across<=.5&&abs(value)>.45) readable=max(readable,d);
      }
      contrast+=abs(value);total++;
      const tone=.5+.5*value;
      p[i*4]=25+219*tone;p[i*4+1]=50+170*tone;p[i*4+2]=68+94*tone;
    }
    const mean=read('Mean contrast',100*contrast/max(total,1),'%');
    return {out:p,metrics:n===7?[read('Temporal contrast',50*change/max(total,1),'%',3),mean]:
      [read('Readable distance',readable,'m'),mean],
      caption:n===7?'Adjacent samples on the advancing belt':'Farthest stripe above the contrast gate'};
  }

  const diskX=new Float64Array(24),diskY=new Float64Array(24);
  for(let i=0;i<24;i++) {
    const r=sqrt((i+.5)/24),a=i*2.39996;
    diskX[i]=r*cos(a);diskY[i]=r*sin(a);
  }
  function depthOfField(f,p,z,read) {
    const {w,h,v}=f,out=p.slice(),scale=v.aperture/200*focal(f,h),focus=1/v.focus;
    // The flat backboard covers most of the frame. Cache its exact sample
    // coordinates, rounding only after adding the pixel position.
    const back=z[0],backRadius=scale*abs(1/back-focus);
    const xs=new Int32Array(w*24),rows=new Int32Array(24);
    if(backRadius>=.5) for(let x=0;x<w;x++) for(let k=0;k<24;k++)
      xs[x*24+k]=clamp(round(x+backRadius*diskX[k]),w-1);
    let near=0,far=0,nearCount=0,farCount=0;
    for(let y=0,i=0;y<h;y++) {
      if(backRadius>=.5) for(let k=0;k<24;k++)
        rows[k]=clamp(round(y+backRadius*diskY[k]),h-1)*w;
      for(let x=0;x<w;x++,i++) {
        const d=z[i],radius=d===back?backRadius:scale*abs(1/d-focus);
        if(d<3.1) {near+=radius;nearCount++;}
        if(d>5&&d<7.5) {far+=radius;farCount++;}
        if(radius<.5) continue;
        let r=0,g=0,b=0;
        if(d===back) {
          for(let k=0;k<24;k++) {
            const j=4*(rows[k]+xs[x*24+k]);
            r+=p[j];g+=p[j+1];b+=p[j+2];
          }
        } else {
          for(let k=0;k<24;k++) {
            const sy=max(0,min(h-1,round(y+radius*diskY[k])));
            const sx=max(0,min(w-1,round(x+radius*diskX[k])));
            const j=4*(sy*w+sx);
            r+=p[j];g+=p[j+1];b+=p[j+2];
          }
        }
        out[i*4]=round(r/24);out[i*4+1]=round(g/24);out[i*4+2]=round(b/24);
      }
    }
    return {out,metrics:[read('Near blur radius',near/max(1,nearCount),'px'),
      read('Far blur radius',far/max(1,farCount),'px')],caption:'Disk radius at the near and far hubs'};
  }
  function blur(f,n,p,z,read) {
    const {w,h,v,t}=f,F=focal(f,h),out=p.slice();
    // At a turnaround the start and end positions nearly coincide.
    // Integrate the actual trajectory and report the width of its footprint.
    const offsets=Array.from({length:24},(_,k)=>
      (motion(f,n,t)-motion(f,n,t-v.shutter/1000*k/23))*F/4);
    const length=max(...offsets)-min(...offsets);
    let changed=0;
    for(let y=0,i=0;y<h;y++) for(let x=0;x<w;x++,i++) {
      if(length<.5||abs(y-h/2)>.22*F) continue;
      let r=0,g=0,b=0;
      for(let k=0;k<24;k++) {
        const q=i+clamp(round(x+offsets[k]),w-1)-x;
        // Expose the plate from a nearby gap if this slat moved off it.
        let j=z[q]<4.23?q:i;
        if(z[q]>=4.23&&z[i]<4.23) j=q;
        r+=p[j*4];g+=p[j*4+1];b+=p[j*4+2];
      }
      out[i*4]=round(r/24);out[i*4+1]=round(g/24);out[i*4+2]=round(b/24);
      changed+=abs(luma(out,i)-luma(p,i));
    }
    return {out,metrics:[f.metric('Blur length',length,'px'),read('Mean change',changed/(w*h),'codes')],
      caption:'24 positions during the shutter interval'};
  }
  function stylize(f,n,p,z,read) {
    const {w,h,v}=f,out=p.slice(),levels=new Set();
    let edges=0,area=0,dark=0,error=0,inkX=0;
    for(let i=0;i<z.length;i++) {
      const x=i%w,y=floor(i/w);
      if(n===12) {
        const horizontal=x+1<w&&abs(z[i+1]-z[i])>v.threshold;
        const vertical=y+1<h&&abs(z[i+w]-z[i])>v.threshold;
        edges+=Number(horizontal)+Number(vertical);
        if(!horizontal&&!vertical) continue;
        for(let j=0;j<v.stroke;j++) {
          if(horizontal&&x+j<w) color(out,i+j,ink);
          if(vertical&&y+j<h) color(out,i+j*w,ink);
        }
        continue;
      }
      if(z[i]>4.24) continue;
      const a=luma(p,i)/255;
      area++;
      if(n===11) {
        const level=round(a*(v.bands-1));
        levels.add(level);
        const value=level/(v.bands-1);
        error+=abs(value-a);
        color(out,i,[24+230*value,48+183*value,65+119*value]);
      } else if((a<.63&&(x+y)%v.spacing<2)||(a<.32&&(w-x+y)%v.spacing<2)) {
        color(out,i,ink);dark++;inkX+=x+.5-w/2;
      }
    }
    if(n===12) for(let i=0;i<z.length;i++) if(out[i*4]===ink[0]&&out[i*4+1]===ink[1]&&out[i*4+2]===ink[2]) dark++;
    const metrics=n===11?[read('Tone levels',levels.size,'tones',0),read('Tone error',100*error/max(1,area),'%')]:
      n===12?[read('Contour length',edges,'px',0),read('Ink area',dark,'px',0)]:
      [read('Ink coverage',100*dark/max(1,area),'%'),read('Ink center offset',inkX/max(1,dark),'px')];
    return {out,metrics,caption:n===11?'Occupied steps on the motor':n===12?'Depth edges before stroke expansion':'Crosshatch in the deepest shadows'};
  }

  const bayer=[0,8,2,10,12,4,14,6,3,11,1,9,15,7,13,5];
  function planar(f,n) {
    const {w,h,v,metric}=f;
    if(n===16) {
      const angle=t=>t*v.rate/60,held=t=>angle(t-t%v.hold);
      let peak=0;
      for(let i=1;i<=120;i++) peak=max(peak,held(i)-held(i-1));
      const at=held(f.tick),ideal=angle(f.tick);
      f.paint(c=>{
        c.fillStyle='#142c43';c.fillRect(0,0,w,h);
        c.translate(w/2,h/2);c.scale(h/216,h/216);
        function mark(a,start,end,width,color) {
          c.save();c.rotate(a*rad);c.fillStyle=color;
          c.fillRect(-width/2,-end,width,end-start);c.restore();
        }
        for(let i=0;i<60;i++) mark(i*6,i%5?81:74,86,i%5?1:3,'#85b8bb');
        mark(ideal,69,92,5,'white');mark(at,-16,78,6,'#ffb04d');
        c.beginPath();c.arc(0,0,10,0,PI*2);c.fillStyle='#ffdba0';c.fill();
      });
      f.annotate(c=>{
        c.strokeStyle='#ffcf84';c.lineWidth=2;c.beginPath();
        c.arc(w/2,h/2,h*.27,(at-90)*rad,(ideal-90)*rad);c.stroke();
      });
      return report(f,[metric('Largest pose jump',peak,'°'),metric('Current lag',ideal-at,'°')],
        'White timing mark · amber held pose');
    }
    const width=max(4,4*floor(w*.22)),height=max(4,4*floor(h*.1)),left=floor((w-width)/2),top=floor(h*.45);
    const image=f.samplesOnly?null:new ImageData(width,height*2),steps=v.levels-1;
    const samples=new Float32Array(width*4),levels=new Set();
    let error=0,variance=0;
    function tone(i,a) {
      color(image.data,i,[20+234*a,47+181*a,72+101*a]);
    }
    const palette=Array.from({length:v.levels},(_,i)=>(i/steps)**(v.gamma??1));
    for(let y=0;y<height;y++) for(let x=0;x<width;x++) {
      const input=x/(width-1);
      const offset=n===15?v.strength*((bayer[4*(y%4)+x%4]+.5)/16-.5):0;
      const a=n===14?palette.reduce((a,b)=>abs(b-input)<abs(a-input)?b:a):clamp(round(input*steps+offset)/steps);
      levels.add(a);error+=abs(a-input);
      const i=y*width+x;
      if(image) { tone(i,input);tone(i+width*height,a); }
      samples[(y%4)*width+x]=a;
      if(y%4===3&&x%4===3) {
        let sum=0,sq=0;
        for(let r=0;r<4;r++) for(let q=0;q<4;q++) {
          const b=samples[r*width+x-q];sum+=b;sq+=b*b;
        }
        variance+=sq-sum*sum/16;
      }
    }
    f.paint(c=>{
      c.fillStyle='#142c43';c.fillRect(0,0,w,h);
      c.putImageData(image,left,top-height,0,0,width,height);
      c.putImageData(image,left,top-height+6,0,height,width,height);
    });
    f.annotate(c=>inset(f,c,round(w/2)-11,top+12));
    const measure=(...args)=>metric(...args,'measured');
    const mae=measure('Color error',100*error/(width*height),'%',3);
    return report(f,n===14?[mae,measure('Used colors',levels.size,'tones',0)]:
      [measure('Local variance',variance/(width*height),'tone²',5),mae],
      n===14?'Smooth ramp above · palette below':'Smooth ramp above · 4 × 4 thresholds below');
  }
})();
