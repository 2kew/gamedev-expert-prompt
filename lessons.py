"""Offline Visual Lab recommendations. Exact IDs/titles and curated player language only."""

import re

_LESSONS = {}
_EXACT = {}
_PHRASES = {}


def _normalize(text):
    return " ".join(re.findall(r"[a-z0-9]+", text.casefold()))


def _lesson(key, title, terms, aliases, why, experiment):
    _LESSONS[key] = {
        "id": key,
        "path": "labs/fog.html" if key == "fog" else f"labs/index.html?focus=1#{key}",
        "title": title,
        "terms": terms,
        "why": why,
        "try": experiment,
    }
    _EXACT[_normalize(key)] = _EXACT[_normalize(title)] = key
    # Short titles such as AI and Animation are useful selectors but too broad
    # to infer intent from a passing mention. Only opt them in via aliases.
    phrases = aliases.split(",")
    if "-" in key:
        phrases.extend((key, title))
    for phrase in phrases:
        _PHRASES[_normalize(phrase)] = key


_lesson("fog", "What should the fog hide?",
        ["Distance fog", "Height fog", "Local fog volume", "Volumetric lighting", "Volumetric fog"],
        "fog,foggy,mist,misty,haze,hazy,ground fog,ground mist,atmospheric fog,atmospheric mist,local fog volume,"
        "volumetric fog,volumetric mist,low lying fog,distance fog,atmospheric haze,fog density,"
        "fog effect,rolling fog,fog bank,fog banks,foggy atmosphere,low fog,fog over water,mist over water",
        "Choose how far players need to see and which landmarks should remain visible above the mist.",
        "Lower Relative strength and compare the trail, rooftops and crossing. Reveal the clear scene to check what vanished.")


# scenes.js
_lesson("movement", "Movement", ["Jump arc", "Jump apex", "Gravity scale"],
        "jump,jumps,jumping,floaty jump,floaty jumps,jump feels floaty,jumps feel floaty,jump height,"
        "jump arc,hang time,gravity scale,jump gravity,air time,jump apex",
        "Choose how much time players have to steer before landing.",
        "Match jump speed, then lower gravity on B. Compare the dotted paths and watch when the feet touch down.")
_lesson("combat", "Combat", ["Hitstop", "Knockback", "Telegraphing"],
        "hit stop,hitstop,hit pause,knockback,knock back,impact freeze,melee combat,hits feel weak,"
        "hit impact,attack windup,combat",
        "Make contact easy to see without holding up the next attack.",
        "Match the windups, then add hitstop to B. Step through contact and watch the target stay still before knockback begins.")
_lesson("light", "Lighting", ["Light shafts", "Bloom", "Exposure compensation"],
        "lighting,lantern glow,light and shadow,scene lighting",
        "Separate changes in the lantern glow from changes in shadow softness.",
        "Raise bloom on one side and soften the shadow on the other. Compare the glow around the lantern.")
_lesson("camera", "Camera", ["Camera damping", "Camera dead zone", "Camera lookahead"],
        "camera,camera follow,follow camera,camera smoothing,camera lag,camera damping,camera lookahead,"
        "camera dead zone,camera feels jerky",
        "Give players a view of the next turn while keeping small movements steady.",
        "Turn on overlays and watch when the mint dot leaves the inner frame and the camera starts moving.")
_lesson("materials", "Materials", ["Normal map", "Roughness map", "Metallic map"],
        "materials,metallic map,roughness map,shiny metal,pbr materials,material highlights",
        "Choose whether a moving highlight makes the surface read as polished or worn.",
        "Watch the reflection cross the star. Compare the width of the streak on each surface.")
_lesson("animation", "Animation", ["Foot IK", "Foot locking", "Animation blending"],
        "foot ik,feet ik,foot planting,foot locking,feet planted,feet on stairs,feet on steps,"
        "feet on slopes,animation blending,foot placement",
        "Keep boots planted when successive steps have different heights.",
        "Pause on a step and vary Foot IK. Watch the gap between the boot and the stair.")
_lesson("ai", "Stealth AI", ["Vision cone", "Line of sight", "Alert states"],
        "stealth ai,guard vision,vision cone,guards see,guard patrol,enemy sight,enemy detection,"
        "guard detection,suspicion meter,stealth",
        "Give players time to get behind cover before a guard commits to a search.",
        "Narrow the vision cone and check whether the courier reaches cover before suspicion fills.")
_lesson("audio", "Audio", ["Audio occlusion", "Distance attenuation", "Reverb send", "Audio ducking"],
        "audio,audio occlusion,sound occlusion,muffled sound,muffled audio,muffle sounds,muffled sounds,"
        "sound behind walls,sounds behind walls,sound through walls,sounds through walls,"
        "muffled behind walls,muffled through walls,audio ducking,reverb,distance attenuation,"
        "muffled sound behind walls,sound behind a wall,sounds behind a wall,sound through a wall,"
        "sounds through a wall",
        "Let players distinguish a distant bell from one blocked by a wall.",
        "Watch the bell gain and reverb meters as the bell moves behind the wall.")
_lesson("vfx", "VFX", ["Particle burst", "Particle lifetime", "Trail effect"],
        "vfx,particles,particle burst,particle effects,sparks,particle lifetime,particle trails,"
        "particle system",
        "Decide whether an impact throws light sparks or heavy debris.",
        "Match the shard count, then change gravity and lifetime. Compare the dotted paths.")

