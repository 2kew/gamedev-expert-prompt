# Graphics and technical art vocabulary

Baseline suggestions only. Check the fit before building.

## Fog, clouds and participating media

| Term | What someone might ask for |
| --- | --- |
| Height fog | Keep the fog thick near the ground and clear above the treetops. |
| Distance fog | Hide the far end of the road in mist as it recedes. |
| Local fog volume | Fill just the freezer aisle with cold mist. |
| Light shafts | Show rays of sunlight fanning out through gaps in the clouds. |
| Volumetric clouds | Let me fly through towering clouds and come out above them. |
| Cloud shadows | Let patches of shade drift across the fields with the clouds. |
| Aerial perspective | Make each mountain range look bluer and fainter than the one before it. |
| Rayleigh scattering | Make the blue sky turn red near the setting sun. |
| Forward scattering | Make the haze glow brightest when I look toward the headlights. |
| Multiple scattering | Let light scatter repeatedly inside a cloud to brighten its shaded side. |
| Light absorption | Make deep water swallow red light faster than blue light. |
| Volume ray marching | Sample the smoke at shorter intervals to hide the visible slices. |

## Light sources and indirect lighting

| Term | What someone might ask for |
| --- | --- |
| Directional light | Give every tree the same sunlight angle across the island. |
| Point light | Let the bare bulb shine in every direction. |
| Spotlight | Give the guard a narrow cone of light to sweep across the yard. |
| Area light | Make the whole ceiling panel give off light across its surface. |
| Color temperature | Let me switch the lamp from warm amber to cool daylight. |
| Inverse square falloff | Give a wall twice as far away a quarter as much light. |
| IES profile | Match the real wall lamp's measured pattern of light. |
| Light linking | Let the portrait light affect the actor and leave the backdrop alone. |
| Color bleeding | Let the red carpet cast a pink tint on nearby white walls. |
| Caustics | Show moving patterns of concentrated sunlight on the swimming pool floor. |
| Lightmap resolution | Give the baked window shadows more pixels so the bars stay distinct. |
| Light leaking | Stop sunlight coming through the solid ceiling of a closed room. |

## Shadows and reflections

| Term | What someone might ask for |
| --- | --- |
| Penumbra | Widen the soft transition between the shadow and the sunlit pavement. |
| Contact hardening shadows | Keep shadows sharp at the feet and softer farther away. |
| Shadow acne | Remove the dark speckles where the wall casts shadows on itself. |
| Peter panning | Stop crates looking like they float above the ground with detached shadows. |
| Shadow bias | Adjust how far we offset the surface when checking for shadows. |
| Shadow distance | Keep trees casting shadows farther down the road. |
| Shadow caching | Reuse shadows while the lamp and the objects casting them stay still. |
| Shadow atlas | Fit many lamps' shadow pictures into one shared image. |
| Reflection probe blending | Smooth the sudden change in car reflections between tunnels. |
| Box projection | Make reflected walls line up as the chrome ball moves around the room. |
| Glossy reflection | Blur the reflected skyline across the brushed metal roof. |
| Fresnel effect | Make water more reflective when I look across it at a shallow angle. |

## Surface materials and shading

| Term | What someone might ask for |
| --- | --- |
| Base color map | Paint the fabric pattern without baking shadows into the colors. |
| Metallic map | Mark the exposed steel as metal and leave the chipped paint nonmetallic. |
| Roughness map | Give the worn handle shiny patches where hands rub it smooth. |
| Anisotropic shading | Give brushed aluminum stretched highlights that turn with the grain. |
| Clear coat | Put a second glossy layer over the colored car paint. |
| Sheen | Give the velvet a soft fuzzy highlight around the folds. |
| Thin-film interference | Make soap bubbles shift through rainbow colors as I turn them. |
| Refraction | Make the submerged straw look bent at the waterline. |
| Alpha clipping | Cut leaf shapes out of flat cards with crisp edges. |
| Two-sided material | Keep the underside of a single sheet of cloth visible. |
| Unlit material | Keep the map symbols the same color in every lighting condition. |
| Material instance | Change one chair's upholstery color without copying the whole material. |

## Texture coordinates and filtering

| Term | What someone might ask for |
| --- | --- |
| UV unwrapping | Flatten the helmet into pieces I can paint on a single image. |
| UV seam | Move the join in the painted pattern behind the character's ear. |
| UV distortion | Stop the round badge stretching into an oval on the sleeve. |
| Texture padding | Extend the colors past each cutout so neighboring colors cannot bleed in. |
| Channel packing | Store three grayscale masks in the red, green and blue channels. |
| Detail map | Add fine leather grain that shows up when I zoom in. |
| World space mapping | Keep the snow pattern lined up across separate pieces of terrain. |
| Point filtering | Keep each pixel square and crisp when I enlarge the sprite. |
| Bilinear filtering | Blend the four nearest texture pixels to soften blocky edges. |
| Trilinear filtering | Hide visible bands where the floor texture switches between detail levels. |
| Anisotropic filtering | Keep distant road markings sharp when viewed at a shallow angle. |
| Mip bias | Switch to a sharper version of the texture a little sooner. |

