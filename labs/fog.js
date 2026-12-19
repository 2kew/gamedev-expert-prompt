(() => {
  'use strict';
  const $ = selector => document.querySelector(selector);
  const cards = [...document.querySelectorAll('[data-view]')];
  const W = 960, H = 540;
  function surface() {
    const canvas = document.createElement('canvas');
    canvas.width = W;
    canvas.height = H;
    return canvas.getContext('2d');
  }
  const c = surface();
  if (!c) return;
  const clear = surface(), distance = surface(), height = surface(), local = surface(), light = surface();
  const effects = {distance, height, local, light};

  // Paint from back to front. The silhouette of each plane is its coverage mask.
  // Its river level gives a different projected waterline at each depth.
  function layer(d, water, painter) {
    c.clearRect(0,0,W,H);
    painter();
    for (const view of [clear,distance,height,local,light]) view.drawImage(c.canvas,0,0);
    const haze = surface();
    haze.drawImage(c.canvas,0,0);
    haze.globalCompositeOperation = 'source-in';
    const depthTint = gradient(18,280,'#eebbb2','#f9d3b3','#eddee4','#b0bddb');
    haze.fillStyle = depthTint;
    haze.globalAlpha = Math.min(1,d*d*1.55);
    haze.fillRect(0,0,W,H);
    haze.globalAlpha = 1;
    distance.drawImage(haze.canvas,0,0);
    if (!d) {
      distance.fillStyle = gradient(0,135,"#ffeaca00","#f9d3b3");
      distance.fillRect(0,0,W,H);
    }
    if (water) {
      haze.globalCompositeOperation = 'copy';
      haze.drawImage(c.canvas,0,0);
      haze.globalCompositeOperation = 'source-in';
      const band = haze.createLinearGradient(0,water-105,0,water+12);
      band.addColorStop(0,'#efe5ff00');
      band.addColorStop(.4,'#f7eeff44');
      band.addColorStop(.78,'#d0dafaef');
      band.addColorStop(1,'#becfe9eb');
      haze.fillStyle = band;
      haze.fillRect(0,0,W,H);
      height.drawImage(haze.canvas,0,0);
    }
  }
  let seed = 72891;
  const random = () => (seed = seed * 16807 % 2147483647) / 2147483647;
  const range = (a,b) => a + (b-a)*random();
  function gradient(y,end,...colors) {
    const g = c.createLinearGradient(0,y,0,end);
    colors.forEach((color,i) => g.addColorStop(i/(colors.length-1),color));
    return g;
  }
  function path(color,points,width=0) {
    c.beginPath();
    for (let i=0;i<points.length;i+=2) c.lineTo(points[i],points[i+1]);
    if (width) {
      c.strokeStyle = color;
      c.lineWidth = width;
      c.stroke();
    } else {
      c.fillStyle = color;
      c.fill();
    }
  }
  const poly = (color,...points) => path(color,points);
  const line = (color,width,...points) => path(color,points,width);
  function oval(color,x,y,w,h) {
    c.fillStyle = color;
    c.beginPath();
    c.ellipse(x,y,w,h,0,0,Math.PI*2);
    c.fill();
  }
  function glow(x,y,r,color) {
    const g = c.createRadialGradient(x,y,0,x,y,r);
    g.addColorStop(0,color);
    g.addColorStop(1,color.slice(0,7)+'00');
    oval(g,x,y,r,r);
  }
  function pine(x,y,h,color,edge) {
    line(color,h*.027,x,y,x,y-h);
    for (let i=0;i<10;i++) {
      const top = y-h+i*h*.08, w = h*(.04+i*.014)*range(.7,1.2);
      for (const side of [-1,1]) {
        const dx = w*side, bottom = top+h*range(.13,.22);
        poly(color,x,top,x+dx*.55,bottom-h*.06,x+dx,bottom,x+dx*.42,bottom-h*.018,x,bottom+h*.018);
        if (edge && side === (x<420 ? 1 : -1))
          poly(edge,x,top,x+dx,bottom,x+dx*.28,bottom-h*.05);
      }
    }
  }
  function hillside(profile,base,top,bottom,size) {
    const contour = [];
    for (let i=2;i<profile.length;i+=2) {
      for (let x=profile[i-2];x<profile[i];x+=3) {
        const t=(x-profile[i-2])/(profile[i]-profile[i-2]);
        const y=profile[i+1]*t+profile[i-1]*(1-t)+range(-3,3);
        contour.push(x,y);
        pine(x,y+6,range(size*.25,size),top);
      }
    }
    path(gradient(170,base,top,bottom),[...contour,960,base,0,base]);
  }

  layer(0,0,() => {
    c.fillStyle=gradient(0,258,'#788aca','#e9b5b1','#ffda93','#f49571');
    c.fillRect(0,0,W,H);
    glow(418,78,220,'#fff8adf0');
    for (let i=0;i<95;i++) {
      const x=range(0,960), y=range(0,150), w=range(12,170);
      poly('#ffe7c452',x-w,y,x-w*.3,y-2,x,y-range(2,9),x+w*.32,y-3,x+w,y);
    }
    oval('#fffde4',418,78,30,30);
    for (let i=0;i<7;i++) {
      const x=range(483,578), y=range(48,94), w=range(4,10);
      line('#51445e',1.6,x-w,y-2,x-3,y-2,x,y+1,x+3,y-3,x+w,y-5);
    }
  });
  layer(.94,235,() => {
    poly(gradient(45,240,'#605780','#a189aa','#eca991'),0,91,102,118,172,66,230,105,272,43,302,82,319,71,388,144,440,126,520,171,604,107,645,122,715,39,746,76,765,67,840,135,960,65,960,300,0,300);
    poly('#504c77',272,43,302,82,319,71,388,144,472,196,329,146,306,120,297,135);
    poly('#ffcfad',272,43,273,78,284,95,263,82,232,126,238,102,216,119);
    poly('#fce1bf',319,71,349,106,323,90,317,102,313,88,298,101);
    poly('#ffcfaa',715,39,695,97,684,88,670,115,672,97,645,122);
    poly('#494974',715,39,746,76,765,67,840,135,877,194,776,160,730,113,736,132,698,98);
    poly('#fdd8bd',715,39,746,76,765,67,792,99,762,82,745,99,732,75,728,89);
    poly('#655782',0,68,101,125,172,66,177,98,238,153,332,198,0,220);
    poly('#ffccad',172,66,191,82,213,118,183,102,174,113,159,101,127,120);
    hillside([0,105,133,169,237,140,393,209,482,180,530,201,702,126,831,148,960,118],277,'#786b91','#dfa897',13);
  });
  layer(.67,270,() => hillside([0,90,105,125,217,181,309,192,485,244,594,201,716,183,860,113,960,87],282,'#485681','#9e8191',24));
  layer(.44,284,() => hillside([0,143,160,182,306,232,448,268,530,253,632,236,766,176,960,140],294,'#284764','#657a8a',43));

  // Mirrored forest, broken into horizontal glints by the current.
  layer(.27,356,() => {
    c.fillStyle=gradient(273,540,'#ffe0ac','#bda4b1','#538597','#1f4963');
    c.fillRect(0,273,W,H-273);
    c.save();
    c.translate(0,550);
    c.scale(1,-1);
    c.globalAlpha=.24;
    c.drawImage(clear.canvas,0,0);
    c.restore();
    for (let i=0;i<1600;i++) {
      const y=range(274,540), x=range(230,890);
      line(Math.abs(x-427)<range(5,80)?'#ffdfa6bd':random()<.5?'#a2deea68':'#112b5780',range(.5,3),x,y,x+range(2,45),y);
    }
  });
  function bank(points,color) {
    path(color,points);
    path('#ffcd8b',points.slice(0,-4),3);
  }
  layer(.33,317,() => {
    bank([0,265,452,273,536,284,393,295,296,318,0,362,0,390,0,310],'#283952');
    bank([960,260,607,263,488,273,634,283,580,301,457,314,641,319,960,338,960,310,960,276],'#324663');
    for (let i=0;i<90;i++) {
      const x=range(0,388);
      pine(x,287+range(-12,14),range(22,85)*(1.6-x/400),'#1c374d','#b88668');
    }
    for (let i=0;i<80;i++) {
      const x=range(668,960);
      pine(x,294+range(-10,12),range(46,155),'#163448','#6f7870');
    }
  });

  function windowLight(x,y,w,h) {
    c.fillStyle='#ffb34e';
    c.fillRect(x,y,w,h);
    line('#5e302d',2,x+w/2,y,x+w/2,y+h);
    line('#5e302d',2,x,y+h*.4,x+w,y+h*.4);
    line('#f98843',2,x-2,y+h,x+w+2,y+h);
    glow(x+w/2,y+h/2,30,'#ffad473d');
  }
  function house(x,y,s) {
    c.save();
    c.translate(x,y);
    c.scale(s,s);
    poly('#352736',72,-91,72,-136,87,-134,87,-88);
    line('#ffae61',4,72,-91,72,-136,89,-136);
    poly('#9c5136',0,0,0,-73,36,-117,74,-72,74,0);
    poly('#482a34',74,0,74,-72,135,-80,135,-7);
    for (let i=0;i<10;i++) line('#693a36',2,0,-i*7,74,-i*7,135,-i*7-7);
    for (const dx of [1,22,51,73,100,132]) line('#352433',5,dx,0,dx,-75);
    line('#342331',6,0,-34,74,-34,135,-40);
    poly('#392638',-12,-68,35,-132,106,-139,148,-81,79,-67,36,-118);
    poly('#914137',36,-132,106,-139,148,-81,79,-72);
    for (let i=0;i<8;i++) line('#582834',2,41+i*5,-126+i*7,108+i*5,-132+i*7);
    line('#ffb651',5,-12,-68,35,-132,106,-139);
    line('#e67736',4,35,-132,79,-72,148,-81);
    windowLight(28,-92,15,20);
    for (const dx of [7,30,56,82,112]) windowLight(dx,-61,12,17);
    windowLight(30,-27,15,27);
    c.restore();
  }
  layer(.22,318,() => {
    bank([960,414,795,384,741,348,577,329,598,313,670,296,960,270,960,350,960,415],'#152d3f');
    poly('#956343',588,322,644,298,775,281,902,309,791,328,688,321);
    house(737,297,.59);
    house(622,316,1);
    for (const [r,color] of [[38,'#231e2b'],[33,'#a55d38'],[28,'#2b2330']]) oval(color,603,302,r,r);
    for (let i=0;i<12;i++) {
      const a=i*Math.PI/6;
      line('#c47845',4,603,302,603+Math.cos(a)*36,302+Math.sin(a)*36);
    }
    oval('#3d2730',603,302,8,8);
    oval('#fbaf56',600,299,4,4);
    for (let i=0;i<85;i++) {
      const x=range(759,960), y=range(302,363);
      oval(['#482e37','#8e4835','#da6b36','#f5923b'][i%4],x,y,range(4,19),range(4,15));
    }
    for (const x of [803,866,935,908]) pine(x,365,range(190,330),'#102936','#43605e');
  });

  // Deck, ties and rails converge at the doorway.
  layer(.16,345,() => {
    for (const x of [362,486,584]) {
      const y=447-(x-295)*.32;
      line('#142738',14,x,y-15,x,y+41);
      line('#a36040',3,x-6,y-15,x-6,y+37);
      line('#241f2e',9,x,y+22,x+51,y-22);
    }
    poly('#301e29',215,387,626,312,670,323,305,456);
    for (let i=0;i<40;i++) {
      const t=1-Math.pow(1-i/40,1.6);
      line(i%3===0?'#d59058':'#986042',3+7*(1-t),215+411*t,387-75*t,305+365*t,444-121*t);
    }
    function rail(x,y,u,v) {
      for (let i=0;i<=8;i++) {
        const t=1-Math.pow(1-i/8,1.5), px=x+(u-x)*t, py=y+(v-y)*t, w=13-8*t;
        line('#362530',w,px,py+7,px,py-50+31*t);
        line('#ffb461',w*.24,px-w*.38,py,px-w*.38,py-50+31*t,px+w*.4,py-50+31*t);
      }
      line('#402633',7,x,y-39,u,v-15);
      line('#ffb45e',2,x,y-43,u,v-18);
    }
    rail(215,387,626,312);
    rail(305,444,670,323);
  });

  // Wind-stretched wisps over the floodplain.
  c.clearRect(0,0,W,H);
  c.save();
  c.scale(1,.14);
  for (let i=0;i<100;i++) {
    const x=range(230,830), y=range(313,539);
    glow(x,y/.14,range(45,201),i%2?'#ffefff47':'#9aaedf36');
  }
  c.restore();
  height.drawImage(c.canvas,0,0);

  // A feathered pocket behind the sign. Several lobes soften the volume boundary.
  c.clearRect(0,0,W,H);
  c.save();
  c.translate(454,379);
  c.scale(1,.43);
  for (let i=0;i<45;i++) glow(range(-139,132),range(-61,61),range(86,216),'#b2dce956');
  c.restore();
  local.drawImage(c.canvas,0,0);

  // Project a fan of illuminated gaps across the mill, behind the close trees.
  c.clearRect(0,0,W,H);
  c.save();
  c.translate(418,78);
  for (const [angle,width,power] of [[.43,15,.32],[.52,6,.42],[.62,44,.6],[.76,8,.5],[.83,37,.84],[.94,13,.46],[1.14,26,.27]]) {
    c.save();
    c.rotate(angle);
    const beam=c.createLinearGradient(0,0,415,0);
    beam.addColorStop(0,'#fffbd8');
    beam.addColorStop(.66,'#ffce6a');
    beam.addColorStop(1,'#ff9c3300');
    c.globalAlpha=power;
    poly(beam,0,-10,426,-width,426,width,0,10);
    c.restore();
  }
  c.restore();
  glow(418,78,186,'#ffda72a8');
  glow(646,260,126,'#ffb33787');
  light.globalCompositeOperation='screen';
  light.filter='blur(4px)';
  light.drawImage(c.canvas,0,0);
  light.filter='none';
  light.globalCompositeOperation='source-over';

  layer(.025,0,() => {
    poly('#132734',0,286,166,354,272,377,340,423,360,472,445,491,498,540,0,540);
    poly(gradient(392,540,'#e3a262','#573540'),0,512,143,473,212,440,239,394,295,428,287,465,233,496,202,540,0,540);
    poly('#102634',960,331,855,398,835,450,741,486,706,540,960,540);
    for (let i=0;i<600;i++) {
      const x=range(0,960), y=range(371,552);
      if ((x<Math.min(222,190-(y-435)*1.7) || x>315 && x<315+(y-415)*1.05 || x>943-(y-360)*1.27)) {
        const h=range(4,32);
        poly(['#101a30','#18313d','#533239','#a04b32','#ec8637'][i%5],x,y,x+range(-22,16),y-h,x+range(2,14),y);
      }
    }
    for (let i=0;i<84;i++) {
      const y=range(444,540), x=range(133,246)-(y-456)*1.23;
      line('#eca25080',range(1,4),x,y,x+range(3,31),y-3);
    }
    pine(77,426,476,'#07182a','#233846');
    pine(139,388,234,'#102737','#345052');
    pine(937,498,492,'#08182b','#203845');
    for (const side of [-1,1]) {
      c.save();
      if (side===1) {c.translate(960,0);c.scale(-1,1);}
      for (let i=0;i<5;i++) {
        const y=i*39-21, len=range(95,255)-i*12;
        line('#091a2a',10,0,y,len*.45,y+27,len,y+31);
        for (let j=0;j<95;j++) {
          const x=range(0,len), top=y+32*Math.sin(x/len*1.65);
          poly('#091a2a',x-14,top,x+18,top+range(-28,56),x+8,top);
        }
      }
      c.restore();
    }
    // Backlit seed heads and fine grasses along the trail edge.
    for (let i=0;i<142;i++) {
      const y=range(422,550);
      const x=310+Math.min(0,469-y)*1.18+range(0,66);
      const tip=x+range(-16,9), top=y-range(5,31);
      line(i%2?'#a65934':'#6d3530',2,x,y,tip,top);
      if (i%4===0) oval('#ffc061',tip,top,2,3);
    }
    line('#231d2a',18,205,448,205,302);
    line('#e88942',4,213,440,213,302);
    poly('#442434',168,321,248,316,278,332,246,351,168,356);
    line('#ffc362',4,168,321,248,316,278,332);
    line('#ffdc84',6,186,338,248,333);
    line('#ffdc84',6,234,326,248,333,233,343);
    oval('#ffcb66',205,303,10,10);
    glow(205,303,45,'#ff982d88');
  });


  const plans = {
    distance: {
      build:'Fade toward the fog color as camera distance increases. Start beyond the trail so turns stay readable.',
      cost:'One depth lookup per pixel in a post-process pass.',
      test:'At the marker, trace the trail to the bridge without seeing the far ridge.',
      approx:'Each painted layer has a fixed depth.',
      links:[['Extinction','02']]
    },
    height: {
      build:'Increase density below roof level. Keep the roofline clear so it leads players across the valley.',
      cost:'Integrating density along the view ray adds per-pixel math.',
      test:'From the trail, point to the mill roof while the wheel stays hidden.',
      approx:'Each layer uses a height gradient above its riverbank.',
      links:[['Height fog','03']]
    },
    local: {
      build:'Place a soft-edged fog volume over the bridge. Leave the marker outside to signal where to enter.',
      cost:'More pixels and overlapping volumes raise sampling cost.',
      test:'At the sign, read the arrow but lose sight of the middle railing.',
      approx:'Soft shapes sit between the deck and the sign.',
      links:[]
    },
    light: {
      build:'Sample shadowed sunlight in mist. Aim a gap in the canopy at the mill to draw the eye.',
      cost:'More light and shadow samples reduce banding but take GPU time.',
      test:'At the sign, ask a new player to find the mill without a waypoint.',
      approx:'Painted shafts simulate scattered light.',
      links:[['Shaft sampling','01'],['Scattering','04']]
    }
  };
  const strength=$('#strength'), split=$('#split'), plan=$('#plan');
  const copy=$('#copy'), fallback=$('textarea');
  const narrow=matchMedia('(max-width:1050px)'), phone=matchMedia('(max-width:740px)');
  let selected;
  function render() {
    $('#strengthValue').value=strength.value+'%';
    $('#splitValue').value=split.value+'%';
    const start=Math.round(W*split.value/100);
    for (const card of cards) {
      const view=card.querySelector('canvas').getContext('2d');
      view.drawImage(clear.canvas,0,0);
      if (start===W || strength.valueAsNumber===0) continue;
      view.save();
      view.globalAlpha=strength.value/100;
      view.drawImage(effects[card.dataset.view].canvas,start,0,W-start,H,start,0,W-start,H);
      view.restore();
      if (start>0) {
        view.fillStyle='#fff';
        view.fillRect(start-2,0,4,H);
      }
    }
  }
  function placePlan() {
    $('#toPlan').hidden=!selected || narrow.matches;
    if (!selected) return;
    if (narrow.matches) {
      const i=cards.indexOf(selected);
      cards[phone.matches ? i : i + (1 - i%2)].after(plan);
    } else $('#planSlot').append(plan);
  }
  function select(card, reveal) {
    selected=card;
    for (const item of cards) item.setAttribute('aria-pressed',item===card);
    plan.hidden=!card;
    if (!card) {
      $('#toPlan').hidden=true;
      return;
    }
    const info=plans[card.dataset.view];
    $('#choice').textContent=card.querySelector('strong').textContent;
    for (const key of ['build','cost','test','approx']) $('#'+key).textContent=info[key];
    $('nav').replaceChildren(...info.links.map(([label,id]) => {
      const link=document.createElement('a');
      link.href='index.html?focus=1#light-'+id;
      link.textContent=label+' ↗';
      return link;
    }));
    copy.textContent='Copy game brief';
    fallback.hidden=true;
    placePlan();
    $('[role=status]').textContent=$('#choice').textContent+' selected. '+info.build+' Player test. '+info.test;
    if (reveal) plan.scrollIntoView({block:'nearest'});
  }
  for (const card of cards) {
    card.disabled=false;
    card.setAttribute('aria-controls','plan');
    card.addEventListener('click',() => {
      history.replaceState(null,'','#'+card.dataset.view);
      select(card,true);
    });
  }
  $('#toPlan').onclick=event=>{
    event.preventDefault();
    plan.focus();
  };
  function fromHash() {
    select(cards.find(card => '#'+card.dataset.view===location.hash),narrow.matches);
  }
  copy.addEventListener('click',async () => {
    const card=selected, info=plans[card.dataset.view];
    const brief=[
      $('#choice').textContent, 'Full-strength example — '+card.querySelector('span').textContent,
      'Visual preference — '+strength.value+'% of the illustration. Tune in the game by eye.',
      info.build, 'Cost — '+info.cost, 'Test at full strength — '+info.test
    ].join('\n');
    try {
      await navigator.clipboard.writeText(brief);
      if (selected!==card) return;
      copy.textContent='Brief copied';
      $('[role=status]').textContent='Brief copied';
    } catch {
      if (selected!==card) return;
      fallback.hidden=false;
      fallback.value=brief;
      fallback.focus();
      fallback.select();
      copy.textContent='Select and copy below';
      $('[role=status]').textContent='Copy the selected brief manually.';
    }
  });
  $('#reset').addEventListener('click',() => {
    strength.value=strength.defaultValue;
    split.value=split.defaultValue;
    strength.dispatchEvent(new Event('input'));
  });
  for (const media of [narrow,phone]) media.addEventListener('change',placePlan);
  strength.addEventListener('input',() => {
    copy.textContent='Copy game brief';
    fallback.hidden=true;
  });
  for (const input of [strength,split]) input.addEventListener('input',render);
  window.addEventListener('hashchange',fromHash);
  render();
  fromHash();
  $('fieldset').disabled=false;
  $('#fallback').hidden=true;
})();