# light.js
_lesson("light-01", "Volumetric light steps", ["Light shafts", "Volumetric lighting"],
        "god rays,godrays,god ray,sun rays,sunbeams,sun shafts,light shafts,light beams,volumetric lighting,"
        "volumetric light,volumetric rays,beams of light,sunlight through trees",
        "Find the fewest samples that keep moving shafts smooth.",
        "Sweep sunlight across the gauge and compare bands.")
_lesson("light-02", "Fog extinction", ["Distance fog", "Volumetric fog"],
        "fog extinction,extinction coefficient,fog attenuation",
        "Choose the distance at which a landmark loses its contrast.",
        "Compare the striped posts along a receding pier.")
_lesson("light-03", "Height fog", ["Height fog", "Volumetric fog"],
        "height fog,height based fog,fog height falloff",
        "Keep the top of a landmark readable above low mist.",
        "Compare the top and bottom stripes against the sill.")
_lesson("light-04", "Scattering direction", ["Forward scattering", "Volumetric lighting"],
        "forward scattering,sun halo,halo around the sun,scattering anisotropy",
        "Set how concentrated the glare becomes when looking toward the sun.",
        "Track the bright core across the open bay.")
_lesson("light-05", "Slatted light", ["Light shafts", "Volumetric lighting"],
        "slatted shadows,slatted light,light through blinds,light through shutters,sunlight through blinds",
        "Choose how far apart light bars must be to read separately.",
        "Watch the bright intervals cross the rear of the bay.")
_lesson("light-06", "Diffuse bounces", ["Global illumination", "Radiosity"],
        "global illumination,radiosity,bounce lighting,bounce light,indirect lighting,light bounces,"
        "bounced light",
        "Decide how much detail to reveal on surfaces outside direct light.",
        "Compare the floor beneath the moving patch of light.")
_lesson("light-07", "Wall color bleed", ["Color bleeding", "Global illumination"],
        "color bleeding,colour bleeding,color bleed,colour bleed,light spill from walls",
        "Control how strongly a nearby wall tints the floor.",
        "Follow the reflection from the painted wall to the floor.")
_lesson("light-08", "Probe seams", ["Light probe", "Global illumination"],
        "light probes,light probe,probe spacing,lighting pops",
        "Keep moving objects from changing brightness abruptly between samples.",
        "Roll the gauge through the pool of light.")
_lesson("light-09", "Soft shadow edge", ["Penumbra", "Area light"],
        "shadow,shadows,soft shadows,soft shadow,hard shadows,shadow softness,penumbra,area light,"
        "blurry shadows",
        "Choose how sharp a cast shadow should look as the blocker rises.",
        "Watch the far edge as the sun moves across a vertical blade.")
_lesson("light-10", "Shadow bias", ["Shadow bias", "Peter panning"],
        "peter panning,floating shadows,detached shadows,shadow gap,shadows float",
        "Keep the shadow attached to the base of the object.",
        "Check the bright strip at the foot of the blade.")
_lesson("light-11", "Shadow resolution", ["Shadow mapping", "Anti-aliasing"],
        "shadow map,shadow maps,shadow mapping,jagged shadows,pixelated shadows,blocky shadows,"
        "shadow aliasing",
        "Choose enough shadow detail to hide steps along moving edges.",
        "Inspect the diagonal edge while the ray angle changes.")
_lesson("light-12", "Occlusion radius", ["Ambient occlusion"],
        "ambient occlusion,ssao,dark corners",
        "Limit the darkening around joints so nearby floor detail stays visible.",
        "Compare the shaded strips along both walls.")
_lesson("light-13", "Spotlight footprint", ["Spotlight", "Spotlight cone attenuation"],
        "spotlight,spotlights,spot light,flashlight beam,light cone",
        "Set the width of the path players can see under a lamp.",
        "Read the diameter of the moving pool on the gridded deck.")
_lesson("light-14", "Light distance", ["Inverse square law", "Irradiance"],
        "inverse square law,light attenuation,light falloff,point light falloff",
        "Decide whether one lamp can illuminate two separated targets evenly.",
        "Compare the centres of the two ceramic targets.")
_lesson("light-15", "Doorway adaptation", ["Auto exposure", "Exposure"],
        "auto exposure,eye adaptation,exposure adaptation,automatic exposure,dark adaptation",
        "Choose how long players must wait to see after entering a dark room.",
        "Step through the doorway at 1 s and watch the gray ladder return.")
_lesson("light-16", "Bloom threshold", ["Bloom", "Emissive material"],
        "bloom,glow,glowing,glowing objects,glowing bright objects,bright objects glow,bright lights glow,"
        "neon glow,light halos,emissive glow,glowing lights,glow around bright objects",
        "Keep the brightest marks glowing while preserving dark gaps.",
        "Watch the chart as all five marks brighten together.")

# dynamics.js
_lesson("dynamics-01", "Canvas extension", ["Cloth simulation", "Constraint compliance"],
        "cloth,cloth simulation,fabric,stretch stiffness,cloth physics,stretchy cloth,fabric stretch",
        "Set how much a loaded fabric panel can sag or stretch.",
        "Increase stiffness and watch the striped hem retreat.")
