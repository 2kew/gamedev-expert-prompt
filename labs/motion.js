// Survey station. All poses and paths are evaluated directly from the shared clock.
(() => {
  'use strict';
  const {sin,cos,PI,hypot,sqrt,min,max,abs,atan2,exp}=Math;
  const rad=PI/180, sky='#14293b';
  const plus=(p,q)=>p.map((x,i)=>x+q[i]), mul=(p,k)=>p.map(x=>x*k);
  const sub=(p,q)=>plus(p,mul(q,-1)), length=p=>hypot(...p);
  const unit=p=>mul(p,1/max(1e-9,length(p))), dot=(p,q)=>p.reduce((a,x,i)=>a+x*q[i],0);
  const forward=a=>[sin(a),0,cos(a)], lateral=a=>forward(a+PI/2);
  const clamp=x=>min(1,max(0,x)), ease=x=>clamp(x)**2*(3-2*clamp(x));
  const samples=(n,fn)=>Array.from({length:n+1},(_,i)=>fn(i/n));
  const control=(key,label,min,max,step,unit='')=>({key,label,min,max,step,unit});
  const sideView=[3.9,1.43,.6], close=[2.05,1.75,1.48], front=[.97,1.46,3.6];
  const chest=[0,1.25,.17], origin=[0,0,0];

  function row(n,title,question,prompt,input,mechanism,limits,controls,pair,eye,target,draw){
    const presets=pair.map(([name,a,b])=>({name,values:{[controls[0].key]:a,[controls[1].key]:b}}));
    const duration=n===12?8:2;
    window.LabStage.register({
      id:'motion-'+String(n).padStart(2,'0'),pack:'motion',renderer:'G',revision:1,
      title,question,prompt,input,terms:[title,'Motion',n<=4?'Motion matching':n<=9?'Inverse kinematics':'Animation'],
      mechanism,limits,controls,presets,duration,diagnosticTime:1,
      markers:[{t:0,label:'Start'},{t:1,label:'Compare'},{t:duration,label:'End'}]
    },f=>{
      const {s,t,v,metric}=f;
      s.camera({eye,target:target||[0,.85,0],fov:38,...f.camera});
      s.clear(sky);
      s.light({position:eye===sideView?[2.4,4,2.7]:[-2,4,3],power:1.1,fill:.44,rim:.12,shadows:true});
      // Large floor triangles can hide the markers in the CPU painter's depth sort.
      if(f.gpu)s.box([0,-.1,0],[4,.2,4],'slate');
      for(const sign of [-1,1])s.box([sign*1.94,.001,0],[.035,.004,3.85],'brass');
      const [metrics,caption,...paths]=draw(s,v,t,metric);
      const p=target||[0,.85,0],axis=unit([eye[2]-p[2],0,p[0]-eye[0]]);
      const start=plus(plus(p,mul(axis,-1.15)),[0,-.64,0]);
      s.scaleBar(start,plus(start,mul(axis,.5)),'50 cm');
      f.annotate(c=>{
        for(const path of paths){
          c.beginPath();
          for(const point of path){const [x,y]=s.project(point);c.lineTo(x,y);}
          c.lineWidth=3;c.strokeStyle=sky;c.stroke();
          c.lineWidth=1.5;c.strokeStyle='#ffcb65';c.stroke();
        }
        c.font='bold 11px sans-serif';
        const w=min(f.w-12,c.measureText(caption).width+14);
        c.fillStyle='#102332ed';c.fillRect(f.w-w-5,5,w,19);
        c.fillStyle='#fff';c.fillText(caption,f.w-w+2,18,w-14);
      });
      return {metrics,description:caption+'. '+metrics.map(m=>m.label+' '+m.value.toFixed(m.precision)+' '+m.unit).join(', ')+'.'};
    });
  }

  // Cosine rule in the plane defined by the end target and pole.
  function solve(a,goal,pole,l=.31,r=.29){
    const u=unit(sub(goal,a)), d=max(abs(l-r)+1e-6,min(l+r,length(sub(goal,a))));
    const normal=unit(sub(pole,mul(u,dot(pole,u)))), along=(d*d+l*l-r*r)/(2*d);
    return [plus(plus(a,mul(u,along)),mul(normal,sqrt(max(0,l*l-along*along)))),plus(a,mul(u,d))];
  }
  function link(s,a,b,r){
    const delta=sub(b,a);
    s.rod(a,b,r*.66,'slate');
    s.rod(plus(a,mul(delta,.15)),plus(a,mul(delta,.83)),r,'chalk');
    s.rod(plus(a,mul(delta,.67)),plus(a,mul(delta,.75)),r*1.05,'brass');
  }
  function rig(s,{base=origin,height=.9,yaw=0,torso=yaw,gaze=torso,phase=0,stride=0,
    stance=.14,armSwing,grips=[],pole,spine,feet}={}){
    const hip=plus(base,[0,height,0]), shoulder=spine?spine.at(-1):plus(hip,[0,.44,0]);
    const head=plus(shoulder,[0,.23,0]), arms=[],legs=[];
    s.shadow(base,.33,.29);
    s.sphere(hip,[.19,.11,.125],'slate',[0,yaw,0]);
    const chain=spine||[hip,shoulder];
    for(let i=1;i<chain.length;i++)s.rod(chain[i-1],chain[i],.076,'copper');
    for(const joint of chain.slice(1,-1))s.sphere(joint,.083,'brass');
    s.group(shoulder,[0,torso,0],()=>{
      s.box([0,-.08,0],[.36,.23,.215],'chalk',undefined,.045);
      s.box([0,-.08,.106],[.22,.135,.03],'copper');
      s.box([0,-.08,.127],[.125,.035,.016],'amber');
      s.rod([0,0,0],[0,.17,0],.065,'brass');
    });
    s.group(head,[0,gaze,0],()=>{
      s.sphere(origin,[.126,.13,.125],'chalk');
      s.box([0,.005,.095],[.218,.083,.08],'slate');
      s.rod([0,.005,.12],[0,.005,.153],.032,'amber');
      for(const x of [-.123,.123])s.sphere([x,0,0],.036,'copper');
    });
    for(const i of [0,1]){
      const sign=i*2-1, lateralAxis=lateral(yaw), dir=forward(yaw);
      const h=plus(hip,mul(lateralAxis,sign*.105)), u=(phase+i*.5)%1;
      const swing=u<.5?1-4*u:2*ease(2*u-1)-1;
      const foot=feet?.[i]||plus(plus(plus(base,mul(lateralAxis,sign*stance)),mul(dir,stride*swing)),
        [0,.086+(u>.5?stride*.48*sin(2*PI*(u-.5)):0),0]);
      const [k,a]=solve(h,foot,dir,.435,.435);
      legs.push([h,k,a]);
      link(s,h,k,.076);link(s,k,a,.064);
      s.sphere(k,.078,'copper');
      s.box(plus(plus(a,mul(dir,.04)),[0,-.037,0]),[.14,.098,.256],'copper',[0,yaw,0]);
      const root=plus(shoulder,mul(lateral(torso),sign*.224));
      const hand=grips[i]||plus(plus(root,[0,-.498,0]),mul(forward(torso),.085-(armSwing??stride*swing)));
      const [elbow,end]=solve(root,hand,i&&pole?pole:plus(mul(lateral(torso),sign*.5),mul(forward(torso),-1)));
      arms.push([root,elbow,end]);
      link(s,root,elbow,.055);link(s,elbow,end,.048);
      for(const [j,r] of [[root,.077],[elbow,.059],[end,.058]])s.sphere(j,r,'copper');
    }
    return {arms,legs,head,hip,shoulder};
  }
  function trail(s,path,color='amber',r=.014){
    for(let i=1;i<path.length;i++)if(length(sub(path[i],path[i-1]))>.00001)s.rod(path[i-1],path[i],r,color,7);
  }
  function beacon(s,p){
    s.rod([p[0],0,p[2]],p,.019,'brass');
    s.sphere(p,.066,'amber');
  }
  const floor=p=>[p[0],.022,p[2]];
  const choose=(clips,cost)=>clips.reduce((best,x)=>cost(x)<cost(best)?x:best);
  const high=[2.6,3.3,2.4];
  row(1,'Motion matching trajectory weight','How closely should the turn follow the request?',
    'Raise path weight and compare the chalk prediction with the amber route.','One metre of travel from the junction.',
    'Score five turn clips by squared endpoint error plus a penalty for changing heading.',
    'Synthetic straight segments approximate a clip library. No obstacle avoidance.',
    [control('weight','Trajectory weight',0,10,.1),control('bend','Requested turn',15,90,5,'°')],
    [['Keep heading',.1,75],['Track path',8,75]],high,null,(s,v,t,m)=>{
      const goal=forward(v.bend*rad),error=a=>length(sub(forward(a),goal));
      const angle=choose([0,20,40,60,80].map(x=>x*rad),a=>v.weight*error(a)**2+a*a);
      const start=[-.4,0,-.45],end=plus(start,forward(angle)),want=plus(start,goal);
      trail(s,[floor(start),floor(want)]);trail(s,[floor(start),floor(end)],'chalk');
      s.sphere(floor(want),.075,'amber');
      rig(s,{base:plus(start,mul(forward(angle),t/2)),yaw:angle,stride:.125,phase:t});
      return [[m('Future path error',error(angle),'m'),m('Selected turn',angle/rad,'°',0)],'Prediction to request',[floor(end),floor(want)]];
    });

  row(2,'Pose cost weight','How much arm discontinuity buys a closer speed match?',
    'Compare the incoming hand marker with the first pose of the chosen clip.','Transition from a slow walk at the midpoint.',
    'Choose the lowest sum of squared speed mismatch and weighted hand displacement.',
    'Three sampled arm poses stand in for full skeleton features. No crossfade.',
    [control('weight','Pose weight',0,10,.25),control('speed','Requested speed',.3,1.5,.1,'m/s')],
    [['Match speed',.25,1.3],['Protect pose',8,1.3]],sideView,null,(s,v,t,m)=>{
      const incoming=-.22,offset=x=>incoming+.4*(x-.3);
      const speed=choose([.3,.9,1.5],x=>(x-v.speed)**2+v.weight*(offset(x)-incoming)**2);
      const dt=t-1,base=[0,0,dt*(dt<0?.3:speed)];
      const grip=[.224,.9,base[2]+(dt<0?incoming:offset(speed))*cos(2*PI*dt)];
      // Each full gait cycle advances the root by four stance amplitudes.
      const j=rig(s,{base,phase:1+base[2]/.72,stride:.18,grips:[null,grip]});
      const before=[.224,.9,incoming],after=[.224,.9,offset(speed)];
      s.sphere(before,.057,'amber');
      s.box([0,.012,v.speed],[.58,.025,.044],'amber');
      return [[m('Joint discontinuity',length(sub(before,after)),'m'),m('Speed mismatch',abs(v.speed-speed),'m/s')],
        'Hand jump at the cut',[before,after],j.arms[1]];
    });

  row(3,'Search horizon','When does the rig begin its pivot?',
    'Extend the preview until the visor turns before the bend.','A right-angle bend arrives at 1.5 seconds.',
    'The pivot starts as soon as the bend enters the search window. Turn rate caps the rotation.',
    'Fixed root path with independent heading. Feet can slide through the bend.',
    [control('horizon','Search horizon',.1,1.4,.1,'s'),control('rate','Turn speed',30,180,5,'°/s')],
    [['Late',.6,85],['Prepared',1.4,85]],high,null,(s,v,t,m)=>{
      const point=u=>[max(0,u-1.5),.025,min(0,u-1.5)];
      const start=1.5-v.horizon, angle=min(90,max(0,t-start)*v.rate);
      const path=[point(0),point(1.5),point(2)];
      trail(s,path);s.box(point(start),[.42,.04,.05],'chalk');
      const j=rig(s,{base:[max(0,t-1.5),0,min(0,t-1.5)],yaw:angle*rad,phase:t,stride:.2});
      return [[m('Turn lead',1.5-start,'s'),m('Heading',angle,'°')],'Pivot start and heading',
        [point(start),point(1.5)],[j.head,plus(j.head,mul(forward(angle*rad),.52))]];
    });

  row(4,'Reselection penalty','How many clip switches survive a noisy signal?',
    'Increase the cost of changing clips and watch the heading strip.','Ten search ticks with alternating steering input.',
    'Each sample minimizes squared steering error plus a fixed cost for switching between left and right clips.',
    'Two discrete headings with short eased transitions. The strip shows the entire loop.',
    [control('penalty','Reselection penalty',0,4,.1),control('noise','Steering noise',0,1,.05)],
    [['Reactive',.1,.7],['Persistent',4,.7]],front,null,(s,v,t,m)=>{
      const requests=samples(9,u=>.25*sin(2*PI*u)+v.noise*(-1)**Math.round(9*u));
      let previous=-1,switches=0;
      const clips=requests.map((x,i)=>{
        const pick=choose([-1,1],a=>(a-x)**2+(a===previous?0:v.penalty));
        if(pick!==previous)switches++;
        previous=pick;
        s.box([(i-4.5)*.18,.018,.69+pick*.083],[.15,.036,.11],pick>0?'amber':'copper');
        return pick;
      });
      const i=min(9,Math.floor(t*5)),old=clips[i-1]??-1;
      const yaw=.75*(old+(clips[i]-old)*ease((t*5-i)*2));
      const j=rig(s,{yaw,phase:t,stride:.1});
      const path=requests.map((x,k)=>[(k-4.5)*.18,.1,.69+x*.23]);
      trail(s,path,'chalk');
      return [[m('Switches per loop',switches,'changes',0),m('Mean steering error',requests.reduce((a,x,k)=>a+abs(x-clips[k]),0)/10,'',3)],
        'Request trace over clip choices',path,[j.head,plus(j.head,mul(forward(yaw),.42))]];
    });

  row(5,'Hand IK target distance','Where does the reach stop?',
    'Move the gauge beyond the straight arm and inspect the gap.','The grip slides out and returns over two seconds.',
    'A two-link arm projects the goal to the reachable sphere before solving the elbow.',
    'Fixed shoulder and rigid links. No torso recruitment or finger closure.',
    [control('distance','Target distance',.25,.95,.01,'m'),control('lift','Target rise',-.35,.38,.01,'m')],
    [['Within reach',.4,.18],['Beyond reach',.86,.18]],close,chest,(s,v,t,m)=>{
      const goal=[.224,1.34+v.lift,.2+(v.distance-.2)*sin(PI*t/2)];
      beacon(s,goal);
      const arm=rig(s,{grips:[null,goal],pole:[1,-1,0]}).arms[1];
      return [[m('Residual gap',length(sub(goal,arm[2])),'m',3),m('Requested reach',length(sub(goal,arm[0])),'m',3)],
        'Shoulder to requested grip',[...arm,goal]];
    });

  row(6,'Elbow pole angle','Can the elbow clear the shelf?',
    'Swing the pole upward with the hand fixed on the brass post.','The arm reaches over a shelf at 1.16 m.',
    'Rotate the bend plane around the shoulder to grip axis. Subtract elbow radius from the clearance.',
    'Signed vertical gap to the shelf plane. Contact does not block motion.',
    [control('angle','Pole angle',0,150,5,'°'),control('reach','Grip distance',.25,.58,.01,'m')],
    [['Under',20,.4],['Over',135,.4]],[2.1,2.1,1.83],chest,(s,v,t,m)=>{
      const a=rad*v.angle*sin(PI*t/2),goal=[.224,1.34,v.reach];
      s.box([.52,1.135,.23],[.48,.05,.46],'copper');
      beacon(s,goal);
      const arm=rig(s,{grips:[null,goal],pole:[sin(a),-cos(a),0]}).arms[1],e=arm[1];
      return [[m('Elbow clearance',e[1]-1.16-.059,'m',3),m('Outward offset',e[0]-.224,'m',3)],
        'Elbow to shelf plane',arm,[e,[e[0],1.16,e[2]]]];
    });

  row(7,'Spine solver iterations','How many passes bring the collar to the marker?',
    'Add passes and follow the four vertebrae.','The target dips forward and returns.',
    'Cyclic coordinate descent rotates each remaining chain about its joint, starting at the tip end.',
    'Planar four-link spine with half-angle relaxation and no anatomical limits.',
    [control('passes','Solver iterations',1,20,1),control('reach','Forward goal',.08,.39,.01,'m')],
    [['First pass',1,.28],['Refined',12,.28]],[2.13,1.51,-.54],chest,(s,v,t,m)=>{
      const goal=[0,1.34-.16*sin(PI*t/2),v.reach*sin(PI*t/2)];
      const spine=samples(4,u=>[0,.9+.44*u,0]);
      for(let pass=0;pass<v.passes;pass++)for(let k=3;k>=0;k--){
        const pivot=spine[k],a=sub(spine[4],pivot),b=sub(goal,pivot);
        const angle=.5*atan2(a[1]*b[2]-a[2]*b[1],dot(a,b));
        for(let i=k+1;i<=4;i++){
          const [,y,z]=sub(spine[i],pivot);
          spine[i]=plus(pivot,[0,y*cos(angle)-z*sin(angle),y*sin(angle)+z*cos(angle)]);
        }
      }
      rig(s,{spine});
      s.rod([-.4,goal[1],goal[2]],goal,.019,'brass');
      s.sphere(goal,.043,'amber');
      return [[m('Tip error',length(sub(goal,spine[4])),'m',4),m('Collar advance',spine[4][2],'m',4)],
        'Solved chain to collar target',[...spine,goal]];
    });

  row(8,'Wrist limit','Can the palm align to the handle?',
    'Relax the wrist stop until the chalk bar follows the amber one.','A handle rotates around the grip axis.',
    'Clamp the requested rotation to the wrist stop and compare endpoints on equal length bars.',
    'One rotary degree of freedom. Bars are separated in depth for inspection.',
    [control('limit','Wrist limit',5,90,5,'°'),control('turn','Handle rotation',10,90,5,'°')],
    [['Restricted',20,75],['Free',85,75]],[.83,1.61,2.42],[.22,1.29,.4],(s,v,t,m)=>{
      const want=v.turn*sin(t*PI/2),actual=min(want,v.limit);
      const goal=[.224,1.32,.56],hand=rig(s,{grips:[null,goal],pole:[1,-1,0]}).arms[1][2];
      function bar(p,a,color){
        const d=mul([sin(rad*a),cos(rad*a),0],.24);
        s.rod(sub(p,d),plus(p,d),.024,color);
        s.sphere(plus(p,d),.039,color);
        return plus(p,d);
      }
      const a=bar(hand,actual,'chalk'),b=bar(plus(goal,[0,0,.064]),want,'amber');
      return [[m('Angular residual',want-actual,'°'),m('Wrist rotation',actual,'°')],
        'Palm and handle axes',[a,hand,b]];
    });

  row(9,'Pelvis compensation','How far must the hips drop to clear the beam?',
    'Lower the pelvis and inspect the signed gap above the helmet.','A crossbar passes overhead at one second.',
    'Keep the ankles planted and solve the knees as the pelvis drops near the beam.',
    'Vertical crouch only. Negative clearance indicates overlap with the beam plane.',
    [control('drop','Pelvis compensation',0,.42,.01,'m'),control('beam','Beam underside',1.35,1.8,.01,'m')],
    [['Tall',.03,1.5],['Duck',.31,1.5]],sideView,null,(s,v,t,m)=>{
      const z=1-t,drop=v.drop*ease(1-abs(z)*1.6);
      s.box([0,v.beam+.062,z],[1.35,.124,.2],'brass');
      s.rod([-.61,0,z],[-.61,v.beam,z],.045,'copper');
      const j=rig(s,{height:.9-drop}),top=plus(j.head,[0,.13,0]);
      return [[m('Head clearance',v.beam-top[1],'m'),m('Knee advance',j.legs[1][1][2],'m')],
        'Helmet to beam plane',[top,[0,v.beam,0]],j.legs[1]];
    });

  row(10,'Stride warp','Does the heel strike the landing mark?',
    'Stretch the stride until the forward ankle sits over the amber line.','Four steps on a moving strip.',
    'Scale the fore and aft excursion and solve the knees to the warped foot positions.',
    'In-place gait with a constant stance interval. Marks repeat once per step.',
    [control('warp','Stride multiplier',.5,1.4,.05,'×'),control('mark','Landing mark',.1,.32,.01,'m')],
    [['Short',.6,.26],['On mark',1.3,.26]],sideView,null,(s,v,t,m)=>{
      const j=rig(s,{stride:.2*v.warp,phase:t});
      const ankle=j.legs[Math.floor(2*t)%2][2];
      const z=v.mark*(1-2*(2*t%1));
      s.box([0,.007,z],[.9,.014,.036],'amber');
      return [[m('Landing offset',.2*v.warp-v.mark,'m'),m('Ankle separation',abs(j.legs[0][2][2]-j.legs[1][2][2]),'m')],
        'Current stance gap, reading at heel strike',[ankle,[ankle[0],.02,z]],j.legs[0],j.legs[1]];
    });

  row(11,'Root motion scale','How far does a planted boot slide along the belt?',
    'Match root advance to the foot cycle plus belt travel.','A belt moves forward under a walk cycle.',
    'The stance foot retreats at 0.64 m/s relative to the pelvis. Compare its world travel with belt travel.',
    'Constant velocity stance. Slip accumulates across successive supports without a swing penalty.',
    [control('scale','Root motion scale',.5,1.25,.05,'×'),control('belt','Belt speed',0,.4,.05,'m/s')],
    [['Drift',.65,.25],['Locked',1,.25]],sideView,null,(s,v,t,m)=>{
      const speed=(.64+v.belt)*v.scale;
      s.box([0,-.006,0],[.94,.026,3.8],'basalt');
      for(let i=-6;i<=5;i++)s.box([0,.009,.3*i+(v.belt*t)%.3],[.89,.01,.021],'brass');
      const j=rig(s,{base:[0,.014,t*speed-.89],phase:t,stride:.16});
      const a=j.legs[Math.floor(2*t)%2][2],drift=(speed-.64-v.belt)*t;
      const b=plus(a,[0,0,-drift]);
      s.box([0,.024,b[2]],[.95,.015,.045],'amber');
      return [[m('Slip distance',abs(drift),'m',3),m('Root speed',speed,'m/s',3)],
        'Accumulated stance slip',[a,b],j.legs[1]];
    });

  row(12,'Inertial blend damping','When does the stop settle inside one centimetre?',
    'Increase damping and compare the last excursion outside the band.','A sudden stop leaves forward velocity at the waist.',
    'Evaluate an underdamped spring and sample the last excursion above 1 cm at 60 Hz over eight seconds.',
    'A single horizontal mode represents upper body inertia. Boots stay fixed.',
    [control('damping','Damping ratio',.1,.95,.05),control('speed','Incoming speed',.4,2.4,.1,'m/s')],
    [['Loose',.15,1.9],['Damped',.8,1.9]],sideView,null,(s,v,t,m)=>{
      const w=8*sqrt(1-v.damping**2);
      const offset=u=>v.speed*exp(-8*v.damping*u)*sin(w*u)/w;
      let last=0;
      for(let k=0;k<=480;k++)if(abs(offset(k/60))>.01)last=k+1;
      const z=offset(t),feet=[-.14,.14].map(x=>[x,.086,0]);
      const j=rig(s,{base:[0,0,z],feet,armSwing:z*.8});
      s.rod([-.32,0,0],[-.32,1.76,0],.018,'brass');
      const curve=samples(240,u=>[.35,.25+1.2*u,.8+offset(8*u)]);
      trail(s,curve,'copper',.01);s.sphere([.35,.25+.15*t,.8+z],.042,'amber');
      return [[m('Settle time',last/60,'s',3),m('Waist offset',z,'m',3)],
        'Waist offset over eight seconds',curve,[j.hip,[0,.9,0]]];
    });

  row(13,'Aim distribution','How much rotation stays in the neck?',
    'Pass the turn down to the shoulder girdle and watch the chest badge.','A target sweeps to the right.',
    'Divide the desired yaw between the torso and neck with fixed hips.',
    'Pure axial rotations without balance correction or joint stops.',
    [control('share','Torso share',0,100,5,'%'),control('turn','Target yaw',15,90,5,'°')],
    [['Neck leads',10,85],['Body follows',80,85]],front,null,(s,v,t,m)=>{
      const angle=v.turn*sin(PI*t/2),torso=angle*v.share/100;
      const j=rig(s,{torso:torso*rad,gaze:angle*rad});
      const p=plus(j.head,mul(forward(angle*rad),.84));
      beacon(s,p);
      return [[m('Neck rotation',angle-torso,'°'),m('Torso rotation',torso,'°')],
        'Chest axis and gaze',[j.head,p],[j.shoulder,plus(j.shoulder,mul(forward(torso*rad),.66))]];
    });

  row(14,'Gaze look-ahead','Can prediction cancel tracking lag?',
    'Lead the beacon until the visor points at its current position.','A beacon follows a sinusoidal arc.',
    'Apply look-ahead to a delayed sample of the known path and compare bearings.',
    'Uses exact future samples of a scripted path. No sensor noise or eye movement.',
    [control('lead','Look-ahead time',0,.55,.05,'s'),control('lag','Tracking delay',.05,.5,.05,'s')],
    [['Delayed',0,.35],['Aligned',.35,.35]],[1.24,2.82,2.8],[0,1.21,.37],(s,v,t,m)=>{
      const bearing=u=>65*sin(PI*(u-1)),aim=bearing(t-v.lag+v.lead);
      const j=rig(s,{gaze:aim*rad}),point=a=>plus(j.head,mul(forward(a*rad),.9));
      const p=point(bearing(t)),q=point(aim);
      beacon(s,p);
      trail(s,[j.head,q],'copper',.012);
      s.sphere(q,.04,'chalk');
      return [[m('Tracking error',abs(aim-bearing(t)),'°'),m('Gaze bearing',aim,'°')],
        'Gaze to current beacon',samples(20,u=>point(aim+(bearing(t)-aim)*u))];
    });

  function cargo(s,p,yaw){
    s.group(p,[0,yaw,0],()=>{
      s.box(origin,[.5,.31,.27],'canvas');
      for(const x of [-.18,.18])s.box([x,0,0],[.044,.324,.284],'brass');
      s.box([0,0,.14],[.16,.085,.015],'copper');
      s.rod([-.31,0,0],[.31,0,0],.031,'slate');
    });
  }
  function carry(s,yaw,d,stanceYaw=yaw){
    const p=plus([0,1.12,0],mul(forward(yaw),d));
    const grips=[-.286,.286].map(x=>plus(p,mul(lateral(yaw),x)));
    const j=rig(s,{yaw:stanceYaw,torso:yaw,grips});
    cargo(s,p,yaw);
    return {...j,p};
  }
  row(15,'Carry offset','Where does the load pull the centre of mass beyond the toes?',
    'Extend the crate and watch the plumb line cross the support edge.','A two-handed carry with feet planted.',
    'Project the weighted average of a 55 kg body at the hips and the crate centre onto the sole footprint.',
    'Static point masses. A negative margin signals imbalance without simulating a fall.',
    [control('offset','Carry offset',.26,.54,.01,'m'),control('mass','Cargo mass',5,60,1,'kg')],
    [['Tucked',.28,36],['Extended',.53,36]],sideView,null,(s,v,t,m)=>{
      const j=carry(s,0,.26+(v.offset-.26)*sin(PI*t/2));
      const com=mul(plus(mul(j.hip,55),mul(j.p,v.mass)),1/(55+v.mass));
      const edge=j.legs[0][2][2]+.04+.128;
      s.box([0,.008,edge],[.88,.016,.024],'chalk');
      const a=[.31,com[1],com[2]],b=floor(a);
      trail(s,[a,b]);s.sphere(a,.05,'amber');
      return [[m('Support margin',edge-com[2],'m',3),m('Mass centre forward',com[2],'m',3)],
        'Mass projection to toe edge',[com,a,b,[.31,.022,edge]]];
    });

  row(16,'Planted pivot radius','How much floor does the turning crate sweep?',
    'Extend the carry radius and inspect the outer corner arc.','A planted swivel through a fixed turn.',
    'Rotate a rectangular crate around the stance centre. Integrate the union of sampled floor footprints on a 1 cm grid.',
    'Boots stay planted through an axial turn. Area includes the initial crate and excludes the carrier and fittings.',
    [control('radius','Pivot radius',.26,.54,.01,'m'),control('turn','Turn arc',30,180,5,'°')],
    [['Compact',.27,150],['Wide',.53,150]],[.4,3.68,1.26],[0,.62,0],(s,v,t,m)=>{
      const angle=v.turn*rad*ease(t/2),r=v.radius,start=-PI*.5;
      const j=carry(s,start+angle,r,start+v.turn*rad/2);
      const corner=a=>plus(mul(forward(a),r+.135),mul(lateral(a),.25));
      const arc=samples(32,u=>floor(corner(start+u*angle)));
      trail(s,arc);
      const positions=[],indices=[];
      let count=0;
      // Rasterize each oriented footprint as horizontal spans, then merge per scanline.
      const bins=Array.from({length:160},()=>[]);
      for(const a of samples(max(1,Math.ceil(angle/rad)),u=>start+u*angle)){
        const f=forward(a),l=lateral(a);
        const corners=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([x,z])=>plus(mul(f,r+.135*z),mul(l,.25*x)));
        for(let k=0;k<160;k++){
          const z=(k-79.5)/100,hits=[];
          for(let i=0;i<4;i++){
            const p=corners[i],q=corners[(i+1)%4];
            if((p[2]>z)!==(q[2]>z))hits.push(p[0]+(q[0]-p[0])*(z-p[2])/(q[2]-p[2]));
          }
          if(hits.length===2)bins[k].push([Math.round(100*min(...hits)),Math.round(100*max(...hits))]);
        }
      }
      bins.forEach((spans,k)=>{
        const merged=[];
        for(const [left,right] of spans.sort((a,b)=>a[0]-b[0])){
          const previous=merged.at(-1);
          if(previous&&left<=previous[1])previous[1]=max(previous[1],right);
          else merged.push([left,right]);
        }
        for(const [x,right] of merged){
          if(right<=x)continue;
          count+=right-x;
          const i=positions.length/3,z=(k-80)/100;
          for(const [u,w] of [[x,z],[x,z+.01],[right,z+.01],[right,z]])positions.push(u/100,.012,w);
          indices.push(i,i+1,i+2,i,i+2,i+3);
        }
      });
      s.mesh({positions,indices},'copper');
      return [[m('Swept area',count/10000,'m²',4),m('Corner travel',angle*length(corner(start)),'m',3)],
        'Leading corner and swept floor',arc,[j.hip,j.p,arc.at(-1)]];
    });
})();
