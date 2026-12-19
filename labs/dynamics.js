// Breakwater experiments. Evaluate directly at the shared tick, in metres and seconds.
(() => {
  'use strict';
  const {sin,cos,PI,hypot,abs,min,max,sqrt,exp,tanh,atan2}=Math;
  const tau=2*PI,g=9.81,clamp=x=>min(1,max(0,x));
  const range=(n,fn)=>Array.from({length:n},(_,i)=>fn(i));
  const control=(key,label,min,max,step,unit='')=>({key,label,min,max,step,unit});
  function row(n,title,question,term,prompt,input,mechanism,limits,controls,pair,time,draw){
    const presets=pair.map(([name,a,b])=>({name,values:{[controls[0].key]:a,[controls[1].key]:b}}));
    const high=[13,15,16].includes(n),wet=n>10;
    const eye=n===3?[3.3,2.8,3.55]:n===14?[1.7,1.32,3.97]:high?[0,5.7,2.3]:wet?[1.6,2.35,5.5]:n===10?[.5,3.1,5]:[1.5,1.9,4.95];
    const target=[0,n===14?.44:wet?.1:n===10?.25:1.25,0];
    window.LabStage.register({
      id:'dynamics-'+String(n).padStart(2,'0'),title,question,terms:[term,'Dynamics'],prompt,input,
      mechanism,limits,controls,presets,pack:'dynamics',revision:1,renderer:'G',duration:4,diagnosticTime:time,
      markers:[{t:0,label:'Start'},{t:time,label:'Compare'},{t:4,label:'End'}]
    },f=>{
      const {s,t,v,metric}=f;
      s.camera({eye,target,fov:38,...f.camera});
      s.clear('#14293b');
      s.light({position:[-3,4,2],power:1.06,fill:.42,rim:.1,shadows:!wet});
      if(!wet){
        s.box([0,-.12,0],[5.8,.24,2.6],'slate');
        s.box([0,-.07,1.3],[5.65,.04,.015],'brass');
      }
      const z=wet?1.58:1;
      s.scaleBar([-2.2,.06,z],[-1.2,.06,z],'1 m');
      const [metrics,caption,...lines]=draw(s,v,t,metric);
      f.annotate(c=>{
        for(const line of lines){
          c.beginPath();
          for(const p of line){const [x,y]=s.project(p);c.lineTo(x,y);}
          c.lineWidth=3;c.strokeStyle='#142234';c.stroke();
          c.lineWidth=1.5;c.strokeStyle='#ffce68';c.stroke();
        }
        c.font='bold 11px sans-serif';
        const width=min(f.w*.65,c.measureText(caption).width+14);
        c.fillStyle='#112232ee';c.fillRect(f.w-width-4,4,width,20);
        c.fillStyle='white';c.fillText(caption,f.w-width+3,18,width-14);
      });
      return {metrics,description:caption+'. '+metrics.map(m=>m.label+' '+m.value.toFixed(m.precision)+' '+m.unit).join(', ')+'.'};
    });
  }

  // Sample once for both the triangle lattice and the diagnostic sections.
  function sheet(s,n,m,point,tint){
    const positions=[],colors=[],indices=[],grid=[];
    for(let j=0;j<=m;j++){
      const line=[];
      for(let i=0;i<=n;i++){
        const p=point(i/n,j/m),k=positions.length/3,r=n+1;
        positions.push(...p);colors.push(...tint(p,i,j));line.push(p);
        if(i&&j)indices.push(k-r-1,k-1,k,k-r-1,k,k-r);
      }
      grid.push(line);
    }
    s.mesh({positions,colors,indices},'#ffffff');
    return grid;
  }
  const mast=-1.7,length=2.85;
  function rig(s){
    s.box([mast,.1,0],[.48,.2,.46],'copper');
    s.rod([mast,.16,0],[mast,2.56,0],.047,'brass');
    s.sphere([mast,2.57,0],.09,'amber');
    for(const y of [.85,1.6,2.35])s.rod([mast,y-.06,0],[mast,y+.06,0],.074,'slate');
  }
  function cloth(s,t,shape,lo=0,hi=1){
    return sheet(s,48,12,(u,w)=>{
      const v=lo+w*(hi-lo);
      return shape(u,v,mast+length*u,2.35-1.5*v,.1*u*sin(9*u-4*t+v));
    },(_,i,j)=>i>=45||j===0||j===12?[.87,.34,.1]:i===42?[.13,.37,.43]:[1,.86,.63]);
  }
  const pull=control('pull','Edge load',5,40,1,'N');
  row(1,'Canvas extension','How far does the hem reach under tension?','Stretch stiffness',
    'Increase stiffness and watch the striped hem retreat.','A load rises over two seconds.',
    'A linear spring extends the horizontal span under the applied load.',
    'Projected strain ignores weave direction and lateral contraction.',
    [control('k','Stretch stiffness',40,240,5,'N/m'),pull],[['Supple',45,25],['Reinforced',220,25]],2,
    (s,v,t,m)=>{
      rig(s);
      const dx=v.pull*clamp(t/2)/v.k;
      const line=cloth(s,t,(u,w,x,y,z)=>[x+u*dx,y-.15*u*u,z])[6];
      const span=line.at(-1)[0]-mast;
      return [[m('Strain',100*(span/length-1),'%'),m('Span',span,'m')],'Loaded span',line];
    });

  row(2,'Bending folds','How tightly can a stiff sail fold?','Bending stiffness',
    'Raise resistance and count the ridges along the gold section.','A travelling fold crosses the mast.',
    'Resistance lengthens the imposed fold wavelength. Turning angles per metre measure bending.',
    'A prescribed sheet omits self-contact and material fatigue.',
    [control('bend','Bend resistance',0,1,.05),control('height','Fold height',.04,.38,.01,'m')],
    [['Pleated',.1,.27],['Broad',.95,.27]],1.6,(s,v,t,m)=>{
      rig(s);
      const line=cloth(s,t,(u,w,x,y)=>[x,y,v.height*min(1,5*u)*sin(tau*u*(4.5-3*v.bend)-3*t+w)])[6];
      let turn=0,arc=0,last;
      for(let i=1;i<line.length;i++){
        const dx=line[i][0]-line[i-1][0],dz=line[i][2]-line[i-1][2],a=atan2(dz,dx);
        if(i>1)turn+=abs(a-last);
        arc+=hypot(dx,dz);last=a;
      }
      return [[m('Mean curvature',turn/arc,'rad/m'),m('Arc length',arc,'m')],'Centre fold section',line];
    });

  row(3,'Gust resonance','When does the tip flutter farthest?','Forced oscillation',
    'Sweep through 1 Hz and compare the tip envelope.','A steady sinusoidal gust drives one bending mode.',
    'The tip response peaks near the natural frequency. Damping limits the peak.',
    'Steady response only, with no transient or feedback into the wind.',
    [control('hz','Gust frequency',.4,2,.05,'Hz'),control('damp','Damping ratio',.1,.6,.025)],
    [['Slow gust',.5,.15],['Resonant',1,.15]],2,(s,v,t,m)=>{
      rig(s);
      const a=1-v.hz**2,b=2*v.hz*v.damp,amp=.19/hypot(a,b);
      const phase=tau*v.hz*t-atan2(b,a);
      const tip=cloth(s,t,(u,w,x,y)=>[x,y+u*u*amp*.45*sin(phase),u*u*amp*.89*sin(phase)])[6].at(-1);
      const end=d=>[tip[0],1.6+.45*d,.89*d];
      return [[m('Tip amplitude',amp*hypot(.45,.89),'m',3),m('Tip depth',tip[2],'m',3)],'Peak-to-peak sweep',[end(-amp),end(amp)]];
    });

  row(4,'Pin release','How soon does the loose corner drop?','Cloth constraints',
    'Release the outer pin earlier and follow the corner.','The mast edge stays sewn in place.',
    'Successive columns begin falling as the release travels toward the mast.',
    'Prescribed drag and a floor clamp replace collision and fabric contact.',
    [control('release','Release time',.2,2.8,.1,'s'),control('peel','Peel speed',.6,4,.1,'m/s')],
    [['Early',.9,2],['Late',1.8,2]],2,(s,v,t,m)=>{
      rig(s);
      const grid=cloth(s,t,(u,w,x,y,z)=>{
        const age=max(0,t-v.release-(1-u)*length/v.peel);
        const drop=2.2*u*(1-exp(-age*age*v.peel));
        return [x-.45*drop,max(.05,y-drop),z*(1-u)+.2*drop];
      });
      const start=[mast+length,2.35,0],tip=grid[0].at(-1);
      s.rod(start,[start[0],2.35,-.85],.04,'brass');
      s.rod([start[0],0,-.85],[start[0],2.35,-.85],.035,'slate');
      return [[m('Free edge drop',2.35-tip[1],'m',3),m('Hem height',grid.at(-1).at(-1)[1],'m')],'Released corner',[start,tip]];
    });

  row(5,'Seam failure','How far does a tear propagate?','Breakable constraints',
    'Raise the threshold until the seam holds.','Tension increases from the outer edge inward.',
    'Each stitch opens once its local load exceeds the threshold. The lower panel sags as links fail.',
    'One-way failure on a fixed seam excludes stress redistribution.',
    [control('limit','Tear threshold',5,55,1,'N'),pull],[['Worn thread',9,35],['Heavy thread',29,35]],2,
    (s,v,t,m)=>{
      rig(s);
      const force=v.pull*clamp(t/2);
      const broken=range(12,i=>force*(i+1)/12>v.limit).filter(Boolean).length;
      const top=cloth(s,t,(u,w,x,y,z)=>[x,y,z],0,.5)[12];
      const lower=cloth(s,t,(u,w,x,y,z)=>{
        const gap=max(0,u-1+broken/12);
        return [x-.3*gap,y-.8*gap,z+.35*gap];
      },.5,1)[0];
      for(let i=1;i<=12-broken;i++)s.sphere(top[4*i],.038,'brass');
      return [[m('Broken links',broken,'',0),m('Edge gap',top[48][1]-lower[48][1],'m')],'Seam edges',top,lower];
    });


  // Masonry. Blocks share a fixed impact origin and a finite propagation speed.
  const impulse=control('kick','Impact impulse',3,24,1,'N·s');
  const block=i=>i%3===0?'#a6b1ab':i%3===1?'#ece2cc':'#c2d0ca';
  row(6,'Masonry impact','How much wall breaks away?','Impulse fracture',
    'Raise the impulse and compare the breached area.','A striker hits the centre at 0.5 s.',
    'Impulse decays with distance. Freed stones follow gravity after the stress front arrives.',
    'Independent blocks stop at floor height and may overlap. No secondary impacts.',
    [impulse,control('bond','Bond impulse',1,10,.5,'N·s')],[['Tap',7,5],['Blow',19,5]],1.2,
    (s,v,t,m)=>{
      let count=0,reach=0;
      for(let j=0;j<5;j++)for(let i=0;i<7;i++){
        const x=(i-3)*.49,y=.22+j*.44,r=hypot(x,y-1.1);
        const age=t-.5-r/4,excess=v.kick*exp(-1.1*r)-v.bond;
        const loose=age>=0&&excess>0;
        const z=loose?min(.95,age*(.7+.13*excess)):0;
        const floor=max(.22,y+.5*z-g*age*age/2);
        if(loose){count++;reach=max(reach,z);}
        s.box([x*(1+.42*z),loose?floor:y,z],[.47,.42,.36],loose?'copper':block(i+j),[0,x*z*.6,0]);
      }
      s.sphere([0,1.1,min(-.34,-1.5+2.32*t)],.16,'amber');
      const r=max(0,min((t-.5)*4,Math.log(v.kick/v.bond)/1.1));
      return [[m('Detached blocks',count,'',0),m('Forward travel',reach,'m')],'Failure radius',
        range(65,i=>[r*cos(tau*i/64),1.1+r*sin(tau*i/64),.19])];
    });

  row(7,'Branching cracks','Where does the main split fork?','Bond strength distribution',
    'Widen the strength spread and inspect the side cracks.','A wedge drives a central split from the base.',
    'Each course has two side bonds drawn from fixed strength ranks. Weak bonds open lateral fissures.',
    'A small prescribed bond network excludes stress transfer between branches.',
    [control('spread','Strength spread',0,9,.5,'N·s'),impulse],[['Uniform',1,9],['Mixed',8,9]],2,
    (s,v,t,m)=>{
      const load=v.kick*clamp(t/2),lines=[];
      let opened=0;
      s.box([0,1.1,-.22],[3.52,2.2,.1],'slate');
      for(let j=0;j<5;j++){
        const y=.22+.44*j,drive=load-.75*j;
        for(const d of [-1,1]){
          const rank=(d===1?[.85,-.25,.7,.95,-.5]:[.15,.9,-.3,.55,.8])[j];
          const excess=drive-(11-v.spread*rank);
          const gap=.105*clamp(excess/2),split=.12*clamp((drive-2)/6);
          const x=split+.075*d*sin(4*j)*clamp(split/.08);
          const seam=.81+.11*cos(3*j+d);
          if(gap>0){
            opened+=gap;
            lines.push([[d*x,y-.21,.2],[d*(seam+x),y-.21,.2],[d*(seam+x),y+.21,.2]]);
          }
          s.box([d*(x+seam/2),y,0],[seam-.01,.43,.34],block(j+1));
          s.box([d*(x+seam+gap+.42),y,-gap],[.83,.43,.34],gap?'copper':block(j));
        }
      }
      return [[m('Branches',lines.length,'',0),m('Total opening',opened*100,'cm')],'Failed side bonds',...lines];
    });

  row(8,'Arch collapse','When does the keystone start falling?','Structural support',
    'Withdraw the left pier and trace the loss of support.','The pier starts sliding away at 0.4 s.',
    'After 35 cm of clearance, each stone delays the failure front by one bond interval.',
    'A timed chain replaces force balance. Fallen blocks can overlap.',
    [control('speed','Removal speed',.25,2,.05,'m/s'),control('delay','Bond delay',.04,.22,.01,'s')],
    [['Slow withdrawal',.3,.1],['Fast withdrawal',1.65,.1]],1.7,
    (s,v,t,m)=>{
      const travel=min(.9,max(0,t-.4)*v.speed),delay=.35/v.speed+5*v.delay;
      for(const d of [-1,1])s.box([1.15*d-(d<0?travel:0),.53,0],[.46,1.06,.66],'copper');
      const trace=[];
      let fallen=0;
      for(let i=0;i<11;i++){
        const a=PI*(i+.5)/11,age=max(0,t-.4-.35/v.speed-i*v.delay);
        const x=-1.15*cos(a)-.25*min(age,1),y=max(.25,1.06+1.15*sin(a)-g*age*age/2);
        if(age>0)fallen++;
        const z=.24*min(age,1);
        s.box([x,y,z],[.318,.4,.6],i===5?'amber':block(i),[0,0,PI/2-a+min(age,1)]);
        trace.push([x,y,z+.31]);
      }
      return [[m('Collapse delay',delay,'s',3),m('Falling or down',fallen,'',0)],'Predicted delay to keystone',trace];
    });

  row(9,'Rubble rebound','How high is the second bounce?','Restitution',
    'Change the rebound ratio and follow successive apexes.','A rounded stone drops from rest.',
    'Each impact reverses vertical velocity and scales it by restitution. The arc shows two rebounds.',
    'Point contact with a rigid floor, without spin or air drag. Apexes are predicted from launch.',
    [control('e','Restitution',.2,.9,.05),control('height','Drop height',.6,2.3,.1,'m')],
    [['Soft',.35,2],['Lively',.85,2]],1.1,(s,v,t,m)=>{
      const fall=sqrt(2*v.height/g);
      function position(time){
        let h=v.height,dt=time-fall;
        if(dt<0)h-=g*time*time/2;
        else{
          let speed=g*fall*v.e;
          while(speed>.01&&dt>=2*speed/g){dt-=2*speed/g;speed*=v.e;}
          h=speed>.01?speed*dt-g*dt*dt/2:0;
        }
        return [-1.65+.92*time,.2+h,0];
      }
      const p=position(t),apex=fall*(1+2*v.e+v.e**2);
      s.sphere(p,.2,'amber');
      s.rod([p[0],p[1],-.21],[p[0],p[1],.21],.073,'brass');
      const trail=range(101,i=>position(i*(apex+fall*v.e**2)/100));
      return [[m('Second apex',position(apex)[1]-.2,'m',3),m('Clearance',p[1]-.2,'m')],'Predicted rebound path',trail];
    });

  row(10,'Sliding fragments','How much room does rubble need to stop?','Sliding friction',
    'Increase friction and compare the three skid marks.','Three chips launch together at staggered speeds.',
    'Constant friction decelerates each chip to rest. The gold line predicts the longest slide.',
    'Flat dry contact with no rolling, drag or fragment collisions.',
    [control('mu','Friction coefficient',.2,.9,.05),control('speed','Launch speed',1,4,.1,'m/s')],
    [['Polished',.2,4],['Rough',.8,4]],1,(s,v,t,m)=>{
      const a=v.mu*g,start=-2;
      const slides=range(3,i=>{
        const speed=v.speed*(1-.16*i),dt=min(t,speed/a),dx=dt*(speed-a*dt/2),z=(i-1)*.66;
        if(dx>0)s.box([start+dx/2,.008,z],[dx,.014,.115],'brass',undefined,0);
        s.box([start+dx,.16,z],[.42,.32,.37],i?'chalk':'amber',[0,.14*i,0]);
        return dx;
      });
      const stop=v.speed**2/(2*a);
      return [[m('Stopping distance',stop,'m'),m('Mean travel',slides.reduce((a,b)=>a+b)/3,'m')],
        'Lead chip stopping distance',[[start,.03,-.95],[start+stop,.03,-.95]]];
    });


  // Water samples span a 5.6 m by 3.6 m tank. The centre row runs along X.
  function basin(s,height,tint,n=72,rows=32){
    const grid=sheet(s,n,rows,(u,v)=>{
      const x=5.6*(u-.5),z=3.6*(v-.5);
      return [x,height(x,z),z];
    },tint||(([,y])=>[.09+y*.2,.5+y*.9,.65+y*.85]));
    for(const d of [-1,1]){
      s.box([2.85*d,-.12,0],[.11,.46,3.78],'slate');
      s.box([0,-.17,1.85*d],[5.8,.38,.1],'copper');
      s.rod([2.66*d,-.2,-1.59],[2.66*d,.46,-1.59],.042,'brass');
    }
    return grid;
  }
  const wave=control('lambda','Wavelength',1.2,3,.1,'m');
  row(11,'Sharp crests','How steep does the wave face get?','Wave steepness',
    'Increase steepness and inspect the steepest orange segment.','A periodic wave train moves to the right.',
    'A second harmonic narrows the crest. The steepest adjacent pair gives rise over run.',
    'A truncated wave profile omits breaking and spray.',
    [control('steep','Steepness',.1,.8,.05),wave],[['Swell',.2,2.5],['Peaked',.75,2.5]],1.6,
    (s,v,t,m)=>{
      const k=tau/v.lambda;
      const line=basin(s,(x,z)=>{
        const a=k*x-sqrt(g*k)*t+.35*z;
        return v.steep/k*(cos(a)+.5*v.steep*cos(2*a));
      },null,112,24)[12];
      let slope=0,at=0;
      for(let i=1;i<line.length;i++){
        const d=abs(line[i][1]-line[i-1][1])/(line[i][0]-line[i-1][0]);
        if(d>slope){slope=d;at=i;}
      }
      const p=line[at],q=line[at-1];
      s.sphere(p,.062,'amber');
      return [[m('Maximum slope',slope,'m/m',3),m('Centre level',line[56][1],'m',3)],'Steepest centre segment',line,[p,[p[0],q[1],0],q]];
    });

  row(12,'Wave transit','How does depth affect crest travel?','Wave dispersion',
    'Deepen the basin and track the marked crest.','A marked crest starts at the left gauge.',
    'Linear gravity wave speed depends on depth and wavelength. At the right gauge the marker moves to the next crest one wavelength behind.',
    'Vertical relief is exaggerated. Constant depth with no reflection or current.',
    [control('depth','Water depth',.05,1.5,.05,'m'),wave],[['Shoal',.05,2.6],['Channel',1.2,2.6]],2,
    (s,v,t,m)=>{
      const k=tau/v.lambda,c=sqrt(g*tanh(k*v.depth)/k),crest=-2.5+c*t;
      const x=crest-max(0,Math.ceil((crest-2.5)/v.lambda))*v.lambda;
      const level=a=>.12*cos(k*(a-crest));
      basin(s,level);
      s.rod([x,.125,-1.45],[x,.125,1.45],.03,'amber');
      return [[m('Phase speed',c,'m/s',3),m('Crest travel',c*t,'m')],'Marked crest across tank',
        [[x,.16,-1.45],[x,.16,1.45]]];
    });

  row(13,'Ripple interference','How far apart are the nearest quiet bands?','Wave interference',
    'Spread the sources and compare the first two dark bands.','Two synchronized point sources emit circular ripples.',
    'Opposite phases cancel when the path difference is half a wavelength. Measure across the front transect.',
    'Equal amplitudes without radial decay. Colour encodes the interference envelope.',
    [control('gap','Source separation',.9,3,.1,'m'),control('lambda','Wavelength',.4,.8,.05,'m')],
    [['Close pair',1,.65],['Wide pair',2.7,.65]],1.6,(s,v,t,m)=>{
      const d=v.gap/2,k=tau/v.lambda;
      const path=(x,z)=>hypot(x+d,z)-hypot(x-d,z);
      const amplitude=(x,z)=>abs(cos(k*path(x,z)/2));
      const grid=basin(s,(x,z)=>.065*(cos(k*hypot(x+d,z)-8*t)+cos(k*hypot(x-d,z)-8*t)),
        ([x,,z])=>{const a=amplitude(x,z);return [.08+.3*a,.18+.6*a,.27+.62*a];},96,48);
      for(const x of [-d,d])s.sphere([x,.12,0],.106,'amber');
      const section=grid[36];
      const i=section.findIndex(([x,,z])=>path(x,z)>=v.lambda/2);
      const [a,,z]=section[i-1],[b]=section[i];
      const x=a+(b-a)*(v.lambda/2-path(a,z))/(path(b,z)-path(a,z));
      return [[m('Node spacing',2*x,'m',3),m('Midpoint level',grid[24][48][1],'m',3)],'First cancellation pair',
        [[-x,.18,z-.12],[-x,.18,z],[x,.18,z],[x,.18,z-.12]]];
    });

  // Box pontoon. Every fitting is local to the keel.
  function boat(s,keel,size){
    s.group(keel,[0,0,0],()=>{
      const part=(p,d,mat)=>s.box(p.map(a=>a*size),d.map(a=>a*size),mat);
      part([0,.33,0],[2,.66,1],'copper');
      part([0,.65,0],[2.08,.09,1.08],'brass');
      part([-.22,.88,0],[.86,.4,.78],'chalk');
      part([-.22,1.09,0],[.97,.07,.9],'slate');
      for(const x of [-.43,-.05])part([x,.92,.395],[.29,.19,.02],'slate');
      for(const x of [-.93,.93])part([x,.34,.504],[.065,.6,.019],'chalk');
      for(let i=0;i<5;i++)part([.93,.14+i*.1,.52],[.13,.033,.02],'amber');
    });
  }
  row(14,'Ballast and draft','How much hull stays above water?','Buoyancy',
    'Load ballast and compare the exposed graduation marks.','An empty 300 kg pontoon takes on ballast over two seconds.',
    'Displaced mass equals vessel mass. Each mark on the bow represents 10 cm.',
    'Static equilibrium for a rectangular hull, ignoring pitch, heave and flooding.',
    [control('load','Ballast',0,700,25,'kg'),control('rho','Liquid density',850,1250,25,'kg/m³')],
    [['Light',50,1000],['Loaded',700,1000]],2,(s,v,t,m)=>{
      const draft=(300+v.load*clamp(t/2))/(2*v.rho);
      basin(s,()=>0,null,18,12);
      boat(s,[0,-draft,0],1);
      return [[m('Draft',draft,'m',3),m('Freeboard',.66-draft,'m',3)],'Waterline to keel',
        [[1.06,0,.55],[1.22,0,.55],[1.22,-draft,.55],[1.06,-draft,.55]]];
    });

  // Batch low-poly markers into one draw, including the facets below the waterline.
  function beads(s,points,mat){
    const positions=[],indices=[];
    for(const [x,y,z,r] of points){
      const a=positions.length/3;
      positions.push(x,y+r,z,x,y-r,z,x+r,y,z,x,y,z+r,x-r,y,z,x,y,z-r);
      for(let i=0;i<4;i++){
        const b=a+2+i,c=a+2+(i+1)%4;
        indices.push(a,c,b,a+1,b,c);
      }
    }
    if(indices.length)s.mesh({positions,indices},mat);
  }
  row(15,'Dye advection','Where does the dye cloud travel?','Advection',
    'Speed up the current and compare the plume centres.','A dye bolus enters a sheared current at the left.',
    'Paired tracers follow faster and slower streamlines. Their mean position gives the centroid. The leading edge is measured from the inlet.',
    'Prescribed flow with no turbulent mixing or boundary collisions.',
    [control('speed','Current speed',.15,.95,.05,'m/s'),control('shear','Velocity gradient',0,.6,.05,'1/s')],
    [['Slack',.2,.4],['Swift',.9,.4]],3,(s,v,t,m)=>{
      basin(s,(x,z)=>.024*sin(10*(x-v.speed*t)+4*z),null,48,16);
      const points=range(180,i=>{
        const r=sqrt((i+.5)/180),a=i*2.4,z=.36*r*sin(a);
        const x=-2.25+.25*r*cos(a)+(v.speed+v.shear*z)*t;
        return [x,.043,z,.056];
      });
      beads(s,points,'amber');
      const mean=fn=>points.reduce((sum,p)=>sum+fn(p),0)/points.length;
      const x=mean(p=>p[0]),drift=mean(([,,z])=>(v.speed+v.shear*z)*t);
      return [[m('Centroid drift',drift,'m',3),m('Leading edge',max(...points.map(p=>p[0]))+2.25,'m',3)],
        'Dye centre and drift',[[x-drift,.1,0],[x,.1,0]],[[x,.1,-.5],[x,.1,.5]]];
    });

  row(16,'Wake persistence','How long a trail survives behind the boat?','Foam lifetime',
    'Extend lifetime and inspect the oldest surviving foam.','A survey launch sheds a pair of foam patches every 1/30 s.',
    'Foam spreads sideways and shrinks with age. Trail length runs from the stern to the oldest live pair.',
    'Age cutoff with fixed lateral spread, ignoring wind and ambient flow.',
    [control('life','Foam lifetime',.3,3,.1,'s'),control('speed','Boat speed',.4,1,.05,'m/s')],
    [['Quick fade',.6,.95],['Lingering',2.7,.95]],3,(s,v,t,m)=>{
      const stern=-2.33+t*v.speed;
      basin(s,(x,z)=>.021*cos(9*x+2*z-4*t),null,48,16);
      boat(s,[stern+.4,-.11,0],.4);
      const foam=[];
      for(let i=0;i<=Math.floor(t*30);i++){
        const age=t-i/30;
        if(Math.round(age*60)>=Math.round(v.life*60))continue;
        for(const d of [-1,1]){
          const z=d*(.155+.33*age+.036*sin(i*3));
          foam.push([stern-age*v.speed,.035,z,.087*(1-.75*age/v.life)]);
        }
      }
      beads(s,foam,'chalk');
      const tail=foam[0][0];
      return [[m('Trail length',stern-tail,'m'),m('Live patches',foam.length,'',0)],
        'Oldest foam to stern',[[tail,.1,foam[0][2]],[tail,.1,0],[stern,.1,0]]];
    });
})();