_lesson("dynamics-02", "Bending folds", ["Cloth simulation"],
        "bending stiffness,cloth folds,fabric folds,cloth bending,stiff cloth",
        "Choose whether fabric bunches tightly or bends in broad folds.",
        "Raise resistance and count the ridges along the gold section.")
_lesson("dynamics-03", "Gust resonance", ["Cloth simulation", "Simple harmonic motion"],
        "fluttering cloth,wind gusts,flapping flag,flag flutter,cloth in wind,cloth flutter",
        "Find the gust rhythm that makes a loose edge swing widest.",
        "Sweep through 1 Hz and compare the tip envelope.")
_lesson("dynamics-04", "Pin release", ["Cloth simulation", "Point constraint"],
        "cloth pins,cloth pinning,pinned cloth,cloth constraints,unpin cloth",
        "Choose when a released corner should start to fall.",
        "Release the outer pin earlier and follow the corner.")
_lesson("dynamics-05", "Seam failure", ["Cloth simulation", "Breakable joint"],
        "cloth tearing,tearing cloth,ripped fabric,tear cloth,breakable constraints,cloth tear",
        "Decide when a strained seam should give way.",
        "Raise the threshold until the seam holds.")
_lesson("dynamics-06", "Masonry impact", ["Breakable wall", "Impulse"],
        "breakable wall,breakable walls,destructible walls,wall destruction,wall fracture,smash a wall",
        "Set how much of a wall one blow can open.",
        "Raise the impulse and compare the breached area.")
_lesson("dynamics-07", "Branching cracks", ["Breakable wall", "Structural integrity"],
        "branching fractures,crack propagation,wall cracks,cracks spread,fracture pattern",
        "Choose whether damage stays along one split or spreads sideways.",
        "Widen the strength spread and inspect the side cracks.")
_lesson("dynamics-08", "Arch collapse", ["Structural integrity", "Structural block physics"],
        "structural support,structural collapse,collapsing buildings,building collapse,collapsing arch",
        "Make the timing of a collapse follow the loss of support.",
        "Withdraw the left pier and trace the loss of support.")
_lesson("dynamics-09", "Rubble rebound", ["Restitution", "Physical debris"],
        "restitution,bouncy rocks,bouncing debris,rubble bounce,bounce height",
        "Choose how long fragments keep bouncing after impact.",
        "Change the rebound ratio and follow successive apexes.")
_lesson("dynamics-10", "Sliding fragments", ["Kinetic friction", "Physical debris"],
        "sliding friction,kinetic friction,sliding debris,rubble sliding,skidding debris",
        "Keep sliding fragments within a chosen landing area.",
        "Increase friction and compare the three skid marks.")
_lesson("dynamics-11", "Sharp crests", ["Wave steepness", "Wave period"],
        "water,waves,ocean,ocean waves,water waves,water simulation,wave steepness,choppy water,wave height",
        "Choose whether open water looks calm or sharply peaked.",
        "Increase steepness and inspect the steepest orange segment.")
_lesson("dynamics-12", "Wave transit", ["Wave period", "Wave steepness"],
        "wave speed,wave dispersion,wave travel,shallow water waves",
        "Decide how quickly a crest should cross different depths.",
        "Deepen the basin and track the marked crest.")
_lesson("dynamics-13", "Ripple interference", ["Wave superposition"],
        "ripples,ripple,water ripples,wave interference,ripple waves,overlapping waves",
        "Choose where overlapping ripples create quiet patches.",
        "Spread the sources and compare the first two dark bands.")
_lesson("dynamics-14", "Ballast and draft", ["Buoyancy"],
        "buoyancy,floating boat,boat floats,floating objects,boat draft,boat buoyancy",
        "Keep enough hull above water as the load changes.",
        "Load ballast and compare the exposed graduation marks.")
_lesson("dynamics-15", "Dye advection", ["Water current", "Fluid simulation"],
        "advection,water current,water currents,dye in water,fluid simulation,flowing water",
        "Make the current direction readable from a drifting plume.",
        "Speed up the current and compare the plume centres.")
_lesson("dynamics-16", "Wake persistence", ["Trail effect", "Water current"],
        "boat wake,wake foam,foam lifetime,water foam,boat trail,foam trail",
        "Decide how long the water reveals a passing boat's route.",
        "Extend lifetime and inspect the oldest surviving foam.")

# image.js
_lesson("image-01", "History weight", ["Temporal anti-aliasing", "Temporal aliasing"],
        "taa,temporal anti aliasing,ghosting,taa ghosting,ghost trails,temporal trails",
        "Balance a stable image against trails behind moving objects.",
        "Raise the weight and inspect the trailing edge.")
_lesson("image-02", "Subpixel cable", ["Temporal anti-aliasing"],
        "subpixel jitter,taa jitter,thin wires,shimmering wires,subpixel wire",
        "Keep fine wires visible as they cross the pixel grid.",
        "Lengthen the sequence and compare gaps along the diagonal.")
_lesson("image-03", "Velocity mismatch", ["Motion vectors", "Temporal anti-aliasing"],
        "motion vectors,motion vector,reprojection,wrong velocity,double edges",
        "Align old samples with moving edges to prevent duplicate outlines.",
        "Match the velocity scale to one and watch the double edges close.")
