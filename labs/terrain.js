// Basalt catchment. One grid unit is 10 cm. All models are evaluated from the
// initial field at the requested tick, so a seek never inherits the other side.
(() => {
  'use strict';
  const {sin,cos,PI,abs,hypot,exp,min,max,floor,round,sqrt,atan2,tan}=Math;
  const rad=PI/180, step=.1, W=49,H=33,N=W*H;
  const x=i=>(i%W-24)*step,z=i=>(floor(i/W)-16)*step;
  const at=(a,b)=>round(10*a)+24+(round(10*b)+16)*W;
  const grid=fn=>Float64Array.from({length:N},(_,i)=>fn(x(i),z(i),i));
  const sum=a=>a.reduce((n,v)=>n+v,0);
  // The perimeter samples own half cells, corner samples own quarter cells.
  const footprint=grid((a,b,i)=>step**2*(i%W===0||i%W===48 ? .5 : 1)*(i<W||i>=N-W ? .5 : 1));
  const integrate=values=>values.reduce((n,v,i)=>n+v*footprint[i],0);
  const area=4.8*3.2;
  const clamp=v=>max(0,min(1,v));
  const blend=(a,b,t)=>a.map((c,i)=>c+clamp(t)*(b[i]-c));
  const slate=[.18,.28,.37], chalk=[.94,.95,.87], moss=[.27,.72,.37],
    gold=[1,.59,.17], pool=[.08,.72,.89], stone=h=>blend(slate,[.68,.62,.48],h/1.5);
  const hill=(a,b)=>exp(-a*a-b*b);
  const massif=(a,b)=>.19+.99*hill((a+.8)/.94,(b+.21)/.88)+
    .75*hill((a-1.05)/.78,(b+.52)/.84)+.14*cos(4*a+2*b)*cos(3*b)+.09*sin(6*b+2*a);
  const control=(key,label,min,max,step,unit='')=>({key,label,min,max,step,unit});
  function row(n,title,question,term,prompt,input,mechanism,limits,controls,pair,model) {
    const presets=pair.map(([name,a,b])=>({name,values:{[controls[0].key]:a,[controls[1].key]:b}}));
    window.LabStage.register({
      id:'terrain-'+String(n).padStart(2,'0'),pack:'terrain',renderer:'G',revision:1,
      title,question,terms:[term,'Procedural terrain'],prompt,input,mechanism,limits,controls,presets,
      duration:4,diagnosticTime:4,markers:[{t:0,label:'Initial'},{t:2,label:'Halfway'},{t:4,label:'Survey'}]
    },f=>{
      const {s,v,t,metric}=f;
      const eye=n===14?[0,1.35,6.25]:n===15?[1.3,2.2,6.8]:n===13?[2.1,2.9,6.4]:
        [6,7,8,11,12,16].includes(n)?[.01,6.45,2.6]:[2.15,4,6.05];
      s.camera({eye,target:[0,n===13?.9:.52,0],fov:38,...f.camera});
      s.light({position:[-3,4,1.5],power:1.03,fill:.44,rim:.08});
      s.clear('#142538');
      s.scaleBar([-2.35,.05,1.63],[-1.35,.05,1.63],'1 m');
      const [metrics,caption,profile]=model(f,v,t/4,metric);
      f.annotate(c=>{
        const w=f.w*.46;
        c.translate(f.w-w-6,f.h-6);
        c.fillStyle='rgba(9,24,39,.94)';c.fillRect(-5,profile?-46:-19,w+10,25+(profile?27:0));
        c.fillStyle='#fff';c.font='11px sans-serif';c.fillText(caption,0,profile?-32:-5,w);
        if(profile) {
          // Fixed axes on both sides keep a uniform change in height visible.
          const [lo,hi,unit]=({3:[-1.6,1.6,'m'],6:[0,.4,'m'],8:[0,area,'m²'],
            10:[0,90,'°'],13:[0,12,'m²']})[n]||[-.2,2,'m'];
          c.font='9px sans-serif';
          c.fillText(hi+' '+unit,0,-20,34); c.fillText(lo+' '+unit,0,-3,34);
          c.beginPath();
          profile.forEach((a,i)=>c.lineTo(36+(w-36)*i/max(1,profile.length-1),-3-23*clamp((a-lo)/(hi-lo))));
          if(profile.length===1)c.lineTo(38,-3-23*clamp((profile[0]-lo)/(hi-lo)));
          c.lineWidth=1.5;c.strokeStyle='#ffbf68';c.stroke();
        }
      });
      return {metrics,description:caption+'. '+metrics.map(m=>m.label+' '+
        (m.value===null?'unavailable':m.value.toFixed(m.precision)+' '+m.unit)).join(', ')+'.'};
    });
  }

  function mesh() {
    const positions=[],colors=[],indices=[];
    function vertex(p,c) {positions.push(...p);colors.push(...c);return positions.length/3-1;}
    function quad(a,b,c,d,color) {
      const i=vertex(a,color);vertex(b,color);vertex(c,color);vertex(d,color);
      indices.push(i,i+1,i+2,i,i+2,i+3);
    }
    return {vertex,quad,indices,draw(s,mat='#ffffff'){if(indices.length)s.mesh({positions,colors,indices},mat);}};
  }
  const point=(h,i,dy=0)=>[x(i),h[i]+dy,z(i)];
  // Duplicate rim vertices for hard normals on the sawn sides.
  function terrain(s,h,tint=stone,stride=1) {
    const m=mesh();
    for(let j=0;j<H;j+=stride) for(let a=0;a<W;a+=stride) {
      const i=j*W+a,k=m.vertex(point(h,i),tint(h[i],i)),r=48/stride+1;
      if(a&&j)m.indices.push(k-r-1,k-1,k,k-r-1,k,k-r);
    }
    function rim(i,j) {
      m.quad(point(h,i),point(h,j),[x(j),-.13,z(j)],[x(i),-.13,z(i)],slate);
    }
    for(let i=0;i<48;i+=stride){rim(i,i+stride);rim(N-1-i,N-1-i-stride);}
    for(let i=0;i<32;i+=stride){rim(i*W,(i+stride)*W);rim(N-1-i*W,N-1-(i+stride)*W);}
    m.draw(s);
  }
  function trace(f,points,color='#ffbc58') {
    f.annotate(c=>{
      c.beginPath();
      for(const p of points){const [a,b]=f.s.project(p);c.lineTo(a,b);}
      c.strokeStyle='#112133';c.lineWidth=3.5;c.stroke();c.strokeStyle=color;c.lineWidth=1.75;c.stroke();
    });
  }
  function section(f,h,values=h) {
    trace(f,Array.from({length:W},(_,i)=>point(h,16*W+i)));
    return values.slice(16*W,17*W);
  }
  function slope(h,i) {
    const a=i-(i%W>0),b=i+(i%W<48),c=i-W*(i>=W),d=i+W*(i<N-W);
    return hypot((h[b]-h[a])/(b-a),(h[d]-h[c])*W/(d-c))/step;
  }
  function neighbors(i,visit) {
    if(i%W)visit(i-1);
    if(i%W<48)visit(i+1);
    if(i>=W)visit(i-W);
    if(i<N-W)visit(i+W);
  }

  // Seeded lattice value noise with smooth interpolation, fixed for a survey.
  function noise(seed) {
    const hash=(i,j)=>{
      let n=Math.imul(i,374761393)+Math.imul(j,668265263)+seed;
      n=Math.imul(n^(n>>>13),1274126177);
      return ((n^(n>>>16))>>>0)/2147483648-1;
    };
    const smooth=v=>v*v*(3-2*v);
    return (a,b)=>{
      const i=floor(a),j=floor(b),u=smooth(a-i),v=smooth(b-j);
      const line=k=>hash(i,k)*(1-u)+hash(i+1,k)*u;
      return line(j)*(1-v)+line(j+1)*v;
    };
  }
  const relief=control('relief','Relief',.1,.6,.05,'m');
  row(1,'Ridge frequency','How many crests fit across one survey line?','Noise frequency',
    'Increase frequency and count the peaks along the amber cut.','A fixed noise field contracts across the plot.',
    'Shorter wavelengths crowd more ridges into the same distance. Relief changes their height.',
    'Directional wave noise with lattice perturbations. The transect samples every 10 cm.',
    [control('frequency','Noise frequency',.5,3,.25,'cycles/m'),relief],
    [['Rolling',.75,.45],['Crowded',2.5,.45]],(f,v,p,m)=>{
      const field=noise(f.seed),k=v.frequency*(.5+.5*p);
      const h=grid((a,b)=>.68+v.relief*(.8*cos(2*PI*k*a+field(a,b)+2*b)+.2*field(k*a,k*b)));
      terrain(f.s,h);
      const cut=section(f,h),peaks=cut.filter((y,i)=>y>cut[i-1]&&y>=cut[i+1]);
      return [[m('Peaks per transect',peaks.length,'peaks',0),m('Vertical range',max(...cut)-min(...cut),'m',3)],'4.8 m crest transect',cut];
    });

  row(2,'Crag detail','How steep do the smallest crags become?','Fractal noise',
    'Raise gain, then remove the finest octaves.','Noise bands enter from coarse to fine.',
    'Each band doubles frequency and multiplies amplitude by gain. Small height changes can create steep faces.',
    'Five bands at most. RMS uses central differences with one-sided edges.',
    [control('gain','Octave gain',.1,.85,.05),control('bands','Octaves',2,5,1)],
    [['Soft',.2,5],['Broken',.8,5]],(f,v,p,m)=>{
      const field=noise(f.seed);
      const h=grid((a,b)=>{
        let y=.84;
        for(let i=0;i<v.bands;i++){
          const k=.3*2**i;
          y+=.34*v.gain**i*clamp(1+p*(v.bands-1)-i)*field(7*i+k*a,2.3+k*b);
        }
        return y;
      });
      const g=h.map((_,i)=>slope(h,i));
      terrain(f.s,h,(y,i)=>blend(stone(y),chalk,g[i]/4));
      return [[m('RMS slope',sqrt(sum(g.map(a=>a*a))/N),'m/m',3),m('Steepest slope',max(...g),'m/m',3)],'Crag heights on the cut',section(f,h)];
    });

  row(3,'Bent spine','How far does a warped ridge wander?','Domain warping',
    'Increase warp and follow the spine from west to east.','The straight ridge bends into a sine wave.',
    'Offsetting the sampling coordinates lengthens the crest without moving its endpoints.',
    'Length follows the highest grid vertex in each column. Quantization adds small steps.',
    [control('warp','Domain warp',.1,1.1,.05,'m'),control('waves','Bends',1,4,1,'cycles')],
    [['Gentle',.15,2],['Folded',.95,2]],(f,v,p,m)=>{
      const h=grid((a,b)=>.13+1.13*hill((b-p*v.warp*sin(PI*v.waves*a/2.4))/.42,0));
      const crest=[];
      let length=0;
      for(let i=0;i<W;i++) {
        let k=i;
        for(let j=i;j<N;j+=W)if(h[j]>h[k])k=j;
        if(i) length+=hypot(step,z(k)-crest[i-1][2]);
        crest.push(point(h,k));
      }
      terrain(f.s,h,y=>blend(slate,gold,y**4/2.5));trace(f,crest);
      return [[m('Path sinuosity',length/4.8,'×',3),m('Crest length',length,'m')],'Crest offset in plan',crest.map(a=>a[2])];
    });

  row(4,'Basalt terraces','When do neighboring ledges merge?','Terracing',
    'Widen the interval and count the surviving shelves.','The outcrop rises in fixed height steps.',
    'Quantizing elevation groups neighboring samples into shelves. Uplift adds more levels.',
    'A sampled height field joins adjacent shelves with short ramps.',
    [control('interval','Terrace interval',.05,.45,.05,'m'),control('uplift','Uplift',.6,1.6,.1,'×')],
    [['Thin strata',.1,1],['High steps',.35,1]],(f,v,p,m)=>{
      const h=grid((a,b)=>.08+v.interval*floor((.4+.6*p)*v.uplift*max(0,massif(a,b))/v.interval));
      terrain(f.s,h,y=>blend(stone(y),gold,.17*(round((y-.08)/v.interval)%2)));
      return [[m('Distinct levels',new Set(h).size,'levels',0),m('Top shelf',max(...h),'m',3)],'Shelf elevations',section(f,h)];
    });

  row(5,'Scree settlement','How much rock slips before a slope holds?','Thermal erosion',
    'Lower the repose angle and watch amber deposits spread.','A sharp cone relaxes in simultaneous passes.',
    'Each unstable sample gives material to its steepest lower neighbor. A higher angle allows steeper slopes.',
    'Four neighbors with closed edges. Transport counts repeated moves, without grain dynamics.',
    [control('angle','Repose angle',8,65,1,'°'),control('passes','Relaxation passes',4,60,2)],
    [['Loose',12,40],['Locked',55,40]],(f,v,p,m)=>{
      const initial=grid((a,b)=>.14+max(0,1.58-1.32*hypot(a+.24,b))+.35*hill((a-1)/.5,b/.45));
      const h=initial.slice(),limit=step*tan(v.angle*rad),change=new Float64Array(N);
      let moved=0;
      for(let n=0;n<round(v.passes*p);n++){
        change.fill(0);
        for(let i=0;i<N;i++) {
          let k=i;
          neighbors(i,j=>{if(h[j]<h[k])k=j;});
          const d=.22*max(0,h[i]-h[k]-limit)*min(footprint[i],footprint[k]);
          change[i]-=d/footprint[i];change[k]+=d/footprint[k];moved+=d;
        }
        for(let i=0;i<N;i++)h[i]+=change[i];
      }
      terrain(f.s,h,(y,i)=>blend(stone(y),gold,(y-initial[i])*7));
      return [[m('Transported volume',moved,'m³',3),m('Summit',max(...h),'m',3)],'Amber marks deposited rock',section(f,h)];
    });

  // D8 catchment. Strict descent ensures every upstream contribution arrives
  // before its receiver is processed, even when two source heights coincide.
  function drainage(h) {
    const flow=footprint.slice(),next=new Int32Array(N).fill(-1);
    const order=Array.from(h.keys()).sort((a,b)=>h[b]-h[a]);
    for(const i of order) {
      let best=0;
      for(let a=-1;a<=1;a++)for(let b=-1;b<=1;b++){
        const j=i+a+b*W;
        if(i%W+a<0||i%W+a>=W||j<0||j>=N||j===i)continue;
        const g=(h[i]-h[j])/hypot(a,b);
        if(g>best){next[i]=j;best=g;}
      }
      if(next[i]>=0)flow[next[i]]+=flow[i];
    }
    return {next,flow};
  }
  const valley=(a,b)=>.55+.24*(1.6-b)+.13*abs(a-.33*sin(3*b))+
    .085*cos(5*a+1.7*b)+.045*sin(7*a-3*b);
  row(6,'Runoff incision','Where does runoff cut deepest?','Hydraulic erosion',
    'Raise erosion rate and inspect the brightest channels.','Rain cuts into a fixed drainage network.',
    'Depth increases with runoff and upstream area. Concentrating runoff narrows the deeply eroded region.',
    'One drainage pass with a resistant bed below 40 cm of soil. No sediment redeposition or rerouting.',
    [control('rate','Runoff erosion rate',.02,.4,.02,'m'),control('focus','Flow exponent',.2,1.6,.1)],
    [['Shallow',.06,.6],['Incised',.36,.6]],(f,v,p,m)=>{
      const base=grid(valley),{flow}=drainage(base);
      const cut=flow.map(q=>min(.4,p*v.rate*q**v.focus));
      const h=base.map((y,i)=>y-cut[i]);
      terrain(f.s,h,(y,i)=>blend(stone(y),pool,cut[i]*4));
      return [[m('Maximum cut depth',max(...cut),'m',3),m('Removed volume',integrate(cut),'m³',3)],'Cyan marks incision across cut',section(f,h,cut)];
    });

  row(7,'Filling hollows','When does water reach the saddle?','Flooding',
    'Extend the rain until the two pools meet.','Rain accumulates in a sealed double basin.',
    'Find one water level whose submerged columns hold the rain volume. Harder rain fills more columns.',
    'Instant equilibration through connected groundwater. No infiltration, evaporation or spill at the boundaries.',
    [control('minutes','Rain duration',2,60,2,'min'),control('rain','Rain rate',1,8,1,'mm/min')],
    [['Shower',6,4],['Storm',52,4]],(f,v,p,m)=>{
      const h=grid((a,b)=>.15+.29*(abs(a)-1)**2+.48*b*b+.05*sin(4*a+b));
      const volume=p*v.rain*v.minutes*area/1000;
      let lo=min(...h),hi=max(...h)+1;
      for(let k=0;k<22;k++){
        const level=(lo+hi)/2;
        let fill=0;for(let i=0;i<N;i++)fill+=max(0,level-h[i])*footprint[i];
        if(fill<volume)lo=level;else hi=level;
      }
      if(f.gpu){
        terrain(f.s,h);
        if(volume)f.s.box([0,lo-.01,0],[4.8,.02,3.2],{color:'#31b8dc',roughness:.22},undefined,0);
      }else{
        // The diagram has no depth attachment. Color the same submerged
        // samples used by the area integral and lift only those to the waterline.
        terrain(f.s,h.map(y=>max(lo,y)),(y,i)=>h[i]<lo?pool:stone(y));
      }
      trace(f,[[-2.4,lo,0],[2.4,lo,0]],'#63ebff');
      return [[m('Flooded area',integrate(h.map(y=>+(y<lo))),'m²'),m('Water level',lo,'m',3)],'Water line and basin floor',section(f,h)];
    });

  row(8,'Tributary network','Which tributaries reach the main stream?','Flow accumulation',
    'Lower the drainage threshold to include small streams.','The contributing area grows from a fraction to full runoff.',
    'Trace each sample downhill to its steepest neighbor. More crossfall changes which channels collect the water.',
    'Eight possible flow directions. Local sinks retain water. Width is a display cue.',
    [control('threshold','Drainage threshold',.04,1,.04,'m²'),control('crossfall','Crossfall',-.4,.4,.05,'m/m')],
    [['Tributaries',.12,0],['Main stems',.76,0]],(f,v,p,m)=>{
      const h=grid((a,b)=>valley(a,b)+v.crossfall*a+.42*abs(v.crossfall)*2.4);
      const {next,flow}=drainage(h);
      terrain(f.s,h);
      let length=0,links=0;
      next.forEach((j,i)=>{
        if(j<0||flow[i]*p<v.threshold)return;
        length+=hypot(x(i)-x(j),z(i)-z(j));links++;
        f.s.rod(point(h,i,.03),point(h,j,.03),.019,{color:'#48e6ff',unlit:true},5);
      });
      return [[m('Stream length',length,'m'),m('Active links',links,'links',0)],'Contributing area across cut',section(f,h,flow)];
    });

  row(9,'Receding snow','Which peaks retain snow?','Snow line',
    'Raise the snow line and compare the two summits.','The thaw advances up the outcrop.',
    'Snow remains above the altitude limit. Steep slopes shed the snow first.',
    'A binary vertex mask estimates plan coverage. No wind drift or heat transfer.',
    [control('line','Snow line',.1,1.1,.05,'m'),control('hold','Retention angle',15,75,5,'°')],
    [['Winter',.3,55],['Thaw',.85,55]],(f,v,p,m)=>{
      const base=grid(massif),limit=v.line*p;
      const mask=base.map((y,i)=>+(y>limit&&slope(base,i)<tan(v.hold*rad)));
      const h=base.map((y,i)=>y+.045*mask[i]);
      terrain(f.s,h,(y,i)=>mask[i]?chalk:stone(y));
      trace(f,[[-2.4,limit,0],[2.4,limit,0]],'#82eaff');
      return [[m('Covered fraction',100*integrate(mask)/area,'%'),m('Snow volume',integrate(mask)*.045,'m³',3)],'Cyan marks the snow line',section(f,h)];
    });

  row(10,'Cliff vegetation','Where can roots hold on the cliff?','Slope mask',
    'Tighten the slope limit and inspect gaps in the green cover.','Plant cover spreads upward from the lowlands.',
    'Only gentle ground below the growth ceiling supports plants. Raising the ceiling opens the plateau.',
    'Viability is sampled in plan. No soil, competition or species model.',
    [control('limit','Slope limit',5,70,5,'°'),control('ceiling','Growth ceiling',.2,1.3,.1,'m')],
    [['Exposed',15,1],['Green',50,1]],(f,v,p,m)=>{
      const h=grid(massif),angle=h.map((_,i)=>Math.atan(slope(h,i))/rad);
      const viable=angle.map((a,i)=>+(a<=v.limit&&h[i]<=p*v.ceiling));
      terrain(f.s,h,(y,i)=>viable[i]?moss:stone(y));
      return [[m('Viable area',integrate(viable),'m²'),m('Highest roots',max(...h.filter((_,i)=>viable[i])),'m',3)],'Slope angles under the cover',section(f,h,angle)];
    });

  row(11,'Sapling spacing','How far apart do saplings actually land?','Poisson disk sampling',
    'Increase the exclusion radius and inspect the closest pair.','A seeded sequence offers planting sites in order.',
    'Reject each candidate too close to a planted tree. A larger candidate budget fills gaps.',
    'Greedy rejection on a grid. Distances are horizontal and the resulting pattern need not be maximal.',
    [control('spacing','Scatter spacing',.2,.9,.05,'m'),control('attempts','Candidate budget',16,320,16,'sites')],
    [['Grove',.25,160],['Sparse',.75,160]],(f,v,p,m)=>{
      const h=grid((a,b)=>.2+.35*massif(a,b)),trees=[];
      terrain(f.s,h,y=>blend(slate,moss,y));
      let seed=f.seed;
      const random=()=>((seed=(Math.imul(seed,1664525)+1013904223)>>>0)/4294967296);
      const distance=(i,j)=>hypot(x(i)-x(j),z(i)-z(j));
      for(let k=0;k<round(p*v.attempts);k++){
        const i=1+floor(47*random())+W*(1+floor(31*random()));
        if(trees.every(j=>distance(i,j)>=v.spacing-1e-8))trees.push(i);
      }
      let closest=Infinity,pair=[],total=0;
      const crowns=mesh();
      for(const i of trees){
        let nearest=Infinity;
        for(const j of trees)if(j!==i){
          const d=distance(i,j);nearest=min(nearest,d);
          if(d<closest){closest=d;pair=[i,j];}
        }
        total+=nearest;
        f.s.rod(point(h,i,-.02),point(h,i,.21),.02,'brass',5);
        const ring=a=>[x(i)+.11*cos(a),h[i]+.13,z(i)+.11*sin(a)];
        for(let k=0;k<6;k++){
          const a=k*PI/3,c=k%2?[.22,.68,.42]:[.16,.5,.29];
          crowns.indices.push(crowns.vertex(ring(a),c),crowns.vertex(point(h,i,.44),c),crowns.vertex(ring(a+PI/3),c));
        }
      }
      crowns.draw(f.s);
      trace(f,pair.map(i=>point(h,i,.45)));
      return [[m('Mean nearest neighbor',trees.length>1?total/trees.length:null,'m',3),m('Saplings',trees.length,'trees',0)],'Amber joins the closest pair'];
    });

  row(12,'Wind-shaped dunes','Which way do the crests point?','Dune orientation',
    'Turn the wind and compare the crest line with the plot edge.','The dune field aligns with the selected wind.',
    'Rotate a repeating dune profile and measure the dominant tangent from sampled gradients.',
    'A sinusoidal bed rotates as a unit. Heading is axial from east toward the front edge. No sand transport.',
    [control('heading','Wind alignment',-70,70,5,'°'),control('period','Dune wavelength',.4,1.6,.1,'m')],
    [['Northwest',-40,.9],['Northeast',50,.9]],(f,v,p,m)=>{
      const a=v.heading*p*rad;
      const h=grid((u,b)=>.39+.24*cos(2*PI*(b*cos(a)-u*sin(a))/v.period));
      terrain(f.s,h,y=>blend([.52,.31,.16],[1,.82,.52],(y-.15)/.48));
      let d=0,q=0;
      for(let i=W+1;i<N-W;i++)if(i%W&&i%W<48){
        const u=h[i+1]-h[i-1],b=h[i+W]-h[i-W];
        d+=b*b-u*u;q-=2*b*u;
      }
      const angle=.5*atan2(q,d);
      trace(f,[-1.5,1.5].map(r=>[r*cos(angle),.63,r*sin(angle)]));
      return [[m('Crest heading',angle/rad,'°',2),m('RMS slope',sqrt(sum(h.map((_,i)=>slope(h,i)**2))/N),'m/m',3)],'Dominant crest direction'];
    });

  row(13,'Basalt tunnel','When do the two cave mouths connect?','Voxel density',
    'Raise the density threshold to cut through the narrow throat.','An opening expands from both ends of the rock.',
    'Remove low-density cells and flood from the front opening. The throat controls how much rock separates the chambers.',
    '20 cm voxels with face connectivity. Cyan walls touch reachable air. No structural simulation.',
    [control('threshold','Cave density threshold',.15,.95,.05),control('throat','Throat density',0,.8,.05)],
    [['Chambers',.35,.45],['Passage',.8,.45]],(f,v,p,m)=>{
      const w=24,r=10,d=16,layer=w*r,count=layer*d,cell=new Uint8Array(count);
      const directions=[1,-1,w,-w,layer,-layer],queue=[];
      function adjacent(i,k){
        if([i%w===w-1,i%w===0,floor(i/w)%r===r-1,floor(i/w)%r===0,i>=count-layer,i<layer][k])return -1;
        return i+directions[k];
      }
      for(let i=0;i<count;i++){
        const a=i%w-11.5,b=floor(i/w)%r-4.5,c=floor(i/layer)-7.5;
        const density=hypot(a-1.5*sin(c/3),b)/5+v.throat*(.24+.76*exp(-c*c/8))+.04*cos(a*2+b);
        if(density>=v.threshold*p)cell[i]=1;
        else if(c===7.5){cell[i]=2;queue.push(i);}
      }
      for(let n=0;n<queue.length;n++)for(let k=0;k<6;k++){
        const j=adjacent(queue[n],k);
        if(cell[j]===0){cell[j]=2;queue.push(j);}
      }
      const rock=mesh(),sectionArea=new Array(d).fill(0);
      for(let i=0;i<count;i++){
        const layerIndex=floor(i/layer);
        if(cell[i]===2)sectionArea[layerIndex]+=.04;
        if(cell[i]!==1)continue;
        const center=[(i%w-11.5)*.2,(floor(i/w)%r+.5)*.2,(layerIndex-7.5)*.2];
        for(let k=0;k<6;k++){
          const j=adjacent(i,k);
          if(cell[j]===1)continue;
          const axis=floor(k/2);
          const corner=(u,b)=>center.map((val,l)=>val+.1*(l===axis?(k%2?-1:1):l===(axis+1)%3?u:b));
          rock.quad(corner(-1,-1),corner(1,-1),corner(1,1),corner(-1,1),
            j<0?stone(center[1]*.64):cell[j]===2?pool:slate);
        }
      }
      rock.draw(f.s);
      return [[m('Connected void volume',queue.length*.008,'m³',3),m('Reachable exit area',sectionArea[0],'m²')],
        'Reachable area from back to front',sectionArea];
    });

  // Compare projected top envelopes at identical pixel centers. Edges of all
  // triangles are sufficient because projection maps straight lines to lines.
  function skyline(f,h,stride) {
    const line=new Float64Array(f.w).fill(f.h),pts=[];
    function edge(a,b){
      if(a[0]>b[0])[a,b]=[b,a];
      for(let i=max(0,Math.ceil(a[0]-.5));i<f.w&&i+.5<b[0];i++){
        const y=a[1]+(b[1]-a[1])*(i+.5-a[0])/(b[0]-a[0]);
        line[i]=min(line[i],y);
      }
    }
    for(let j=0;j<H;j+=stride)for(let a=0;a<W;a+=stride){
      const i=j*W+a,b=pts[i]=f.s.project(point(h,i));
      if(a)edge(pts[i-stride],b);
      if(j)edge(pts[i-stride*W],b);
      if(a&&j)edge(pts[i-stride*(W+1)],b);
    }
    return line;
  }
  row(14,'Skyline simplification','Which peaks disappear first?','Mesh decimation',
    'Thin the mesh and compare its outline with the full survey.','Detail builds across a fixed ridge.',
    'Keep every second, fourth or eighth sample. Measure the vertical difference against the full mesh in screen columns.',
    'Regular grid decimation with no error optimization. Reports projected geometry at pixel centers, ignoring antialiasing.',
    [control('level','Mesh decimation',0,4,1,'steps'),control('crag','Peak detail',.05,.45,.05,'m')],
    [['Fine',1,.35],['Coarse',3,.35]],(f,v,p,m)=>{
      const stride=2**v.level;
      const h=grid((a,b)=>.2+.66*massif(a,b)+v.crag*p*(1+sin(12*a+2*b)*cos(4*b)));
      terrain(f.s,h,stone,stride);
      const ref=skyline(f,h,1),line=skyline(f,h,stride),error=[];
      f.annotate(c=>{
        c.beginPath();ref.forEach((y,i)=>{if(y<f.h)c.lineTo(i+.5,y);});
        c.strokeStyle='#ffbd67';c.lineWidth=1.5;c.stroke();
      });
      ref.forEach((y,i)=>{if(y<f.h&&line[i]<f.h)error.push(abs(y-line[i]));});
      return [[m('Mean silhouette error',sum(error)/error.length,'px',2),m('Surface triangles',3072/stride**2,'triangles',0)],
        'Amber shows full detail'];
    });

  row(15,'Tile seam','How deep must the skirt be to hide the seam?','Terrain skirts',
    'Extend the rear tile down until the amber gap disappears.','The near tile settles below its neighbor.',
    'A vertical strip covers the gap left by mismatched edge heights. Extra depth adds hidden geometry.',
    'Two displaced tiles with a uniform offset. Only WebGL counts exposed pixels of the amber backing.',
    [control('depth','Tile skirt depth',0,.7,.05,'m'),control('drop','Edge mismatch',.05,.7,.05,'m')],
    [['Open seam',.05,.45],['Covered',.55,.45]],(f,v,p,m)=>{
      const {s}=f,drop=v.drop*p,tiles=mesh(),skirt=mesh(),back=mesh();
      function edge(i,j,dy=0) {
        const a=x(i),b=j*step;
        return [a,.91+.105*cos(4*a+b)+.055*sin(6*b+3*a)+dy,b];
      }
      for(let i=0;i<48;i++){
        for(let j=-16;j<16;j++){
          const dy=j<0?0:-drop;
          tiles.quad(edge(i,j,dy),edge(i,j+1,dy),edge(i+1,j+1,dy),edge(i+1,j,dy),
            stone(edge(i,j,dy)[1]));
        }
        if(v.depth)skirt.quad(edge(i,0),edge(i,0,-v.depth),edge(i+1,0,-v.depth),edge(i+1,0),slate);
        if(drop&&(f.gpu||drop>v.depth)){
          // On GPU the backing shares the exact seam boundary. Bias its
          // depth behind the skirt without moving its silhouette. The CPU
          // painter has no z-buffer, so clip it to the uncovered part.
          const top=f.gpu?0:-v.depth;
          back.quad(edge(i,0,top),edge(i,0,-drop),edge(i+1,0,-drop),edge(i+1,0,top),[1,1,1]);
        }
      }
      tiles.draw(s);skirt.draw(s);
      back.draw(s,{color:'#ff8000',unlit:true,shader:'gl_FragDepth = gl_FragCoord.z + 0.000002;'});
      let pixels=null;
      if(f.gpu){
        const data=s.pixels();pixels=0;
        for(let i=0;i<data.length;i+=4)if(data[i]===255&&data[i+1]===128&&data[i+2]===0)pixels++;
      }
      const [a,b]=s.project(edge(24,0));
      s.inset(round(a)-10,round(b)-4,20,18,6,22);
      trace(f,Array.from({length:49},(_,i)=>edge(i,0,-v.depth)));
      return [[m('Exposed gap pixels',pixels,'px',0,'measured'),m('Uncovered height',max(0,drop-v.depth),'m',3)],'Skirt bottom and 4× seam'];
    });

  // Least-cost ascent on a directed grid. Keeping the incoming direction in
  // each state makes a bend cost distinct from the cost of a steep segment.
  function route(h,v) {
    const parent=new Int32Array(N*3).fill(-1),cost=new Float64Array(N*3).fill(Infinity);
    const start=N-25;
    // The trailhead has no previous heading and cannot incur a turn cost.
    cost.fill(0,3*start,3*start+3);
    for(let i=N-W-1;i>=0;i--)for(let k=0;k<3;k++){
      const dx=k-1,j=i+W-dx;
      if(i%W-dx<0||i%W-dx>=W)continue;
      const run=step*hypot(dx,1),grade=(h[i]-h[j])/run;
      for(let l=0;l<3;l++){
        const candidate=cost[j*3+l]+run*(1+v.penalty*grade**2)+(k===l?0:v.bend);
        if(candidate<cost[3*i+k]){cost[3*i+k]=candidate;parent[3*i+k]=j*3+l;}
      }
    }
    let end=72;
    for(let i=73;i<75;i++)if(cost[i]<cost[end])end=i;
    const path=[];
    for(let k=end;k>=0;k=parent[k])path.push(floor(k/3));
    return path.reverse();
  }
  row(16,'Switchback trail','When is a detour worth the extra turns?','Least-cost path',
    'Raise the switchback cost and inspect the grade of the straighter route.','A survey crew marks the chosen ascent from front to back.',
    'Charge distance, squared grade and each direction change. Expensive turns can force a crossing over the bluff.',
    'Three forward moves per row. Mean absolute grade divides accumulated vertical travel by horizontal distance.',
    [control('bend','Switchback cost',0,4,.1,'m/turn'),control('penalty','Grade penalty',.1,5,.1)],
    [['Detour',.1,1],['Direct',4,1]],(f,v,p,m)=>{
      const h=grid((a,b)=>.17+.27*(1.6-b)+.85*hill(a/.57,b/.41));
      const path=route(h,v).slice(0,1+round(32*p));
      terrain(f.s,h,(y,i)=>blend(stone(y),[.7,.35,.2],slope(h,i)-.5));
      let rise=0,length=0;
      for(let k=1;k<path.length;k++){
        const i=path[k-1],j=path[k];
        rise+=abs(h[i]-h[j]);length+=hypot(x(i)-x(j),step);
        f.s.rod(point(h,i,.04),point(h,j,.04),.042,{color:'#ffb23c',unlit:true},6);
      }
      f.s.sphere(point(h,path.at(-1),.1),.085,'chalk');
      return [[m('Mean route grade',length?100*rise/length:null,'%'),m('Route length',length,'m',3)],'Trail elevation by row',path.map(i=>h[i])];
    });
})();