## Camera effects and post-processing

| Term | What someone might ask for |
| --- | --- |
| Depth of field | Keep the face sharp while the background falls out of focus. |
| Bokeh | Turn distant out-of-focus streetlights into soft glowing disks. |
| Motion blur | Smear the spinning wheels to give a sense of speed. |
| Lens flare | Show a string of faint colored circles when the sun enters view. |
| Lens distortion | Make straight walls bow outward near the edges like a wide camera lens. |
| Auto exposure | Gradually brighten the picture as my eyes adjust inside the cave. |
| Exposure compensation | Make the picture a little darker while keeping automatic brightness adjustments. |
| White balance | Make a white shirt look white under yellow room lights. |
| Color lookup table | Save this film look in a color chart other scenes can reuse. |
| Highlight clipping | Bring back the cloud details lost in pure white patches of sky. |
| Color banding | Get rid of the visible stripes across the smooth sunset gradient. |
| Dithering | Hide steps between shades by mixing tiny dots of neighboring colors. |

## Image reconstruction and artifacts

| Term | What someone might ask for |
| --- | --- |
| Temporal ghosting | Stop moving characters from leaving a trail of faint copies behind them. |
| Motion vectors | Track how far each visible point moved across the screen since last frame. |
| Temporal reprojection | Line up the previous image with the new camera view. |
| Disocclusion | Identify newly visible background pixels when an enemy steps aside. |
| History rejection | Discard old pixel colors when the scene changes abruptly. |
| Subpixel jitter | Shift the camera a fraction of a pixel each frame to capture fine detail. |
| Spatial upscaling | Enlarge the picture using only the current frame. |
| Checkerboard rendering | Draw alternating squares of pixels and reconstruct the missing ones. |
| Specular aliasing | Stop tiny bright highlights sparkling on distant metal as I move. |
| Moiré pattern | Remove the wavy stripes that appear on distant wire fences. |
| Ringing artifact | Get rid of the bright outlines around dark edges after sharpening. |
| Denoising | Smooth grainy reflections while keeping the reflected lettering readable. |

## Particle behavior and compositing

| Term | What someone might ask for |
| --- | --- |
| Emission rate | Double how many sparks come out every second. |
| Particle burst | Release a hundred pieces of confetti all at once. |
| Particle lifetime | Let each ember linger for three seconds before disappearing. |
| Color over lifetime | Turn sparks from white to orange to gray as they age. |
| Size over lifetime | Make each smoke puff grow wider as it rises. |
| Particle collision | Make sparks bounce off the floor instead of falling through it. |
| Sub-emitter | Spawn a tiny splash wherever a raindrop hits the ground. |
| Vector field | Paint paths through the air for swirling leaves to follow. |
| Local space simulation | Keep the orbiting sparks attached to the moving crystal. |
| World space simulation | Leave exhaust smoke hanging in the air as the truck drives away. |
| Additive blending | Make overlapping magic sparks brighter wherever their colors add together. |
| Premultiplied alpha | Multiply colors by opacity before blending to avoid dark sprite fringes. |

## Rendering performance and memory

| Term | What someone might ask for |
| --- | --- |
| Overdraw | Reduce how often we paint the same pixel behind overlapping grass cards. |
| Backface culling | Skip drawing triangle faces that point away from the camera. |
| Early depth testing | Skip expensive shading when a closer surface already covers that pixel. |
| Hierarchical level of detail | Replace an entire distant city block with one simplified model. |
| Variable rate shading | Shade pixels in larger groups where there is little visible detail. |
| Foveated rendering | Render the sharpest detail wherever the headset tracks my gaze. |
| Virtual texturing | Keep only the visible tiles of a huge terrain texture in memory. |
| Texture streaming budget | Cap the memory used by textures that load as I explore. |
| Shader variant stripping | Remove unused combinations of material settings from the shipped shaders. |
| Asynchronous compute | Run particle calculations while the graphics card draws other parts of the scene. |
| Render target pooling | Reuse temporary images across effects instead of allocating new ones every frame. |
| Mesh merging | Combine the fixed pieces of this building into a single mesh. |

## Graphics diagnostics

| Term | What someone might ask for |
| --- | --- |
| GPU timing | Measure how many milliseconds the graphics card spends drawing shadows. |
| Pixel history | Show every drawing operation that changed this one incorrect pixel. |
| Wireframe view | Show the triangle edges so I can inspect the model's geometry. |
| Shader complexity view | Color the scene by how much work each material does per pixel. |
| Overdraw visualization | Highlight the parts of the screen drawn over and over. |
| Depth buffer | Show the stored distance values for the closest surfaces on screen. |
| Stencil buffer | Check which pixels the portal marked for drawing the other room. |
| G-buffer | Inspect the stored surface colors and directions before lighting is applied. |
| Exposure histogram | Show how many pixels fall into each brightness range. |
| Lightmap density view | Highlight surfaces that get too few pixels for baked shadows. |
| Texture residency | Check which texture detail levels are actually in graphics memory right now. |
| Pipeline statistics | Count the triangles processed and how often the pixel shader ran. |