_lesson("image-04", "Depth rejection", ["Depth buffer", "Disocclusion"],
        "disocclusion,disocclusion artifacts,depth rejection,disocclusion ghosting",
        "Clear stale color as a moving object reveals the background.",
        "Open the depth gate and watch for stale vertical strips.")
_lesson("image-05", "Neighborhood clamp", ["History clamping", "Temporal anti-aliasing"],
        "history clamping,history clamp,neighbourhood clamp,clamp ghosting",
        "Limit bright trails against dark surfaces.",
        "Reduce the margin to trim bright trails on dark metal.")
_lesson("image-06", "Grating resolution", ["Spatial upscaling", "Anti-aliasing"],
        "render scale,render resolution,internal resolution,low resolution rendering,upscaling",
        "Decide which thin details must survive a smaller render grid.",
        "Lower the source scale while keeping the display grid fixed.")
_lesson("image-07", "Mip bias", ["Mip bias", "Mipmapping"],
        "mipmaps,mipmap,mipmapping,texture shimmer,shimmering textures,texture filtering,mip lod bias",
        "Reduce shimmer while retaining small texture details.",
        "Increase bias to filter the smallest checks first.")
_lesson("image-08", "Oblique markings", ["Anisotropic filtering"],
        "anisotropic filtering,blurry roads,blurry textures at an angle,angled textures",
        "Keep markings readable at shallow viewing angles.",
        "Increase taps to narrow the filter across the belt.")
_lesson("image-09", "Shutter interval", ["Motion blur"],
        "motion blur,shutter speed,shutter angle,blur fast movement",
        "Set how far a moving edge smears across the frame.",
        "Lengthen the shutter and trace one amber slat.")
_lesson("image-10", "Focus plane", ["Depth of field"],
        "depth of field,dof,focus distance,background blur,blurry background,bokeh,rack focus",
        "Direct attention to one distance without losing important shapes.",
        "Shift focus between the near and far hubs.")
_lesson("image-11", "Tone bands", ["Cel shading"],
        "cel shading,cell shading,toon shading,cartoon shading,cel shaded,toon shader",
        "Choose how many flat tones still describe a curved shape.",
        "Add bands and rotate the key across the housing.")
_lesson("image-12", "Depth contours", ["Outline shader", "Depth buffer"],
        "outlines,outline shader,object outlines,depth outlines,black outlines,edge detection",
        "Keep an outer contour while removing distracting interior lines.",
        "Raise the threshold until only the silhouette remains.")
_lesson("image-13", "Shadow hatching", ["Crosshatching", "Cel shading"],
        "crosshatching,cross hatching,shadow hatching,ink shading,hatching shader",
        "Set how much ink builds up on the shaded side of a shape.",
        "Tighten the spacing and rotate the key to move the ink.")
_lesson("image-14", "Palette steps", ["Color quantization", "Color banding"],
        "color quantization,colour quantisation,limited palette,color palette,colour palette,posterization,"
        "color banding",
        "Decide how much shading detail a limited palette can lose.",
        "Count the visible steps and compare the error against the upper ramp.")
_lesson("image-15", "Ordered dots", ["Dithering", "Color banding"],
        "ordered dithering,dithering,dither,bayer matrix,bayer dithering",
        "Hide visible color steps without making the dot pattern distracting.",
        "Raise the threshold variation and inspect a four-pixel tile.")
_lesson("image-16", "Held pointer", ["Limited animation", "Animation timing"],
        "stepped animation,stop motion,animating on twos,low fps animation,frame holds",
        "Choose how many frames to hold a pose before motion looks too abrupt.",
        "Increase the hold and compare the pointer to the smooth tick.")

# motion.js
_lesson("motion-01", "Motion matching trajectory weight", ["Motion matching"],
        "motion matching,trajectory matching,trajectory weight,animation trajectory",
        "Balance the requested turn against the movement available in the clips.",
        "Raise path weight and compare the chalk prediction with the amber route.")
_lesson("motion-02", "Pose cost weight", ["Motion matching", "Animation blending"],
        "pose cost,pose matching,pose weight,pose discontinuity",
        "Choose how much arm movement to accept when switching speeds.",
        "Compare the incoming hand marker with the first pose of the chosen clip.")
_lesson("motion-03", "Search horizon", ["Motion matching"],
        "motion matching horizon,trajectory prediction,early pivot,anticipate turns",
        "Give the character enough lead time to start a turn.",
        "Extend the preview until the visor turns before the bend.")
_lesson("motion-04", "Reselection penalty", ["Motion matching"],
        "clip switching,clip flicker,motion matching jitter,animation switching",
        "Prevent small steering changes from triggering unnecessary clip switches.",
        "Increase the cost of changing clips and watch the heading strip.")
_lesson("motion-05", "Hand IK target distance", ["Inverse kinematics"],
        "hand ik,arm ik,hand reach,arm reach,ik reach,inverse kinematics",
        "Show how far the hand can reach before it loses contact.",
        "Move the gauge beyond the straight arm and inspect the gap.")
