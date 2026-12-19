/* Linear scans over a fixed-size analysis thumbnail. No image data leaves memory. */
'use strict';
const FrameStudy = (() => {
  function analyze(data, width) {
    const size = data.length / 4, rgb = new Map(), luminance = new Float32Array(size);
    const histogram=Array(10).fill(0), angles=Array(12).fill(0);
    let shadows=0, highlights=0;
    let sum = 0, sum2 = 0, saturation = 0, white = 0, edges = 0, samples = 0;
    for (let i = 0; i < size; i++) {
      const [r,g,b] = [data[i*4], data[i*4+1], data[i*4+2]];
      const light = (2126*r+7152*g+722*b)/2550000;
      luminance[i] = light;
      sum += light;
      sum2 += light*light;
      histogram[Math.min(9,Math.floor(light*10))]++;
      if(light<=.02) shadows++;
      if(light>=.98) highlights++;
      if(i%width && i>=width){
        const dx=light-luminance[i-1], dy=light-luminance[i-width];
        const weight=Math.hypot(dx,dy);
        // Tangent to the gradient, clockwise from horizontal, modulo 180°.
        if(weight>.1) angles[(Math.round(Math.atan2(dy,dx)*12/Math.PI)+18)%12]+=weight;
      }
      if (light > .93) white++;
      const max = Math.max(r,g,b);
      saturation += max ? (max - Math.min(r,g,b)) / max : 0;
      if (i % width) { edges += Math.abs(light-luminance[i-1]); samples++; }
      if (i >= width) { edges += Math.abs(light-luminance[i-width]); samples++; }
      const key = (r>>5)*64 + (g>>5)*8 + (b>>5);
      if (!rgb.has(key)) rgb.set(key,[0,0,0,0]);
      const bin = rgb.get(key);
      bin[0]++; bin[1]+=r; bin[2]+=g; bin[3]+=b;
    }
    const palette = Array.from(rgb.values()).sort((a,b)=>b[0]-a[0]).slice(0,6)
      .map(bin => '#'+bin.slice(1).map(c=>Math.round(c/bin[0]).toString(16).padStart(2,'0')).join(''));
    const mean = sum/size;
    const [strongest,runnerUp]=[...angles].sort((a,b)=>b-a);
    const angle=strongest>runnerUp*1.1 && strongest>angles.reduce((a,b)=>a+b,0)*.15
      ? angles.indexOf(strongest)*15 : null;
    return {luminance, palette, mean, width, height:size/width, histogram, angle,
      shadows:shadows/size, highlights:highlights/size, contrast:Math.sqrt(Math.max(0,sum2/size-mean*mean)),
      white:white/size, saturation:saturation/size, edges:edges/Math.max(1,samples)};
  }
  function compare(a,b) {
    let changed = 0;
    for (let i=0; i<a.luminance.length; i++) {
      if (Math.abs(a.luminance[i]-b.luminance[i])>.1) changed++;
    }
    return {changed:changed/a.luminance.length, shift:b.mean-a.mean};
  }
  // Match small textured patches. Reject ambiguous matches in repeated patterns.
  function motion(a,b){
    const {width:w,height:h}=a, first=a.luminance, second=b.luminance;
    const {changed,shift}=compare(a,b);
    const radius=Math.min(10,Math.floor(Math.min(w,h)/8)), margin=radius+3;
    const vectors=[];
    let residual=0;
    for(let i=0;i<first.length;i++)residual+=Math.abs(second[i]-first[i]-shift);
    residual/=first.length;
    if(radius>=2){
      for(let y=margin;y<h-margin;y+=Math.max(6,Math.floor(h/7))){
        for(let x=margin;x<w-margin;x+=Math.max(6,Math.floor(w/10))){
          const center=y*w+x;
          let lo=1,hi=0;
          for(let j=-3;j<=3;j++)for(let i=-3;i<=3;i++){
            const v=first[center+j*w+i];
            lo=Math.min(lo,v);hi=Math.max(hi,v);
          }
          if(hi-lo<.1)continue;
          let best=Infinity,runner=Infinity,vector;
          for(let dy=-radius;dy<=radius;dy++)for(let dx=-radius;dx<=radius;dx++){
            const offset=dy*w+dx;
            let error=0;
            for(let j=-3;j<=3 && error<runner;j++)for(let i=-3;i<=3;i++){
              const k=center+j*w+i;
              error+=Math.abs(first[k]-second[k+offset]);
            }
            if(error<best){runner=best;best=error;vector={dx,dy};}
            else runner=Math.min(runner,error);
          }
          if(best<49*.08 && runner-best>.12)vectors.push(vector);
        }
      }
    }
    let group=[];
    for(const v of vectors){
      const near=vectors.filter(u=>Math.abs(v.dx-u.dx)<=1 && Math.abs(v.dy-u.dy)<=1);
      if(near.length>group.length)group=near;
    }
    const median=key=>group.map(v=>v[key]).sort((a,b)=>a-b)[Math.floor(group.length/2)]??0;
    const dx=median('dx'),dy=median('dy'), support=vectors.length, agreement=group.length/Math.max(1,support);
    const coherent=support>=6 && agreement>=.65;
    const pan=coherent && (dx!==0 || dy!==0);
    const exposure=Math.abs(shift)>.09;
    const cut=!pan && changed>.65 && (residual>.15 || Math.abs(shift)>.5);
    const local=!pan && !cut && changed>.003 && changed<.4 && residual>.001;
    const label=pan?'Coherent shift · possible pan':cut?'Possible cut or flash':
      exposure?'Exposure or lighting change':local?'Localized change · check subject motion':
      changed===0?'Below change threshold':'Motion uncertain';
    return {changed,shift,dx:coherent?dx:null,dy:coherent?dy:null,support,agreement,cut,pan,local,exposure,label};
  }
  const cues = {
    air:[['Distance fog','Compare contrast on a near and far copy of the same object. A global grade affects both.','light'],
         ['Color grading','Hold distance fixed and neutralize the grade. Persistent depth falloff favors haze.','light']],
    pose:[['Animation blending','Slow a turn and vary the blend interval. A sliding foot weakens a clean plant.','animation'],
          ['Camera damping','Lock the view on a background point. Continued limb easing with a steady view favors animation.','camera']],
    beam:[['Light shafts','Check whether the streaks line up with gaps between objects.','light'],
          ['Volumetric lighting','Move the view off the source. Does the beam stay visible in the air?','light']],
    glow:[['Bloom','Compare the halo around the source with the source itself.','light'],
          ['Emissive material','Cover the surroundings and check the brightness of the surface alone.','materials']],
    blur:[['Depth of field','Look for a sharp focal plane with softer details at other distances.','camera'],
          ['Motion blur','Compare a moving frame to the same view at rest.','camera']],
    surface:[['Roughness map','Check if the reflection spreads as the finish becomes matte.','materials'],
             ['Normal map','Look for relief in the shading without a change to the outline.','materials']],
    motion:[['Temporal ghosting','Look for stale outlines at the position occupied in the previous frame.','vfx'],
            ['Motion blur','Compare the direction of the streak with the movement.','camera']],
    camera:[['Camera damping','At a stop, check whether the view continues easing into place.','camera'],
            ['Camera lookahead','Watch for a framing shift before a direction change.','camera']],
    impact:[['Hitstop','Step through the impact. Do the fighters pause while the scene continues?','combat'],
            ['Camera shake','Compare stationary background features before and after impact.','combat']]
  };
  function suggest(frame, delta, focus) {
    if (cues[focus]) return cues[focus];
    if (!frame) return [];
    const matches = [];
    if (delta?.cut)
      matches.push(['Cut or flash','Inspect adjacent frames. A brief spike that returns to the original view favors a flash. A persistent change of scene favors a cut.','camera']);
    else if (delta && Math.abs(delta.shift)>.09)
      matches.push(['Auto exposure','Average brightness changed between frames. Try the same framing while moving from shade into light. A cut could also explain this.','light']);
    if(delta?.pan)matches.push(...cues.camera);
    else if(delta?.local)matches.push(...cues.pose);
    if (frame.white>.005)
      matches.push(['Highlight clipping','Bright pixels approach white. Check if surface detail returns when exposure falls. White UI can produce this too.','light']);
    if (frame.contrast<.11)
      matches.push(['Distance fog','Contrast is low. Check if it falls with depth or the whole image looks flat.','light']);
    if (frame.edges>.075)
      matches.push(['Silhouette readability','Neighboring pixels often differ. Check whether the subject is still easy to pick out at thumbnail size.','ai']);
    if (frame.saturation>.52 || frame.saturation<.22)
      matches.push(['Color grading','The average saturation is '+(frame.saturation>.52?'high':'low')+'. Compare the same scene with a neutral grade. The artwork could account for this.','light']);
    if (frame.contrast>.21)
      matches.push(['Tone mapping','The frame has strong light and dark contrast. Check the roll-off in highlights.','light']);
    matches.push(['Color palette','Compare the largest color groups to the accents used for the subject.','materials']);
    if(matches.length===1)matches.push(['Color grading','Compare a neutral grade against the same composition. Does the palette change across every surface?','light']);
    return matches.slice(0,3);
  }
  return {analyze, compare, suggest, motion};
})();
if (typeof module !== 'undefined') module.exports=FrameStudy;
