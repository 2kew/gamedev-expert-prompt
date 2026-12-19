/* Linear scans over a fixed-size analysis thumbnail. No image data leaves memory. */
'use strict';
const FrameStudy = (() => {
  function analyze(data, width) {
    const size = data.length / 4, rgb = new Map(), luminance = new Float32Array(size);
    let sum = 0, sum2 = 0, saturation = 0, white = 0, edges = 0, samples = 0;
    for (let i = 0; i < size; i++) {
      const [r,g,b] = [data[i*4], data[i*4+1], data[i*4+2]];
      const light = (2126*r+7152*g+722*b)/2550000;
      luminance[i] = light;
      sum += light;
      sum2 += light*light;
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
    return {luminance, palette, mean, contrast:Math.sqrt(Math.max(0,sum2/size-mean*mean)),
      white:white/size, saturation:saturation/size, edges:edges/Math.max(1,samples)};
  }
  function compare(a,b) {
    let changed = 0;
    for (let i=0; i<a.luminance.length; i++) {
      if (Math.abs(a.luminance[i]-b.luminance[i])>.1) changed++;
    }
    return {changed:changed/a.luminance.length, shift:b.mean-a.mean};
  }
  const cues = {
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
    if (delta && Math.abs(delta.shift)>.09)
      matches.push(['Auto exposure','Average brightness changed between frames. Try the same framing while moving from shade into light. A cut could also explain this.','light']);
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
    return matches.slice(0,3);
  }
  return {analyze, compare, suggest};
})();
if (typeof module !== 'undefined') module.exports=FrameStudy;