_lesson("motion-06", "Elbow pole angle", ["Inverse kinematics", "Pole vector"],
        "elbow ik,pole vector,elbow pole,elbow direction,elbow clipping",
        "Keep the elbow clear of obstacles while the hand stays fixed.",
        "Swing the pole upward with the hand fixed on the brass post.")
_lesson("motion-07", "Spine solver iterations", ["Inverse kinematics"],
        "spine ik,spine solver,ik iterations,solver iterations",
        "Find how many passes bring the spine close enough to its target.",
        "Add passes and follow the four vertebrae.")
_lesson("motion-08", "Wrist limit", ["Inverse kinematics"],
        "wrist rotation,wrist ik,wrist limits,wrist constraint",
        "Keep the hand aligned with a rotating grip within a limited range.",
        "Relax the wrist stop until the chalk bar follows the amber one.")
_lesson("motion-09", "Pelvis compensation", ["Inverse kinematics"],
        "pelvis ik,hip adjustment,hip offset,pelvis offset,duck under,ducking under",
        "Lower the hips enough for the head to pass under a beam.",
        "Lower the pelvis and inspect the signed gap above the helmet.")
_lesson("motion-10", "Stride warp", ["Stride warping", "Stride length"],
        "stride warping,stride length,step length,warp stride",
        "Adjust the stride so a heel lands on the intended mark.",
        "Stretch the stride until the forward ankle sits over the amber line.")
_lesson("motion-11", "Root motion scale", ["Foot sliding", "Root motion", "Foot locking"],
        "foot sliding,feet sliding,sliding feet,feet slide,foot slide,foot skating,feet skating,"
        "foot slipping,feet slipping,root motion,feet are sliding,feet keep sliding,sliding foot",
        "Match travel speed to the walk cycle so the planted foot stays put.",
        "Match root advance to the foot cycle plus belt travel.")
_lesson("motion-12", "Inertial blend damping", ["Inertialization", "Animation blending"],
        "inertialization,inertial blending,animation damping,animation overshoot,blend damping",
        "Choose how quickly the body settles after an abrupt stop.",
        "Increase damping and compare the last excursion outside the band.")
_lesson("motion-13", "Aim distribution", ["Aim offset", "Animation blending"],
        "aim offset,aim offsets,upper body aiming,aim pose,neck rotation",
        "Share an aiming turn between the chest and neck.",
        "Pass the turn down to the shoulder girdle and watch the chest badge.")
_lesson("motion-14", "Gaze look-ahead", ["Look-at constraint", "Procedural animation"],
        "gaze tracking,head tracking,tracking lag,look at target,gaze prediction",
        "Keep the head pointed toward a moving target despite tracking delay.",
        "Lead the beacon until the visor points at its current position.")
_lesson("motion-15", "Carry offset", ["Center of mass", "Support polygon"],
        "center of mass,centre of mass,carrying a box,carry balance,load balance",
        "Keep a carried load close enough to maintain balance.",
        "Extend the crate and watch the plumb line cross the support edge.")
_lesson("motion-16", "Planted pivot radius", ["Pivot turn", "Pivot foot"],
        "pivot turn,turn in place,turning with a crate,turning radius with cargo",
        "Leave enough clearance for the outside corner of a turning load.",
        "Extend the carry radius and inspect the outer corner arc.")

# surface.js
_lesson("surface-01", "SSR trace reach", ["Screen space reflections", "Ray tracing"],
        "ssr,screen space reflections,screen space reflection,reflections,reflection ray,"
        "missing reflections",
        "Choose how far to trace before a reflection cuts off.",
        "Extend the trace until the near end of the tray fills.")
_lesson("surface-02", "Screen edge fade", ["Screen space reflections"],
        "edge fade,reflection fade,reflections disappear,reflections cut off,screen edge reflections",
        "Make reflected objects leave the screen gradually.",
        "Widen the fade and compare both ends of the rail.")
_lesson("surface-03", "Reflection roughness", ["Glossy reflection", "Roughness map"],
        "rough reflections,blurry reflections,blurred reflections,reflection blur,glossy reflections",
        "Keep reflected shapes distinguishable on a rough surface.",
        "Blur the reflection, then change stripe spacing.")
_lesson("surface-04", "Fresnel index", ["Fresnel effect", "Index of refraction"],
        "fresnel,fresnel effect,rim reflection,grazing reflections",
        "Choose how much brighter the rim looks than the center.",
        "Change the index and compare the center with the curved edge.")
_lesson("surface-05", "Wax scattering radius", ["Subsurface scattering"],
        "subsurface scattering,sss shader,wax scattering,translucent wax,skin scattering",
        "Control how far light spreads across a backlit edge.",
        "Increase scattering and compare the peak with the width.")
_lesson("surface-06", "Wax thickness", ["Subsurface scattering"],
        "wax transmission,thin wax,light transmission,translucent thickness",
        "Keep a thin lip luminous while a thick base stays dark.",
        "Thicken the heel and watch the tapered lip.")
_lesson("surface-07", "Brushed grain angle", ["Anisotropic shading"],
        "brushed metal,brushed steel,anisotropic shading,anisotropic highlights,brushed grain",
        "Orient the streak of light along a brushed finish.",
        "Rotate the grain and narrow the highlight.")
