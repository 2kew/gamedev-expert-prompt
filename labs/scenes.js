// Each experiment is a pure timeline sample. Only sound() can start a device.
(() => {
  'use strict';
  const { PI, sin, cos, abs, min, max, round, floor, hypot } = Math;
  const turn = PI * 2, ink = '#121122', mint = '#78ffda', lilac = '#c3a0ff';
  const amber = '#ffbd72', paper = '#fff7d7', red = '#ff747e';
  const clamp = (x, low = 0, high = 1) => min(high, max(low, x));
  const mix = (a,b,p) => a + (b-a) * p;
  const smooth = p => p*p*(3-2*p);
  const ramp = (x,a,b) => smooth(clamp((x-a)/(b-a)));
  const wrap = (x,n) => (x % n + n) % n;
  const control = (key,label,min,max,step,unit = '') => ({key,label,min,max,step,unit});
  const preset = (name, values) => ({name,values});
  const mark = (t,label) => ({t,label});
  const metric = (label,value,unit = '') => ({label,value: round(value*100)/100,unit});
  function random(seed) {
    return () => {
      seed = (Math.imul(seed,1664525) + 1013904223) >>> 0;
      return seed / 4294967296;
    };
  }

  // Flat colors snap to the pixel grid. Thin diagnostic lines stay subpixel.
  function box(c,x,y,w,h,color) {
    c.fillStyle = color;
    c.fillRect(round(x),round(y),round(w),round(h));
  }
  function path(c,points) {
    c.beginPath();
    c.moveTo(points[0],points[1]);
    for (let i=2;i<points.length;i+=2) c.lineTo(points[i],points[i+1]);
  }
  function poly(c,color,...points) {
    path(c,points);
    c.fillStyle = color;
    c.fill();
  }
  function line(c,color,width,...points) {
    path(c,points);
    c.strokeStyle = color;
    c.lineWidth = width;
    c.stroke();
  }
  function disc(c,x,y,r,color) {
    for (let j=-r;j<=r;j++) {
      const w = round(Math.sqrt(r*r-j*j));
      box(c,x-w,y+j,2*w+1,1,color);
    }
  }
  function glow(c,x,y,r,color) {
    const g = c.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,color);
    g.addColorStop(1,color.slice(0,7)+'00');
    box(c,x-r,y-r,2*r,2*r,g);
  }
  function star(c,x,y,size,color) {
    box(c,x-size,y,size*2+1,1,color);
    box(c,x,y-size*1.4,1,size*2.8+1,color);
  }
  function ring(c,x,y,r,color,width=1) {
    c.beginPath();
    c.arc(x,y,r,0,turn);
    c.strokeStyle = color;
    c.lineWidth = width;
    c.stroke();
  }
  function gauge(c,x,y,width,p,color) {
    box(c,x-2,y-2,width+4,8,ink);
    box(c,x,y,width,4,'#45415c');
    box(c,x,y,width*clamp(p),4,color);
  }
  function vector(c,x,y,dx,dy,color=mint) {
    const a = Math.atan2(dy,dx);
    line(c,color,1.5,x,y,x+dx,y+dy);
    poly(c,color,x+dx,y+dy,x+dx-7*cos(a-.48),y+dy-7*sin(a-.48),
      x+dx-7*cos(a+.48),y+dy-7*sin(a+.48));
  }

  function city(c,t,scroll=0,night=0) {
    const rand = random(503);
    const sky = c.createLinearGradient(0,0,0,205);
    ['#211c49','#564286','#b164a1','#ffae88','#614883'].forEach((color,i)=>sky.addColorStop(i/4,color));
    box(c,0,0,480,270,sky);
    for(let i=0;i<96;i++) {
      const x=rand()*480,y=rand()*90;
      if(i%17===0) star(c,x,y,1,paper);
      else box(c,x,y,1,1,i%3 ? '#e7c9ff' : '#9a85c2');
    }
    glow(c,370,53,69,'#ffbe8e77');
    disc(c,370,53,24,'#ffdfa6');
    disc(c,368,50,21,'#fff0c6');
    for(let i=0;i<20;i++) {
      const x=wrap(rand()*610-t*4-scroll*.04,610)-110,y=rand()*75+48;
      const w=rand()*60+21;
      box(c,x,y,w,3,'#ec97bd68');
      box(c,x+w*.27,y-3,w*.5,3,'#ec97bd68');
      box(c,x-6,y+3,w*.8,1,'#ffcca267');
    }
    for(let layer=0;layer<3;layer++) {
      const shade=['#85558c','#523a72','#2b2451'][layer];
      const rim=['#c779a0','#935b96','#69477a'][layer];
      for(let k=0;k<20;k++) {
        const x=wrap(k*32+layer*13-scroll*[.11,.26,.5][layer],640)-65;
        const w=20+floor(rand()*23),y=148+layer*26-floor(rand()*52);
        box(c,x,y,w,270-y,shade);
        box(c,x,y,w,2,rim);
        box(c,x,y,4,270-y,rim);
        if(k%4===0) {
          poly(c,shade,x-5,y,x+w*.5,y-32,x+w+5,y);
          line(c,rim,2,x-4,y,x+w*.5,y-32);
          box(c,x+w*.5,y-41,1,15,shade);
          box(c,x+w*.5,y-42,2,2,paper);
          if(layer>0) line(c,shade,1,x+w*.5,y-36,x+w*.5+54,y-15,x+w*.5+128,y-30);
        } else {
          box(c,x+6,y-7,5,7,shade);
          box(c,x+5,y-8,7,1,rim);
        }
        for(let j=0;j<6;j++) {
          if(rand()>.43) box(c,x+8+(j%3)*6,y+7+floor(j/3)*11,2,5,
            j%2===0 ? '#ffb786aa' : '#cea0d477');
        }
      }
    }
    if(night) box(c,0,0,480,270,'rgba(12,11,34,'+night+')');
  }

  function lantern(c,x,y) {
    box(c,x-2,y,5,46,ink);
    box(c,x-6,y-9,13,18,'#2a1b39');
    box(c,x-4,y-7,9,14,'#ff9651');
    box(c,x-3,y-6,6,10,paper);
    box(c,x-8,y-10,17,3,'#513559');
    box(c,x-1,y-14,3,5,amber);
    glow(c,x,y,25,'#ffac5685');
  }
  function roof(c,y=213,scroll=0) {
    box(c,0,y,480,270-y,ink);
    const first=floor(scroll/44);
    for(let i=first-1;i<=first+12;i++) {
      const x=i*44-scroll;
      box(c,x,y,43,10,'#534367');
      box(c,x,y,43,2,'#eba4ac');
      box(c,x,y+3,33,1,'#9b6a92');
      box(c,x+6,y+10,31,2,'#292242');
      box(c,x+3,y+14,39,17,'#241e3a');
      box(c,x+8,y+17,26,11,'#1b1831');
      box(c,x+10,y+16,4,2,'#614775');
      box(c,x-16,y+34,38,14,'#201c34');
      if(i%3===0) {
        box(c,x+10,y-3,17,3,'#256569');
        box(c,x+17,y-5,3,7,'#4fbb97');
        box(c,x+11,y-3,3,1,mint);
        box(c,x+22,y-2,3,15,'#25525a');
        box(c,x+24,y+8,4,4,'#459179');
      }
    }
    for(let i=0;i<4;i++) lantern(c,wrap(i*160-scroll,640)-41,y-44);
  }

  // Local coordinates put the pelvis at the origin. Feet may be independently
  // targeted by the staircase demo. A two-link solve places each bent knee.
  function courier(c,x,y,t,pose={}) {
    const {size=1,face=1,phase=t*12,run=0,air=0,squash=0,feet,rig=false,arm} = pose;
    c.save();
    c.translate(round(x),round(y));
    c.scale(size*face,size);
    const hip= -18 + abs(sin(phase))*run*2 + squash*8;
    c.translate(0,hip);
    const bones=[];
    for (const i of [-1,1]) {
      const stride = i*cos(phase);
      const [fx,fy] = feet ? feet[(i+1)/2] :
        [i*4+stride*run*8+i*5*air,-hip-max(0,i*sin(phase))*run*6-(i===1?5:9)*air];
      const bend = Math.sqrt(max(0,10.8**2-(fx*fx+fy*fy)/4))/max(.01,hypot(fx,fy));
      const kx=fx/2+fy*bend,ky=fy/2-fx*bend;
      bones.push([0,0,kx,ky,fx,fy-2]);
      line(c,ink,7,...bones.at(-1));
      line(c,i===1?'#644c91':'#342e5b',4,...bones.at(-1));
      box(c,fx-3,fy-5,10,5,ink);
      box(c,fx-2,fy-5,6,2,i===1?amber:'#b07373');
      box(c,fx-2,fy-1,9,1,'#e3a99f');
    }
    c.scale(1+squash*.3,1-squash*.33);
    const lean = run*3+air*2;
    const wave = sin(t*14)*3;
    poly(c,'#289b8d',0,-15,-15,-18,-27,-15+wave,-35,-17+wave,-30,-10+wave,-15,-12,0,-10);
    line(c,mint,2,-29,-14+wave,-14,-17,0,-14);
    poly(c,ink,-8,-17,9,-17,8,3,-12,3);
    poly(c,'#7250a8',-6,-16,7,-14,5,-2,-9,0);
    box(c,-8,-5,16,3,'#cc8265');
    box(c,3,-5,4,3,paper);
    box(c,-11,-12,7,9,'#a85659');
    box(c,-11,-12,7,3,amber);
    c.translate(lean,0);
    box(c,-10,-29,20,15,ink);
    box(c,-7,-32,14,19,ink);
    box(c,-12,-25,5,9,ink);
    box(c,-8,-28,17,13,'#8f65c7');
    box(c,-6,-30,13,3,lilac);
    box(c,-10,-24,9,8,'#573d91');
    box(c,-3,-25,14,10,ink);
    box(c,1,-23,2,4,paper);
    box(c,7,-23,2,4,paper);
    box(c,-3,-27,13,2,'#f0beff');
    box(c,-10,-16,20,4,'#2cb7a1');
    box(c,-9,-16,19,2,mint);
    const [ax,ay]=arm || [-2-run*cos(phase)*9, -2-air*5];
    line(c,ink,7,-5,-11,ax-2,ay-2,ax,ay);
    line(c,'#a77adc',4,-5,-11,ax-2,ay-2);
    box(c,ax-2,ay-2,5,4,'#ffd59a');
    if (rig) {
      c.translate(-lean,0);
      c.scale(1/(1+squash*.3),1/(1-squash*.33));
      for (const b of bones) {
        line(c,mint,.7,...b);
        for(let n=0;n<b.length;n+=2) disc(c,b[n],b[n+1],1,paper);
      }
    }
    c.restore();
  }

  const movement = {
    id:'movement', title:'Movement', question:'What makes the same jump feel floaty?',
    prompt:'Match jump speed, then lower gravity on B. Compare the dotted paths and watch when the feet touch down.',
    terms:['Jump arc','Acceleration','Jump apex','Gravity scale'],
    duration:3.2, input:'Run right from rest and jump at 0.9 s',
    markers:[mark(.4,'Run-up'),mark(.9,'Jump'),mark(1.45,'In flight'),mark(2.1,'Landing check')],
    presets:[preset('Spring', {speed:280,gravity:690,accel:525}),preset('Drift', {speed:325,gravity:430,accel:125})],
    controls:[control('speed','Jump speed',220,340,5,'px/s'),control('gravity','Gravity',400,900,10,'px/s²'),
      control('accel','Acceleration',75,600,25,'px/s²')],
    draw(c,t,{speed,gravity,accel},overlay) {
      const run = s => {
        const start = min(s,125/accel);
        return 54+.5*accel*start**2+125*(s-start);
      };
      const height = s => max(0,speed*s-.5*gravity*s*s);
      const age=t-.9,h=height(age),x=run(t),vx=min(125,accel*t);
      const vy = age>=0 && age<2*speed/gravity ? speed-gravity*age : 0;
      city(c,t);
      roof(c);
      for(let i=0;i<8;i++) box(c,67+i*50,230,18,2,'#574576');
      box(c,x-16,211,32,3,ink);
      if(overlay) {
        for(let s=0;s<2*speed/gravity;s+=.036) box(c,run(s+.9),211-height(s),2,2,paper);
        line(c,mint,1,x,213-h,x,213);
        vector(c,x+14,183-h,vx*.22,-vy*.15);
      }
      courier(c,x,213-h,t,{phase:x/6,run:vx/125,air:clamp(h/18),squash:.5*ramp(age,-.16,0)*(age<0)});
      return [metric('Height',h,'px'),metric('Up speed',vy,'px/s'),metric('Run speed',vx,'px/s'),metric('Air time',clamp(age,0,2*speed/gravity),'s')];
    }
  };

  const combat = {
    id:'combat', title:'Combat', question:'How long should a hit hang in the air?',
    prompt:'Match the windups, then add hitstop to B. Step through contact and watch the target stay still before knockback begins.',
    terms:['Telegraphing','Hitstop','Knockback','Hitbox'],
    duration:2.4, input:'Press attack at 0.3 s with a target in reach',
    markers:[mark(.3,'Attack'),mark(.65,'Early swing'),mark(1,'Late swing'),mark(1.55,'Recovery')],
    presets:[preset('Jab',{windup:250,stop:40,push:48}),preset('Cleave',{windup:650,stop:240,push:136})],
    controls:[control('windup','Windup',150,800,50,'ms'),control('stop','Hitstop',0,320,20,'ms'),
      control('push','Knockback',0,150,2,'px')],
    draw(c,t,{windup,stop,push},overlay) {
      const age=t-(300+windup)/1000;
      const held=clamp(age,0,stop/1000),s=age-held,local=t-held;
      const load=ramp(t,.3,.3+windup*.0007),strike=ramp(s,-.09,0),recover=ramp(s,.12,.5);
      const forward=strike-recover,dx=push*(1-(1-clamp(s/.61))**3);
      const x=172-load*12+forward*29+recover*12;
      const enemy=260+dx,y=210-sin(PI*clamp(s/.61))*push*.22;
      city(c,local,0,.38);
      roof(c,210);
      box(c,enemy-24,207,48,4,ink);
      // Brass sparring automaton.
      c.save();
      c.translate(enemy,y);
      c.rotate(.29*sin(PI*clamp(s/.61)));
      for(const side of [-1,1]) {
        box(c,side*9-5,-23,10,23,ink);
        box(c,side*9-8,-9,14,6,'#ae5c6d');
      }
      box(c,-20,-53,40,39,ink);
      box(c,-16,-55,32,37,'#a5556f');
      box(c,-16,-55,32,5,amber);
      box(c,-20,-46,33,12,'#442540');
      box(c,-18,-44,20,5,red);
      box(c,-18,-44,10,3,paper);
      box(c,7,-32,15,16,'#cd7374');
      box(c,7,-32,15,3,'#ffd290');
      if(s>=0 && s<.06) box(c,-20,-55,42,41,'#fff6dbbf');
      c.restore();
      courier(c,x,210,local,{size:1.4,squash:.64*load*(1-strike),arm:[11,-9]});
      const a=-.9-1.28*load+2.16*strike-1*recover;
      const hand=x+15;
      c.save();
      c.translate(hand,173);
      c.rotate(a);
      box(c,-12,-3,19,6,ink);
      box(c,2,-11,5,22,amber);
      poly(c,'#5bbed4',7,-5,52,-5,63,0,50,6,7,6);
      poly(c,paper,7,-5,52,-5,63,0,7,0);
      c.restore();
      if(s>=0 && s<.32) {
        const r=1-s/.32;
        glow(c,243,173,52*r,'#ffab5aee');
        for(let i=0;i<13;i++) {
          const angle=i*turn/13,d=(22+i*2)*(2-r);
          line(c,i%2?paper:amber,3*r,243+d*(1-r)*cos(angle),173+d*(1-r)*sin(angle),
            243+d*cos(angle),173+d*sin(angle));
        }
        star(c,243,173,12*r,paper);
      }
      if(overlay) {
        line(c,red,1,enemy-20,y-55,enemy+20,y-55,enemy+20,y,enemy-20,y,enemy-20,y-55);
        if(s>=0 && s<.12) box(c,hand,161,63,24,'#80ffd980');
        gauge(c,132,90,110,clamp((t-.3)*1000/windup),amber);
        if(s>=0) vector(c,260,128,push,0);
      }
      return [metric('To contact',max(0,-age*1000),'ms'),metric('Time frozen',held*1000,'ms'),metric('Target travel',dx,'px')];
    }
  };

  const light = {
    id:'light', title:'Lighting', question:'Why does the same lantern look hazy?',
    prompt:'Raise bloom and soften the shadow independently. This 2D approximation layers light shafts through dust and adds a glow around bright surfaces.',
    terms:['Light shafts','Volumetric lighting','Bloom','Exposure compensation'],
    duration:5, input:'Swing a shutter through a fixed lantern beam',
    markers:[mark(.75,'High'),mark(2.5,'Crossing'),mark(4.25,'Low')],
    presets:[preset('Sun dust',{mist:85,soft:22,bloom:75,ev:.5}),preset('Hard cut',{mist:40,soft:0,bloom:5,ev:-.5})],
    controls:[control('mist','Dust density',10,100,5,'%'),control('soft','Light radius',0,40,2,'px'),
      control('bloom','Bloom',0,100,5,'%'),control('ev','Exposure',-2,2,.25,'EV')],
    draw(c,t,{mist,soft,bloom,ev},overlay) {
      const lx=83,ly=80,bx=218+13*cos(t*PI/2.5),by=106-58*cos(t*PI/5);
      const gain = 2**ev, energy=mist/100*gain, halo=bloom/100*gain;
      city(c,t,0,.46);
      roof(c,224);
      // Arcade in silhouette. The beam aims slightly down onto the roof.
      for(const x of [22,455]) {
        box(c,x-23,0,46,226,ink);
        box(c,x-15,0,30,222,'#282042');
        box(c,x-11,0,4,220,'#413259');
        for (const y of [32,185,209]) {
          box(c,x-26,y,52,11,'#39294b');
          box(c,x-26,y,52,2,'#885064');
        }
        const side=x<100?1:-1;
        for(let i=0;i<10;i++) {
          const w=round((10-i)**2*.9);
          box(c,side===1?x+22:x-22-w,i*5,w,6,ink);
        }
      }
      // Sample a vertical emitter. Each source point projects its own sharp
      // silhouette, and their sum approximates an area-light penumbra.
      const end=432,d=end-lx,scale=d/(bx-lx),samples=soft?18:1;
      const top=ly-d*.11,bottom=ly+d*.51;
      c.save();
      path(c,[lx,ly-8,end,top,end,bottom,lx,ly+8]);
      c.clip();
      c.globalCompositeOperation='lighter';
      const beam=c.createLinearGradient(lx,ly,end,ly);
      beam.addColorStop(0,'#ffcb72');
      beam.addColorStop(.45,'#db8146');
      beam.addColorStop(1,'#723825');
      c.globalAlpha=min(1,clamp(energy*.78,0,1.8)/samples);
      for(let i=0;i<samples;i++) {
        const sy=ly+soft*((i+.5)/samples*2-1);
        poly(c,beam,0,0,end,0,end,sy+(by-14-sy)*scale,bx,by-14,bx,by+14,
          end,sy+(by+14-sy)*scale,end,270,0,270);
      }
      const rand=random(54);
      c.globalAlpha=clamp(energy);
      for(let i=0;i<134;i++) {
        const x=wrap(rand()*360+t*6,360)+78,y=rand()*204+5*cos(t*2+i);
        if(x<bx || abs(ly+(y-ly)*(bx-lx)/(x-lx)-(by))>14)
          box(c,x,y,i%13===0?2:1,1,i%4?'#ffd694ad':paper);
      }
      c.restore();
      box(c,bx-1,0,2,by-12,ink);
      for(let y=by-17;y>0;y-=9) box(c,bx-2,y,4,2,'#69455d');
      box(c,bx-9,by-14,18,28,ink);
      box(c,bx-8,by-14,3,28,amber);
      box(c,bx-5,by-11,11,22,'#4e3448');
      poly(c,'#ba6c53',bx,by-7,bx+4,by,bx,by+7,bx-4,by);
      box(c,20,69,66,6,ink);
      box(c,62,56,7,51,ink);
      poly(c,ink,65,60,98,48,98,112,65,100);
      box(c,70,58,9,44,'#713c58');
      box(c,79,56,9,48,'#ec8953');
      box(c,88,53,7,54,paper);
      box(c,58,63,39,3,amber);
      box(c,58,94,39,3,amber);
      glow(c,91,80,26+halo*36,'#ffb652bf');
      c.save();
      c.globalCompositeOperation='lighter';
      c.globalAlpha=clamp(halo);
      glow(c,98,80,105,'#ffad48c5');
      glow(c,bx-8,by,42,'#ff925995');
      glow(c,353,213,82,'#f67e4761');
      c.restore();
      box(c,323,222,58,3,ink);
      courier(c,354,224,t,{size:1.58,face:-1});
      if(ev<0) box(c,0,0,480,270,'rgba(8,6,21,'+(1-gain)*.56+')');
      else if(ev>0) box(c,0,0,480,270,'rgba(255,206,156,'+ev*.043+')');
      if(overlay) {
        for(const side of [-1,1]) {
          const y=ly+soft*side;
          line(c,mint,1,lx,y,bx,by-side*14,end,y+(by-side*14-y)*scale);
        }
        line(c,lilac,2,lx,ly-soft,lx,ly+soft);
        line(c,paper,1,lx,ly,end,top,lx,ly,end,bottom);
      }
      return [metric('Far edge blur',2*soft*(scale-1),'px'),metric('Beam gain',energy,'×'),metric('Glow gain',halo,'×')];
    }
  };

  function route(t) {
    // Accelerate, brake, wait and reverse on the same world-space path.
    return 440*ramp(t,0,2.8)-368*ramp(t,3.2,5.8);
  }
  const camera = {
    id:'camera',title:'Camera',question:'Can the player see the turn coming?',
    prompt:'Turn on overlays. The camera chases the projected position only when the mint dot leaves the frame inside the view.',
    terms:['Camera dead zone','Camera damping','Camera lookahead'],
    duration:6,input:'Sprint right, brake, then turn back',
    markers:[mark(1.4,'Sprint'),mark(3,'Stop'),mark(3.7,'Reverse'),mark(4.5,'Return')],
    presets:[preset('Scout',{zone:38,damp:110,lead:410}),preset('Drift',{zone:132,damp:410,lead:0})],
    controls:[control('zone','Dead zone width',0,160,2,'px'),control('damp','Damping time',0,500,10,'ms'),
      control('lead','Lookahead',0,500,10,'ms')],
    draw(c,t,{zone,damp,lead},overlay) {
      let camera=0,target=0,velocity=0;
      // Replay the fixed-step chase for random access during timeline scrubs.
      for(let f=1;f<=Math.ceil(t*60);f++) {
        const s=min(t,f/60),dt=s-(f-1)/60;
        velocity=(route(s+.001)-route(s-.001))/.002;
        target=route(s)+velocity*lead/1000;
        const error=target-camera;
        camera+=(error-clamp(error,-zone/2,zone/2))*(damp?1-Math.exp(-dt*1000/damp):1);
      }
      const x=240+route(t)-camera;
      city(c,t,camera);
      roof(c,213,camera);
      for(let i=-2;i<=5;i++) {
        const u=240+180*i-camera;
        box(c,u-12,239,24,2,i%2?amber:lilac);
        box(c,u-3,232,6,5,mint);
      }
      courier(c,x,213,t,{face:t<3.2?1:-1,run:abs(velocity)/236,phase:route(t)/6,size:1.2});
      if(overlay) {
        box(c,240-zone/2,22,zone,198,'#78ffda16');
        for(const s of [-1,1]) line(c,mint,1,240+s*zone/2,22,240+s*zone/2,220);
        line(c,mint,1,x,132,240+target-camera,132);
        disc(c,240+target-camera,132,4,mint);
        star(c,240,116,4,paper);
      }
      return [metric('Screen X',x,'px'),metric('Lead',target-route(t),'px'),metric('Camera X',camera,'px')];
    }
  };

  // A small height field bakes a domed shield with inset rings and a star.
  // Cache the normals so a light sweep only needs a dot product per texel.
  const shield = [];
  function relief(x,y) {
    const r=hypot(x,y);
    const starRadius=24+14*cos(4*Math.atan2(y,x));
    return 5*clamp(1-abs(r-62)/5)+3*clamp(1-abs(r-49)/3)+6*clamp((starRadius-r)/5);
  }
  for(let x=-70;x<=70;x+=2) for(let y=-70;y<=70;y+=2) {
    const r=hypot(x,y);
    if(r>70) continue;
    shield.push({x,y,z:Math.sqrt(100**2-r*r),ridge:r>58||r<24+14*cos(4*Math.atan2(y,x)),
      dx:(relief(x-1,y)-relief(x+1,y))*50,dy:(relief(x,y-1)-relief(x,y+1))*50});
  }
  const materials = {
    id:'materials',title:'Materials',question:'Why does a highlight turn into a streak?',
    prompt:'Watch the reflection cross the star. This simplified shader uses a generated normal map, a tinted specular highlight and a diffuse base.',
    terms:['Normal map','Roughness map','Metallic map'],
    duration:4,input:'Sweep one key light across a round shield',
    markers:[mark(.6,'Left'),mark(2,'Center'),mark(3.4,'Right')],
    presets:[preset('Forged',{rough:18,metal:95,normal:90}),preset('Clay',{rough:78,metal:5,normal:15})],
    controls:[control('rough','Roughness',0,100,1,'%'),control('metal','Metalness',0,100,5,'%'),
      control('normal','Normal strength',0,150,5,'%')],
    draw(c,t,{rough,metal,normal},overlay) {
      const angle=(t/4-.5)*2.7,lx=sin(angle),ly=-.28,lz=cos(angle);
      const l=hypot(lx,ly,lz),half=hypot(lx,ly,lz+l);
      city(c,t,0,.64);
      roof(c,232);
      for(const x of [135,345]) {
        box(c,x-4,53,8,179,ink);
        box(c,x-2,53,2,179,'#716084');
        poly(c,'#682f55',x-22,67,x+22,67,x+22,166,x,187,x-22,166);
        poly(c,'#aa5267',x-17,70,x-6,70,x-6,169,x-17,159);
        line(c,amber,2,x-21,155,x,176,x+21,155);
        box(c,x-26,64,52,4,amber);
        star(c,x,49,4,paper);
      }
      glow(c,240+lx*158,36,69,'#fff7d7c8');
      disc(c,240+lx*158,36,5,paper);
      box(c,204,190,72,44,ink);
      box(c,194,217,92,13,'#4c3657');
      box(c,194,217,92,2,amber);
      disc(c,240,136,76,ink);
      disc(c,240,134,73,'#b57465');
      const m=metal/100,u=rough/100;
      let peak=0,area=0;
      for(const p of shield) {
        const nx=p.x+p.dx*normal/100,ny=p.y+p.dy*normal/100,n=hypot(nx,ny,p.z);
        const dot=nx*lx+ny*ly+p.z*lz;
        const diffuse=clamp(dot/(l*n));
        const spec=clamp((dot+p.z*l)/(n*half))**(3+235*(1-u)**3);
        const shine=spec*(1.55-u)*(.5+.7*m);
        peak=max(peak,shine);
        if(spec>.5) area+=4;
        const base=(p.ridge?[246,159,63]:[59,151,177]);
        const color=base.map((v,i)=>round(min(255,v*(.15+diffuse*(.85-.72*m))
          +shine*mix(245,v,m)+[21,13,43][i]*(1-diffuse))));
        box(c,239+p.x,133+p.y,2,2,'rgb('+color.join(',')+')');
        if(overlay && p.x%20===0 && p.y%20===0) vector(c,240+p.x,134+p.y,14*nx/n,14*ny/n,paper);
      }
      if(overlay) line(c,mint,1,240+lx*158,36,240,134);
      return [metric('Light angle',angle*180/PI,'°'),metric('Peak specular',peak,'×'),metric('Half-power area',area,'px²')];
    }
  };

  const animation = {
    id:'animation',title:'Animation',question:'Can the boots stay planted on the steps?',
    prompt:'Pause on a step and vary Foot IK. The joint overlay shows a two-link leg approximation and the target for the planted boot.',
    terms:['Animation blending','Foot IK','Anticipation','Squash and stretch','Blend curve'],
    duration:4.6,input:'Crouch, push off, then cross a stepped roof',
    markers:[mark(.36,'Crouch'),mark(.7,'Push-off'),mark(2,'Climb'),mark(3.8,'Descent')],
    presets:[preset('Careful',{run:12,ik:100,delay:450,squash:30,ease:90}),
      preset('Hurry',{run:90,ik:15,delay:220,squash:75,ease:20})],
    controls:[control('run','Run blend',0,100,1,'%'),control('ik','Foot IK',0,100,5,'%'),
      control('delay','Anticipation',100,600,10,'ms'),control('squash','Squash',0,100,5,'%'),
      control('ease','Ease swing',0,100,5,'%')],
    draw(c,t,{run,ik,delay,squash,ease},overlay) {
      const size=2.25,blend=run/100,weight=ik/100,age=t-delay/1000;
      const pace=2.3+blend*1.8,step=30+blend*9;
      const phase=max(age,0)*pace,number=floor(phase),q=phase-number;
      const ground=x=>213-13*clamp(4-abs(floor((x+36)/72)-4),0,4);
      const position=phase*step,scroll=position-223;
      const floorY=mix(ground(number*step),ground((number+1)*step),smooth(q));
      const crouch=(age<0 ? ramp(t,0,delay/1000) : 1-ramp(age,0,.22))*squash/100;
      const poseRun=age<0?0:.3+blend*.7;
      const hip=-18+abs(sin(phase*PI))*poseRun*2+crouch*8;
      const stride=mix(q,smooth(q),ease/100);
      const feet=[];
      let gap=0;
      city(c,t,scroll,.28);
      for(let i=-1;i<=8;i++) {
        const idx=floor((scroll+36)/72)+i,x=idx*72-36-scroll,y=ground(idx*72);
        box(c,x,y,72,270-y,ink);
        box(c,x,y,71,11,'#7b5479');
        box(c,x,y,71,3,'#f9b299');
        box(c,x+5,y+5,49,2,'#986688');
        box(c,x+3,y+13,66,23,'#302346');
        box(c,x+7,y+16,59,18,'#211935');
        box(c,x+30,y+20,11,4,amber);
      }
      for(const moving of [false,true]) {
        const x=(number+(moving?(2*stride-1):0))*step;
        const lift=moving?sin(q*PI)*(15+blend*22):0;
        const footY=mix(floorY,ground(x),weight)-lift;
        feet[(number+Number(moving))%2]=[(x-position)/size,(footY-floorY)/size-hip];
        if(!moving) {
          gap=footY-ground(x);
          if(overlay) ring(c,x-scroll,ground(x),8,amber,2);
        }
      }
      courier(c,223,floorY,t,{size,phase:phase*PI,run:poseRun,squash:crouch,feet,rig:overlay});
      if(overlay) gauge(c,190,50,66,q,mint);
      return [metric('Cadence',age<0?0:pace,'steps/s'),metric('Boot offset',gap,'px'),metric('Travel',position,'px')];
    }
  };

  // Top-down sight rays stop on the first face of the rooftop vent.
  const wall={x:298,y:42,w:44,h:133};
  function sightRange(x,y,angle,range) {
    const dx=cos(angle),dy=sin(angle);
    if(dx<=0) return range;
    const left=max(0,(wall.x-x)/dx),right=(wall.x+wall.w-x)/dx;
    if(abs(dy)<1e-7) return y>=wall.y && y<=wall.y+wall.h ? min(range,left) : range;
    const a=(wall.y-y)/dy,b=(wall.y+wall.h-y)/dy;
    const entry=max(left,min(a,b));
    return entry<=min(right,max(a,b)) ? min(range,entry) : range;
  }
  function guardState(t,v) {
    let x=82,y=141,px=248,py=247,seenX=x,seenY=y,suspicion=0,visible=false;
    let state='patrol',dir=1;
    const move=(tx,ty,dt)=>{
      // A long sight range can pick up the courier again during a search.
      // Guide the guard around the same corners, in either direction.
      const left=wall.x-20,right=wall.x+wall.w+20,bottom=wall.y+wall.h+20;
      const near=tx>x?left:right,far=tx>x?right:left;
      const crosses=edge=>min(x,tx)<edge && max(x,tx)>edge;
      const corner=y<bottom && crosses(near) ? near : ty<bottom && crosses(far) ? far : null;
      if(corner!==null) {tx=corner;ty=bottom;}
      const distance=hypot(tx-x,ty-y),f=min(1,dt*120/max(.001,distance));
      x=mix(x,tx,f);
      y=mix(y,ty,f);
      return corner===null && distance<1;
    };
    for(let i=0;i<=floor(t*60);i++) {
      const time=i/60,dt=i===0?0:1/60;
      // Double back below the vent before crossing, then turn up behind it.
      // Leave room for the courier's head and trailing scarf at each corner.
      px=248+161*ramp(time,1.78,2.55);
      py=247-101*ramp(time,0,1.4)+75*ramp(time,1.45,1.93)-128*ramp(time,2.42,3.06);
      const angle=Math.atan2(py-y,px-x);
      visible=abs(angle)<=v.cone*PI/360 && hypot(px-x,py-y)<sightRange(x,y,angle,v.range);
      if(visible) {seenX=px;seenY=py;}
      if(state==='patrol') {
        suspicion=clamp(suspicion+(visible?1000/v.notice:-1.1)*dt);
        if(suspicion>=1) state='alert';
        else {
          x+=dir*14*dt;
          if(x>155||x<76) dir=-dir;
        }
      } else if(state==='alert') {
        if(!visible) state='investigate';
      } else if(state==='investigate') {
        if(move(seenX,seenY,dt)) state='return';
      } else {
        suspicion=clamp(suspicion-dt);
        if(move(82,141,dt)) {state='patrol';dir=1;}
      }
    }
    return {x,y,px,py,seenX,seenY,suspicion,state,visible};
  }
  const ai = {
    id:'ai',title:'Stealth AI',question:'Can the courier slip past the guard?',
    prompt:'Narrow the cone or slow suspicion gain. At full suspicion the guard waits for cover, checks the last sighting, then returns to patrol.',
    terms:['Vision cone','Line of sight','Alert states','Patrol route'],
    duration:8,input:'Enter the cone and retreat behind a roof vent',
    markers:[mark(1.4,'In view'),mark(2.7,'Cover'),mark(4,'Search'),mark(7.5,'Patrol check')],
    presets:[preset('Watchful',{cone:82,range:245,notice:650}),preset('Distracted',{cone:36,range:165,notice:1900})],
    controls:[control('cone','Vision cone',20,110,2,'°'),control('range','Sight range',100,290,5,'px'),
      control('notice','Time to alert',200,2500,50,'ms')],
    draw(c,t,v,overlay) {
      const {x,y,px,py,seenX,seenY,suspicion,state,visible}=guardState(t,v);
      const tint=state==='patrol'?(visible?amber:mint):state==='return'?lilac:red;
      city(c,t,0,.55);
      box(c,18,19,444,241,ink);
      for(let j=0;j<8;j++) for(let i=0;i<11;i++) {
        const u=20+i*40,w=21+j*30;
        box(c,u,w,39,29,(i+j)%3?'#302744':'#352b4c');
        box(c,u,w,39,1,'#504063');
        box(c,u+3,w+4,3,2,'#574769');
      }
      for(let i=0;i<8;i++) box(c,76+i*11,142,6,2,lilac);
      for(const sx of [34,445]) for(const sy of [36,242]) {
        box(c,sx-4,sy-4,8,8,amber);
        glow(c,sx,sy,27,'#ff915da1');
      }
      const rays=[x,y];
      for(let i=-60;i<=60;i++) {
        const a=i/60*v.cone*PI/360,r=sightRange(x,y,a,v.range);
        rays.push(x+cos(a)*r,y+sin(a)*r);
      }
      poly(c,tint+'36',...rays);
      line(c,tint,1,...rays,x,y);
      const {x:u,y:w,h}=wall;
      box(c,u,w,44,h,ink);
      box(c,u+2,w+2,40,h-6,'#694e72');
      for(let j=0;j<11;j++) {
        box(c,u+5,w+6+j*11,34,8,'#31253e');
        box(c,u+5,w+6+j*11,34,2,'#99778d');
      }
      if(overlay) {
        line(c,visible?mint:red,1,x,y,px,py);
        if(state!=='patrol') {
          line(c,amber,1,x,y,seenX,seenY);
          ring(c,seenX,seenY,11,amber);
          star(c,seenX,seenY,4,paper);
        }
      }
      courier(c,px,py+13,t,{size:.8,run:t<3.06?.8:0});
      disc(c,x,y,16,ink);
      disc(c,x,y-3,13,'#91637d');
      box(c,x-10,y-10,23,15,'#563952');
      box(c,x-3,y-8,19,9,ink);
      box(c,x+7,y-6,10,4,tint);
      glow(c,x+12,y-4,17,tint+'72');
      gauge(c,x-20,y-31,40,suspicion,tint);
      if(state==='alert'||state==='investigate') {
        box(c,x-2,y-55,4,11,red);
        box(c,x-2,y-42,4,4,paper);
      }
      return [metric('In sight',Number(visible)),metric('Suspicion',suspicion*100,'%'),
        metric('Investigating',Number(state==='investigate')),metric('Separation',hypot(px-x,py-y),'px')];
    }
  };

  function mixState(t,v) {
    const y=42+135*ramp(t,.45,2.8),x=300+93*ramp(t,.3,3.9);
    const distance=hypot(x-85,y-174);
    const behind=174+(y-174)*(219-85)/(x-85)>=120;
    const muffled=behind?v.block/100:0;
    const attenuation=(100/distance)**(v.falloff/100);
    const pulse=Math.exp(-wrap(t,.75)*5);
    const signal=pulse*(1-.82*muffled)*attenuation;
    const wet=signal*v.wet/100,bed=1-pulse*v.duck/100;
    return {x,y,distance,behind,muffled,signal,wet,bed};
  }
  let audio;
  function makeAudio(ac) {
    const master=ac.createGain(),bell=ac.createGain(),bed=ac.createGain(),wet=ac.createGain();
    const filter=ac.createBiquadFilter(),reverb=ac.createConvolver();
    const impulse=ac.createBuffer(1,round(ac.sampleRate*1.15),ac.sampleRate);
    const data=impulse.getChannelData(0),rand=random(772);
    for(let i=0;i<data.length;i++) data[i]=(rand()*2-1)*(1-i/data.length)**4;
    reverb.buffer=impulse;
    master.gain.value=0;
    master.connect(ac.destination);
    for(const [hz,out,level] of [[440,filter,.48],[881,filter,.26],[1322,filter,.16],
      [110,bed,.12],[164.8,bed,.07],[220.4,bed,.05]]) {
      const osc=ac.createOscillator(),levelNode=ac.createGain();
      levelNode.gain.value=level;
      osc.frequency.value=hz;
      osc.connect(levelNode).connect(out);
      osc.start();
    }
    filter.connect(bell).connect(master);
    filter.connect(wet).connect(reverb).connect(master);
    bed.connect(master);
    return {ac,master,bell,wet,bed,filter};
  }
  async function closeAudio(ac) {
    try { await ac.close(); } catch { /* Already closed or device lost. */ }
  }
  function sound(t,v,playing) {
    if(!audio && !playing) return;
    if(!audio && !window.AudioContext) throw new Error('Web Audio is unavailable.');
    const starting=!audio;
    const ac=audio?.ac ?? new window.AudioContext();
    try {
      if(starting) audio=makeAudio(ac);
      const {master,bell,wet,bed,filter}=audio;
      if(!playing) {
        master.gain.setTargetAtTime(0,ac.currentTime,.006);
        window.setTimeout(()=>closeAudio(ac),60);
        audio=null;
        return;
      }
      const m=mixState(t,v);
      for(const [param,value] of [[master.gain,.085],[bell.gain,m.signal],[wet.gain,m.wet],
        [bed.gain,m.bed],[filter.frequency,5200-4900*m.muffled]]) {
        param.setTargetAtTime(value,ac.currentTime,.012);
      }
      if(starting && ac.state==='suspended') {
        return ac.resume().catch(error=>{
          // Mute, solo changes and navigation can retire this context first.
          if(audio?.ac!==ac) return;
          audio=null;
          closeAudio(ac);
          throw error;
        });
      }
    } catch(error) {
      audio=null;
      closeAudio(ac);
      throw error;
    }
  }
  const audioScene = {
    id:'audio',title:'Audio',question:'What changes when a bell moves behind a wall?',
    prompt:'Watch the mint bell, lilac reverb send and gold backing meters. They show gain targets in a simple distance and wall model.',
    terms:['Distance attenuation','Audio occlusion','Reverb send','Audio ducking'],
    duration:4.5,input:'Lower the bell behind a wall as it chimes',
    markers:[mark(.76,'Clear'),mark(1.51,'Approach'),mark(2.26,'Blocked'),mark(3.76,'Far')],
    presets:[preset('Courtyard',{falloff:45,block:15,wet:60,duck:70}),preset('Sealed',{falloff:100,block:90,wet:5,duck:10})],
    controls:[control('falloff','Distance exponent',0,160,5,'%'),control('block','Occlusion',0,100,5,'%'),
      control('wet','Reverb send',0,100,5,'%'),control('duck','Backing duck',0,100,5,'%')],
    sound,
    draw(c,t,v,overlay) {
      const {x,y,distance,behind,signal,wet,bed}=mixState(t,v);
      city(c,t,0,.41);
      roof(c,212);
      courier(c,85,212,t,{size:1.28});
      box(c,224,124,32,88,ink);
      for(let j=0;j<7;j++) {
        box(c,226,124+12*j,28,11,'#45325a');
        box(c,226,124+12*j,28,2,'#895978');
      }
      box(c,219,120,42,5,'#af7982');
      box(c,x-1,0,2,y-13,ink);
      for(let i=0;i<4;i++) {
        const p=wrap(i/4+t/.75,1);
        ring(c,x,y,16+p*64,'rgba(120,255,218,'+(.85*(1-p))+')',2);
      }
      glow(c,x,y,38,'#80ffc99a');
      poly(c,'#399e93',x-14,y+10,x-9,y+3,x-7,y-10,x,y-16,x+7,y-10,x+9,y+3,x+14,y+10);
      box(c,x-13,y+6,26,4,mint);
      box(c,x-5,y-9,4,12,paper);
      disc(c,x,y+13,3,amber);
      if(overlay) {
        line(c,behind?red:mint,1.5,85,174,x,y);
        ring(c,85,174,100,lilac);
      }
      gauge(c,40,239,105,signal,mint);
      gauge(c,187,239,105,wet,lilac);
      gauge(c,334,239,105,bed,amber);
      return [metric('Distance',distance,'px'),metric('Bell gain',signal*100,'%'),
        metric('Reverb input',wet*100,'%'),metric('Backing gain',bed*100,'%')];
    }
  };

  function crystal(c,x,y,r,a,col) {
    c.save();
    c.translate(x,y);
    c.rotate(a);
    poly(c,col,0,-r*1.8,r*.65,0,0,r*1.35,-r*.65,0);
    poly(c,'#ffffffb0',0,-r*1.8,0,-r*.2,-r*.65,0);
    poly(c,'#3f246e85',0,-r*.2,0,r*1.35,r*.65,0);
    line(c,paper,max(.7,r*.07),-r*.65,0,0,-r*1.8,r*.65,0);
    c.restore();
  }
  const vfx = {
    id:'vfx',title:'VFX',question:'Does a burst read as sparks or heavy shards?',
    prompt:'Match the shard count and compare the dotted launch directions. The seed fixes angles and speeds while gravity and lifetime change the paths.',
    terms:['Particle burst','Particle lifetime','Trail effect','Seeded randomness'],
    duration:2.6,input:'Shatter one crystal at 0.5 s with a fixed seed',
    markers:[mark(.35,'Charge'),mark(.5,'Burst'),mark(.9,'Spread'),mark(1.6,'Fall')],
    presets:[preset('Sparks',{count:56,speed:165,gravity:125,life:1550,trail:110}),
      preset('Splinters',{count:16,speed:110,gravity:340,life:950,trail:15})],
    controls:[control('count','Shard count',5,80,1),control('speed','Launch speed',70,190,5,'px/s'),
      control('gravity','Gravity',50,450,5,'px/s²'),control('life','Lifetime',500,1950,50,'ms'),
      control('trail','Trail length',0,180,5,'ms')],
    draw(c,t,{count,speed,gravity,life,trail},overlay,seed=42) {
      const age=t-.5,rand=random(seed);
      city(c,t,0,.65);
      roof(c,221);
      box(c,186,206,108,15,'#3e2959');
      box(c,204,182,72,25,'#251e42');
      box(c,196,177,88,8,'#734897');
      box(c,196,177,88,2,lilac);
      for(let i=0;i<5;i++) box(c,211+i*14,191,4,10,'#9b63bc');
      glow(c,240,126,92,'#b251ee68');
      courier(c,88,221,t,{size:1.2});
      if(age<0) {
        glow(c,240,126,41+t*63,'#93ffdec9');
        crystal(c,240,126+3*cos(t*7),23,sin(t*7)*.08,mint);
      } else if(age<.4) {
        ring(c,240,126,16+age*180,'rgba(255,238,188,'+(1-age/.4)+')',3);
        glow(c,240,126,78-age*160,'#fff2c399');
      }
      let alive=0,farthest=0;
      for(let i=0;i<count;i++) {
        const angle=(rand()-.5)*PI*1.38,v=speed*(.47+.53*rand());
        const vx=sin(angle)*v,vy=-cos(angle)*v;
        const end=life/1000*(.62+.38*rand()),spin=rand()*10-5;
        const r=2+rand()*4,color=[mint,lilac,amber,'#f38aff'][i%4];
        const yAt=s=>126+vy*s+gravity*s*s/2;
        if(overlay) for(let n=1;n<=4;n++) box(c,240+vx*.07*n,126+vy*.07*n,1,1,paper);
        if(age<0||age>end||yAt(age)>220) continue;
        const a=max(0,age-trail/1000),x=240+vx*age,y=yAt(age);
        alive++;
        farthest=max(farthest,hypot(x-240,y-126));
        if(trail) line(c,color+'88',2,240+vx*a,yAt(a),x,y);
        crystal(c,x,y,r*clamp((end-age)*4,.2,1),angle+spin*age,color);
      }
      if(overlay && alive) ring(c,240,126,farthest,mint);
      return [metric('Live shards',alive),metric('Spread radius',farthest,'px'),
        metric('Burst age',max(0,age),'s')];
    }
  };

  window.LabScenes = [movement,combat,light,camera,materials,animation,ai,audioScene,vfx];
})();