_lesson("surface-08", "Clear coat strength", ["Clear coat"],
        "clear coat,clearcoat,car paint,lacquer,coated metal",
        "Separate a crisp top highlight from the broader base sheen.",
        "Add a coat over the broad copper highlight.")
_lesson("surface-09", "Normal amplitude", ["Normal map"],
        "normal map,normal maps,normal mapping,normal strength,bump mapping",
        "Add surface detail to a highlight while keeping the silhouette fixed.",
        "Increase normal tilt and check the unchanged silhouette.")
_lesson("surface-10", "Parallax depth", ["Parallax occlusion mapping", "Heightmap"],
        "parallax mapping,parallax occlusion mapping,parallax shader,parallax effect on textures",
        "Choose how deep surface marks appear as the viewing angle changes.",
        "Increase recess depth and follow the dark grid against the gold guides.")
_lesson("surface-11", "Glass wedge angle", ["Refraction", "Index of refraction"],
        "refraction,glass,glass refraction,refractive glass,bending light",
        "Preserve the readability of shapes seen through tilted glass.",
        "Tilt the front face and compare the lines above the glass.")
_lesson("surface-12", "Spectral dispersion", ["Refraction", "Chromatic aberration"],
        "prism,light dispersion,prism rainbow,splitting light,glass dispersion",
        "Set how clearly a prism separates colors.",
        "Separate the red and blue indices, then tilt the prism.")
_lesson("surface-13", "Film thickness", ["Thin-film interference"],
        "iridescence,iridescent,thin film interference,soap bubbles,oil slick,rainbow film",
        "Choose how rapidly colors shift across a draining film.",
        "Change thickness, then steepen the drainage gradient.")
_lesson("surface-14", "Wetting threshold", ["Wetness", "Heightmap"],
        "wetness,puddles,wet ground,wet surfaces,wet roads,wet pavement",
        "Decide when isolated wet patches should form a continuous pool.",
        "Raise the waterline, then tilt the drainage gradient.")
_lesson("surface-15", "Triplanar blend", ["Triplanar mapping"],
        "triplanar,triplanar mapping,tri planar mapping,texture projection,texture seams on corners",
        "Blend texture directions where two faces meet.",
        "Soften projection weights, then inspect finer grain.")
_lesson("surface-16", "Alpha cutoff", ["Alpha clipping"],
        "alpha clipping,alpha clip,alpha testing,alpha test,cutout shader,alpha mask",
        "Keep small openings readable through a cutout surface.",
        "Raise the cutoff and compare the exposed stripes.")

# terrain.js
_lesson("terrain-01", "Ridge frequency", ["Noise function", "Ridged multifractal noise"],
        "procedural terrain,terrain generation,terrain noise,noise frequency,mountain ridges,terrain",
        "Choose the spacing of ridges along a route.",
        "Increase frequency and count the peaks along the amber cut.")
_lesson("terrain-02", "Crag detail", ["Fractional Brownian motion", "Noise persistence"],
        "fractal noise,terrain detail,noise octaves,fractal terrain,fbm",
        "Control how much small-scale roughness remains on large peaks.",
        "Raise gain, then remove the finest octaves.")
_lesson("terrain-03", "Bent spine", ["Domain warping"],
        "domain warp,domain warping,warped noise,twisting ridges",
        "Break up overly straight ridge lines.",
        "Increase warp and follow the spine from west to east.")
_lesson("terrain-04", "Basalt terraces", ["Terrain terracing"],
        "terracing,terraced terrain,terrain terraces,stepped terrain",
        "Choose how many distinct ledges remain on a slope.",
        "Widen the interval and count the surviving shelves.")
_lesson("terrain-05", "Scree settlement", ["Thermal erosion"],
        "thermal erosion,angle of repose,scree,rock slides",
        "Set the slope at which loose material settles.",
        "Lower the repose angle and watch amber deposits spread.")
_lesson("terrain-06", "Runoff incision", ["Hydraulic erosion"],
        "hydraulic erosion,rain erosion,terrain erosion,water erosion,erosion",
        "Decide how deeply runoff cuts into the land.",
        "Raise erosion rate and inspect the brightest channels.")
_lesson("terrain-07", "Filling hollows", ["Rain flooding"],
        "flooding,rain flooding,rising water,flooded terrain,water pooling",
        "Find how long rain takes to connect neighboring basins.",
        "Extend the rain until the two pools meet.")
_lesson("terrain-08", "Tributary network", ["Flow accumulation"],
        "flow accumulation,river generation,river network,rivers,tributaries,drainage network",
        "Choose how many small streams feed the main channel.",
        "Lower the drainage threshold to include small streams.")
_lesson("terrain-09", "Receding snow", ["Heightmap"],
        "snow line,snowline,snow cover,snow on mountains,mountain snow,snow",
        "Keep snow on high peaks as lower slopes thaw.",
        "Raise the snow line and compare the two summits.")
_lesson("terrain-10", "Cliff vegetation", ["Slope map", "Slope limit"],
        "slope mask,cliff plants,vegetation placement,vegetation on slopes,foliage placement",
        "Exclude vegetation from cliffs that are too steep.",
        "Tighten the slope limit and inspect gaps in the green cover.")
_lesson("terrain-11", "Sapling spacing", ["Poisson disk sampling"],
        "poisson disk,poisson disc,tree placement,scatter trees,tree spacing,forest generation",
        "Keep scattered trees from growing too close together.",
        "Increase the exclusion radius and inspect the closest pair.")
_lesson("terrain-12", "Wind-shaped dunes", ["Procedural generation", "Heightmap"],
        "dunes,sand dunes,desert dunes,dune orientation",
        "Use crest direction to suggest the prevailing wind.",
        "Turn the wind and compare the crest line with the plot edge.")
_lesson("terrain-13", "Basalt tunnel", ["Voxel terrain", "Marching cubes"],
        "voxel terrain,voxel density,caves,cave generation,procedural caves,voxel caves,tunnel generation",
        "Choose when two cave mouths become a continuous passage.",
        "Raise the density threshold to cut through the narrow throat.")
_lesson("terrain-14", "Skyline simplification", ["Mesh decimation", "Level of detail"],
        "mesh decimation,mesh simplification,terrain lod,terrain simplification,low poly terrain",
        "Preserve recognizable peaks with fewer triangles.",
        "Thin the mesh and compare its outline with the full survey.")
_lesson("terrain-15", "Tile seam", ["Terrain skirt", "Level of detail"],
        "terrain seam,terrain seams,terrain skirts,terrain skirt,cracks in terrain,terrain cracks,"
        "tile seams",
        "Hide cracks between neighboring terrain tiles.",
        "Extend the rear tile down until the amber gap disappears.")
_lesson("terrain-16", "Switchback trail", ["Pathfinding", "Slope map"],
        "least cost path,switchbacks,mountain path,switchback paths,trail generation,path up a mountain",
        "Balance a shorter climb against a gentler grade.",
        "Raise the switchback cost and inspect the grade of the straighter route.")


_MAX_WORDS = max(len(phrase.split()) for phrase in _PHRASES)

# Remove other senses before matching their shorter, shared words.
_OTHER_SENSES = re.compile(
    r"\b(?:fog[\s_-]*of[\s_-]*war|war fog|map fog|fog (?:on|over) (?:(?:the|my|a) )?"
    r"(?:(?:world|tactical|campaign|strategy|overworld|battle) )?map|"
    r"brain fog|fog machine|fog[\s-]*free|"
    r"jump scares?|jump cuts?|jump buffers?|jump buffering|double jump|wall jumps?|"
    r"enemy waves?|waves? of enemies|wave spawning|water supply|water level puzzle|"
    r"camera shake|camera collision|camera clipping|audio settings|contact shadows?|"
    r"fog (?:up|on) (?:the )?(?:glass|lens|windows?))\b"
)
_MAP_VISION = re.compile(r"\b(?:mini ?map|unexplored|reveal\w* the map|shroud|scouts?|enemy vision|fow)\b")
# Vetoes extend through lists. A contrast, sentence or fresh request starts a new scope.
_BOUNDARY = re.compile(
    r"[.!?;\n]|\b(?:but|however|instead(?! of)|rather(?! than)|yet)\b|"
    r"(?:,|\band\b)\s*(?=(?:please |just |i |we )?(?:add|want|need|show|give|use|try|make|keep)\b)"
)
_VETO = re.compile(
    r"\b(?:no|never|not(?! only)|without|don'?t|doesn'?t|can'?t|won'?t|avoid(?:ing)?|"
    r"skip|exclude|excluding|except|disable|remove|turn off|leave out|get rid of|"
    r"rather than|instead of|other than)\b"
)
_REJECTED = re.compile(r"\b(?:unwanted|disabled|(?<!cut )off|excluded|not wanted|not needed)\s*$")

_AIR = re.compile(r"\b(?:fog|foggy|mist|misty|haze|hazy)\b", re.I)
# Capture the complete effect so a modifier cannot become a separate request.
_EFFECT = (r"(?:the |all |any )?(?P<effect>(?:(?:dense|thick|heavy|rolling|atmospheric|"
           r"volumetric|distance|height|ground|local|low(?:[- ]lying)?|exponential|linear) ){0,3}"
           r"(?:fog(?! of war)|mist|haze)(?: volume)?)")
_TURN_OFF_AIR = re.compile(r"\b(?:turn|switch) off " + _EFFECT + r"\b", re.I)
_REMOVE_AIR = re.compile(
    r"\b(?:(?:i|we) (?:want|need) |(?:turn|switch) )?" + _EFFECT +
    r"(?:[- ]free| (?:(?:(?:is|are|to be|should be|must be|needs to be|has to be) )?"
    r"(?:(?:turned |switched )?off|gone|disabled|removed|excluded|unwanted)|"
    r"(?:is not|isn['’]?t|not) (?:wanted|needed|required)|"
    r"(?:should|must|can)(?: not|n['’]?t) (?:be|appear|exist|show up)))\b", re.I
)


def normalize_atmosphere(query):
    """Express fog exclusions the same way for intent, composition and lab matching."""
    if not _AIR.search(query):
        return query
    query = _TURN_OFF_AIR.sub(r"no \g<effect>", query)
    query = _REMOVE_AIR.sub(r"no \g<effect>", query)
    query = re.sub(r"\b(?:rather than|instead of|other than|anything but)\b", "without", query, flags=re.I)
    if _VETO.search(query.casefold().replace("\u2019", "'")):
        query = re.sub(r",\s*just\b", " but just", query, flags=re.I)
    return query


def guidance():
    """Only the prompts needed by the offline comparison view."""
    return [{key: row[key] for key in ("id", "why", "try")}
            for row in _LESSONS.values() if row["id"] != "fog"]


def by_id(key: str) -> dict | None:
    """Return a fresh lesson by registered fragment or guided lesson ID."""
    row = _LESSONS.get(key.strip().casefold())
    if row:
        return {**row, "terms": row["terms"].copy()}
    return None


def _positive_clauses(query):
    text = query.casefold().replace("\u2019", "'").replace("anything but", "except")
    for clause in _BOUNDARY.split(_OTHER_SENSES.sub(" ", text)):
        if _REJECTED.search(clause.strip()):
            continue
        wanted = _VETO.split(clause, maxsplit=1)[0].strip(" ,")
        if wanted and not _REJECTED.search(wanted) and not _MAP_VISION.search(wanted):
            yield wanted


def atmospheric(query):
    """Use the same sense and negation boundaries for teaching and retrieval."""
    return any(_AIR.search(part) for part in _positive_clauses(normalize_atmosphere(query)))


# Timing requests describe input eligibility, not the shape of a jump.
_STORED_JUMP = re.compile(
    r"\b(?:remember|store|queue|buffer|save|hold) (?:my |the |an? |early |next )*"
    r"jump(?: (?:button|input|press|tap|command))? (?:until|till|through|for|before) "
    r"(?:(?:i|we|you|the player|my character) )?(?:land(?:ing|s)?|touch ?down|hit the ground)\b"
)


def normalize_stored_jump(clause):
    """Identify an explicit request to hold an input until contact."""
    return _STORED_JUMP.sub("jump buffering", clause)


# Attach a trailing modifier to the whole technique list before splitting
# clauses, so "SSR and probes disabled" does not leave SSR positive.
_REFLECTION_METHOD = r"(?:ssr|screen[ -]space reflections?|(?:reflection )?(?:probes?|captures?))"
_DISABLED_METHODS = re.compile(
    r"\b(?:both )?(" + _REFLECTION_METHOD + r"(?:\s*(?:,\s*(?:and |or )?| and | or )"
    + _REFLECTION_METHOD + r")*) (?:are |is |should be |to be )?(?:off|disabled|removed|excluded)\b", re.I
)


def normalize_methods(text):
    return _DISABLED_METHODS.sub(r"disable \1", text)


def jump_windows(clause, *, jump_context=False):
    """Read one positive or negative clause, including a shared noun after two timings."""
    words = _normalize(clause)
    windows = set()
    for pair, noun in re.findall(r"\b((?:early|late)(?: (?:or|and) (?:early|late))?) "
                                 r"(jump(?:s|ing)?|press(?:es)?|inputs?)\b", words):
        if noun.startswith("jump") or jump_context:
            windows.update(pair.split()[::2])
    if (_STORED_JUMP.search(words)
            or re.search(r"\b(?:jump buffer(?:ing)?|buffered jumps?|jump (?:just |right )?before (?:i |we |you )?land(?:ing)?)\b", words)):
        windows.add("early")
    if re.search(r"\b(?:coyote time|ledge grace|jump(?:s|ing)? (?:just |right )?after "
                 r"(?:leaving|(?:walking|stepping|running|falling) off))\b", words):
        windows.add("late")
    return windows


def recommend(query: str) -> dict | None:
    """Match the most specific positive phrase. Abstain on equally strong topics."""
    exact = _EXACT.get(_normalize(query))
    if exact:
        return by_id(exact)
    query = normalize_atmosphere(query).casefold().replace("\u2019", "'")
    query = normalize_methods(query)
    best = 0
    choices = set()
    for clause in _positive_clauses(query):
        words = _normalize(clause).split()
        for start in range(len(words)):
            longest = min(_MAX_WORDS, len(words) - start)
            for size in range(longest, max(1, best) - 1, -1):
                key = _PHRASES.get(" ".join(words[start:start + size]))
                if key:
                    if size > best:
                        best = size
                        choices.clear()
                    choices.add(key)
                    break
    if len(choices) == 1:
        lesson = by_id(choices.pop())
        # Keep explicit exclusions out of the standalone launcher's glossary too.
        excluded = " ".join(parts[1] for clause in _BOUNDARY.split(query)
                            if len(parts := _VETO.split(clause, maxsplit=1)) > 1)
        if lesson["id"] == "movement" and (jump_windows(query) or re.search(
                r"\b(?:forgiving|forgiveness|lenient)\b", query)):
            return None
        if excluded:
            names = _normalize(excluded)
            # A lab's primary technique is intrinsic to its demonstration.
            primary = lesson["terms"][0]
            if (primary == "Screen space reflections" and re.search(r"\b(?:ssr|screen space)\b", names)
                    or primary == "Ambient occlusion" and re.search(r"\b(?:ao|ssao|ambient occlusion)\b", names)):
                return None
            lesson["terms"] = [t for t in lesson["terms"]
                               if not re.search(r"\b" + re.escape(_normalize(t)) + r"\b", names)
                               and not (t.startswith("Volumetric ") and re.search(r"\bvolumetrics?\b", names))]
        return lesson if lesson["terms"] else None
    return None
