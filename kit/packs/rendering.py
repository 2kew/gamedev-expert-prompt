"""Camera optics, display, texture sampling, shading, lighting and reconstruction.

Use finite values at game scale, nonnegative whole counts and indices,
flags of 0 or 1, fractions in [0, 1] and nonnegative durations in seconds
unless named otherwise. Feed state back each step. Cases end with results.
"""

from ._rounding import boundary

RULES = [
    # Optics
    ("optics", "pinhole-projection", "offset depth focal_px center_px",
     "center_px + focal_px * offset / depth if depth > 0 else center_px",
     "Projected pixel coordinate along one axis with positive focal length. Cull nonpositive "
     "forward depth separately, which returns center.",
     "Increase focal pixels to zoom in.",
     [(2, 4, 100, 50, 100), (-1, 2, 80, 40, 0), (4, 0, 20, 10, 10)]),
    ("optics", "film-gate", "sensor_mm focal_mm crop",
     "2 * atan2(sensor_mm, 2 * focal_mm * crop) if focal_mm > 0 and crop > 0 else 0",
     "View angle in radians for a nonnegative sensor span. Invalid focal length or crop factor "
     "returns zero.",
     "Raise crop above one to narrow the gate.",
     [(36, 18, 1, 1.570796327), (36, 9, 2, 1.570796327), (0, 10, 1, 0), (10, 0, 1, 0)]),
    ("optics", "orthographic-size", "pixels_per_unit height_px zoom",
     "height_px / (2 * pixels_per_unit * zoom) if pixels_per_unit > 0 and zoom > 0 else 0",
     "Vertical half extent in world units for a pixel height, zero for invalid density or zoom.",
     "Double zoom to halve visible height.",
     [(10, 600, 1, 30), (20, 800, 2, 10), (0, 500, 1, 0)]),
    ("optics", "stereo-disparity", "baseline focal_px depth convergence",
     "baseline * focal_px * (1 / depth - 1 / convergence) if depth > 0 and convergence > 0 else "
     "0",
     "Signed stereo separation in pixels with nonnegative eye spacing and focal length. Invalid "
     "depths return zero.",
     "Place convergence at the main subject for zero disparity.",
     [(2, 100, 5, 10, 20), (1, 40, 4, 4, 0), (1, 60, 6, 3, -10), (1, 60, 0, 2, 0)]),
    ("optics", "depth-of-field", "depth focus aperture_px limit_px",
     "blur = aperture_px * abs(depth - focus); min(limit_px, blur / depth) if depth > 0 else "
     "limit_px",
     "Approximate blur diameter in pixels for positive focus distance and nonnegative effective "
     "aperture and cap. Invalid depth gets maximum blur.",
     "Reduce aperture to keep foreground details sharp.",
     [(4, 4, 10, 20, 0), (8, 4, 10, 20, 5), (1, 5, 10, 12, 12), (0, 1, 4, 5, 5)]),
    ("optics", "bokeh", "blade_count local_rad radius",
     "angle = 3.141592653589793 / max(3, blade_count); radius * cos(angle) / max(cos(angle), "
     "cos(local_rad)) if blade_count >= 3 else radius",
     "Polygon aperture radius in pixels at angle from side normal within half a sector. Use "
     "nonnegative outer radius and fewer than three blades for circular.",
     "Use more blades for rounder highlights.",
     [(3, 0, 10, 5), (4, 0, 2, 1.414213562), (0, 0, 7, 7)]),
    ("optics", "lens-distortion", "x y radial quartic",
     "r2 = x * x + y * y; x * (1 + r2 * (radial + quartic * r2))",
     "Warped horizontal coordinate for centered normalized lens coordinates and signed radial "
     "coefficients.",
     "Start with small coefficients to avoid folding at corners.",
     [(0, 1, 2, 3, 0), (1, 0, 0.1, 0.2, 1.3), (-1, 1, -0.25, 0, -0.5)]),
    ("optics", "chromatic-aberration", "uv center dispersion channel_sign",
     "delta = uv - center; uv + channel_sign * dispersion * delta * abs(delta)",
     "Sample coordinate for one channel, using UV fractions, signed dispersion and channel sign "
     "-1, 0 or 1. May leave the image.",
     "Clamp the sampler at the edges to prevent wrapping.",
     [(0.5, 0.5, 1, 1, 0.5), (1, 0.5, 0.2, -1, 0.95), (0, 0.5, 0.4, 1, -0.1)]),
    ("optics", "lens-flare", "source_px center_px ghost visibility",
     "center_px + (center_px - source_px) * ghost if visibility > 0 else source_px",
     "Ghost position along one screen axis for signed ghost factor. Zero visibility collapses "
     "it onto the source.",
     "Fade intensity separately as visibility falls.",
     [(10, 50, 1, 1, 90), (10, 50, 0, 1, 50), (10, 50, 2, 0, 10)]),
    ("optics", "motion-blur", "previous_px current_px shutter_deg limit_px",
     "travel = (current_px - previous_px) * shutter_deg / 360; max(-limit_px, min(limit_px, "
     "travel))",
     "Signed pixel streak along one axis for shutter angle from 0 to 360 degrees and "
     "nonnegative cap.",
     "Shorten shutter for crisp fast motion.",
     [(5, 15, 180, 20, 5), (30, 0, 360, 12, -12), (1, 8, 0, 5, 0)]),
    ("optics", "rolling-shutter", "row_fraction readout_ms exposure_ms reverse",
     "line = 1 - row_fraction if reverse > 0 else row_fraction; line * readout_ms + exposure_ms "
     "/ 2",
     "Row exposure midpoint in milliseconds from first row start, optionally scanning in "
     "reverse.",
     "Increase readout time to exaggerate skew.",
     [(0, 10, 4, 0, 2), (1, 10, 4, 1, 2), (0.5, 20, 6, 0, 13)]),
    ("optics", "near-plane-clipping", "start_z end_z near_z",
     "delta = end_z - start_z; t = (near_z - start_z) / delta if delta != 0 else -1; t if t >= "
     "0 and t <= 1 else -1",
     "Segment crossing fraction for positive near distance in forward depth, or -1 without a "
     "unique intersection.",
     "Move the near plane closer for first person props.",
     [(0, 4, 1, 0.25), (4, 1, 1, 1), (2, 2, 2, -1), (4, 6, 1, -1)]),
    ("optics", "depth-buffer", "depth near_z far_z",
     "z = max(near_z, min(depth, far_z)); far_z * ((z - near_z) / (far_z - near_z)) / z if "
     "far_z > near_z and near_z > 0 else 0",
     "Clamped perspective depth from zero near to one far for forward distances. Invalid clip "
     "planes return zero.",
     "Push near outward to improve distant precision.",
     [(1, 1, 3, 0), (2, 1, 3, 0.75), (5, 1, 3, 1), (1, 0, 2, 0)]),
    ("optics", "reversed-z", "sample_depth near_z horizon",
     "safe = min(max(0, near_z), horizon); min(horizon, safe / sample_depth) if sample_depth > "
     "0 else horizon",
     "Forward distance for infinite reverse depth fraction and nonnegative near and horizon "
     "distances. Sky uses horizon.",
     "Set horizon to the maximum fog range.",
     [(1, 2, 100, 2), (0.25, 2, 100, 8), (0, 1, 500, 500)]),
    ("optics", "frustum-sphere", "plane_distance radius margin",
     "extent = (radius + margin) * (1 + 4.440892098500626e-16); -1 if plane_distance < -extent else (1 if plane_distance > "
     "extent else 0)",
     "Sphere class against one inward unit plane, outside -1, crossing or touching 0, inside 1. "
     "Radius and margin are nonnegative lengths.",
     "Expand margin for jittered views.",
     [(-3, 2, 0, -1), (-3, 2, 1, 0), (4, 2, 1, 1), (.8, .7, .1, 0), (-.8, .7, .1, 0)]),
    # Display
    ("display", "integer-scaling", "screen_w screen_h base_w base_h",
     "floor(min(screen_w / base_w, screen_h / base_h)) if base_w > 0 and base_h > 0 else 0",
     "Largest whole magnification fitting both pixel dimensions. Zero means invalid canvas or "
     "downscaling needed.",
     "Choose a smaller base canvas for low resolutions.",
     [(800, 600, 320, 180, 2), (320, 180, 320, 180, 1), (300, 180, 320, 180, 0), (400, 400, 0, 20, 0)]),
    ("display", "letterboxing", "width height aspect",
     "floor(max(0, height - width / aspect) / 2) if aspect > 0 else 0",
     "Top bar height in pixels for centered contain fit, zero for invalid content aspect.",
     "Put the extra pixel on the bottom for odd padding.",
     [(800, 600, 2, 100), (800, 401, 2, 0), (800, 300, 2, 0), (200, 201, 2, 50)]),
    ("display", "safe-area", "span inset_start inset_end anchor",
     "lo = min(span, inset_start); lo + anchor * max(0, span - lo - inset_end)",
     "Pixel anchor within a display axis after nonnegative insets, using an anchor fraction. "
     "Overlap favors start.",
     "Increase end inset to clear gesture controls.",
     [(100, 10, 20, 0, 10), (100, 10, 20, 0.5, 45), (40, 30, 20, 1, 30)]),
    ("display", "pixel-snapping", "position camera density",
     "offset = (position - camera) * density; "
     "target = offset + 0.5; "
     "tolerance = 4.440892098500626e-16 * max(abs(position), abs(camera)) * density; "
     "shifted = ceil(target) if ceil(target) - target <= tolerance else target; "
     f"pixel = {boundary('shifted', 'floor')}; "
     "camera + pixel / density if density > 0 else position",
     "Camera relative world position snapped to pixels, ties upward. Nonpositive pixels per "
     "unit disable snapping.",
     "Snap after camera movement to reduce shimmer.",
     [(1.25, 0, 2, 1.5), (-0.25, 0, 2, 0), (2.7, 0.1, 0, 2.7),
      (0.35, 0.2, 10, 0.4), (0.349, 0.2, 10, 0.3), (0.35, 0.4, 10, 0.4)]),
    ("display", "dynamic-resolution", "scale gpu_ms target_ms minimum max_step",
     "ideal = scale * sqrt(target_ms / gpu_ms) if gpu_ms > 0 else scale; max(minimum, min(1, "
     "max(scale - max_step, min(scale + max_step, ideal))))",
     "Next linear resolution fraction assuming time scales with pixel count. Use a positive "
     "current scale at least minimum and fractional step limit.",
     "Lower step limit to smooth swings in GPU cost.",
     [(1, 40, 10, 0.25, 0.125, 0.875), (0.5, 4, 16, 0.5, 1, 1), (0.75, 0, 12, 0.5, 1, 0.75)]),
    ("display", "render-target-pooling", "width alignment border",
     "span = width + 2 * border; ceil(span / alignment) * alignment if alignment > 0 else span",
     "Pool bucket width in pixels including two borders. Zero alignment requests exact size.",
     "Increase alignment for greater target reuse.",
     [(100, 16, 2, 112), (64, 8, 0, 64), (10, 0, 1, 12)]),
    ("display", "variable-rate-shading", "contrast motion_px sharp_limit fast_limit",
     "1 if contrast >= sharp_limit else (4 if motion_px >= fast_limit else 2)",
     "Suggested square shading tile side in pixels for fractional contrast and threshold and "
     "nonnegative motion and threshold in pixels per frame.",
     "Lower sharp limit to preserve more edges.",
     [(0.5, 8, 0.5, 4, 1), (0.1, 4, 0.5, 4, 4), (0, 0, 0.5, 4, 2)]),
    ("display", "foveated-rendering", "dx dy inner outer",
     "radius = sqrt(dx * dx + dy * dy); span = outer - inner; min(1, max(0, (radius - inner) / "
     "span)) if span > 0 else (1 if radius > inner else 0)",
     "Peripheral blend fraction from gaze offsets and nonnegative radii in pixels. Equal or "
     "reversed radii give a hard inner edge.",
     "Enlarge inner radius for uncertain gaze estimates.",
     [(0, 0, 2, 8, 0), (3, 4, 2, 8, 0.5), (5, 0, 4, 4, 1)]),
    ("display", "checkerboard-rendering", "column row frame",
     "total = column + row + frame; 1 if total == 2 * floor(total / 2) else 0",
     "1 to shade this zero based pixel on this frame, 0 to reconstruct it.",
     "Advance parity only when presenting a new sample.",
     [(0, 0, 0, 1), (0, 0, 1, 0), (3, 2, 1, 1)]),
    ("display", "subpixel-jitter", "index samples extent_px",
     "phase = index - floor(index / samples) * samples if samples > 0 else 0; (2 * phase + 1 - "
     "samples) * extent_px / samples if samples > 0 else 0",
     "Centered stratified offset in pixels for one axis using frame index, sample count and "
     "nonnegative half span. Zero samples disable jitter.",
     "Permute indices on the second axis for broader coverage.",
     [(0, 4, 0.5, -0.375), (7, 4, 0.5, 0.375), (1, 0, 1, 0)]),
    ("display", "spatial-upscaling", "pixel source_span output_span",
     "((pixel + 0.5) * source_span / output_span - 0.5) if output_span > 0 else 0",
     "Source texel index for an output pixel center with zero based indices and positive source "
     "size. Empty output returns zero.",
     "Clamp indices before fetching edge taps.",
     [(0, 2, 4, -0.25), (3, 2, 4, 1.25), (3, 8, 8, 3), (0, 1, 0, 0)]),
    ("display", "scanline-mask", "row period lit_rows strength",
     "phase = row - period * floor(row / period) if period > 0 else 0; 1 - strength if period > "
     "0 and phase >= lit_rows else 1",
     "Brightness multiplier for repeating pixel rows with fractional darkening. Zero period "
     "disables the mask.",
     "Raise lit row count to thin the dark bands.",
     [(0, 3, 2, 0.5, 1), (2, 3, 2, 0.5, 0.5), (5, 0, 0, 1, 1)]),
    ("display", "vignette", "x y strength",
     "edge = min(1, x * x + y * y); 1 - strength * edge * edge",
     "Light retained with centered coordinates in [-1,1] and fractional strength.",
     "Scale x by aspect before use for a circular mask on square crops.",
     [(0, 0, 1, 1), (0.5, 0, 1, 0.9375), (1, 1, 0.75, 0.25)]),
    ("display", "frame-pacing", "ready_us origin_us period_us",
     "age = max(0, ready_us - origin_us); origin_us + ceil(age / period_us) * period_us if "
     "period_us > 0 else ready_us",
     "First presentation timestamp at or after readiness and refresh origin in whole "
     "microseconds. Zero period presents immediately.",
     "Keep a fixed origin to avoid accumulating missed frames.",
     [(20, 0, 10, 20), (21, 1, 8, 25), (5, 10, 4, 10), (5, 0, 0, 5)]),
    ("display", "split-screen", "span players gutter index",
     "free = max(0, span - max(0, players - 1) * gutter); floor(free * (index + 1) / players) - "
     "floor(free * index / players) if index < players else 0",
     "Viewport width in pixels for zero based player index after gutters. Invalid slots return "
     "zero.",
     "Reduce gutters if narrow screens lose usable space.",
     [(101, 2, 2, 0, 49), (101, 2, 2, 1, 50), (12, 0, 1, 0, 0)]),
    # Textures
    ("textures", "point-filtering", "uv size",
     "index_raw = uv * size; "
     f"min(size - 1, max(0, {boundary('index_raw', 'floor')}))",
     "Nearest clamped texel index for arbitrary UV with centers at half texels. Empty axis "
     "returns -1.",
     "Use whole magnification to keep pixel widths uniform.",
     [(0, 8, 0), (0.5, 8, 4), (1, 8, 7), (0, 0, -1),
      (0.29, 100, 29), (0.2899, 100, 28)]),
    ("textures", "bilinear-filtering", "a b c d u v",
     "top = a + (b - a) * u; bottom = c + (d - c) * u; top + (bottom - top) * v",
     "Interpolated channel from row major taps and local fractions from the top left center.",
     "Decode color taps to linear light first.",
     [(1, 2, 3, 4, 0, 0, 1), (0, 4, 8, 12, 0.5, 0.25, 4), (0, 0, 0, 1, 1, 1, 1)]),
    ("textures", "trilinear-filtering", "fine coarse lod level",
     "weight = min(1, max(0, lod - level)); fine * (1 - weight) + coarse * weight",
     "Channel between bilinear samples at integer level and level plus one for signed desired "
     "LOD.",
     "Use adjacent levels from the same mip chain.",
     [(4, 8, 1, 2, 4), (4, 8, 2.25, 2, 5), (4, 8, 3, 2, 8)]),
    ("textures", "mip-bias", "footprint bias last_level",
     "raw = log(footprint) / log(2) + bias if footprint > 0 else 0; min(last_level, max(0, raw))",
     "Continuous mip level from nonnegative texels per pixel and signed bias. Zero footprint "
     "picks the base.",
     "Use a small positive bias to reduce distant sparkle.",
     [(1, 0, 6, 0), (4, -0.5, 6, 1.5), (32, 1, 4, 4), (0, 2, 6, 0)]),
    ("textures", "anisotropic-filtering", "major minor budget",
     "width = max(1, minor); min(budget, max(1, ceil(major / width)))",
     "Tap count for ordered nonnegative footprint axes in texels, with one texel minimum width "
     "and zero budget disabling taps.",
     "Cap taps on steep terrain to bound cost.",
     [(8, 2, 8, 4), (12, 0, 4, 4), (0, 0, 8, 1), (3, 2, 0, 0)]),
    ("textures", "mirror-repeat", "uv",
     "cycle = uv - 2 * floor(uv / 2); 1 - abs(cycle - 1)",
     "Mirrored texture coordinate fraction including negative UV tiles.",
     "Use for symmetric trim without a jump at each tile.",
     [(-0.25, 0.25), (1, 1), (2, 0), (3.75, 0.25)]),
    ("textures", "texture-padding", "tile_start tile_size gutter local_uv atlas_size",
     "pad = min(tile_size / 2, gutter + 0.5); (tile_start + pad + local_uv * (tile_size - 2 * "
     "pad)) / atlas_size if atlas_size > 0 else 0",
     "Atlas UV fraction for a local fraction within a valid tile, all sizes and offsets in "
     "texels. Empty atlas returns zero.",
     "Grow gutter for coarser mip sampling.",
     [(0, 8, 1, 0, 16, 0.09375), (8, 8, 1, 1, 16, 0.90625), (0, 2, 2, 1, 4, 0.25)]),
    ("textures", "flipbook-animation", "elapsed fps frames looped",
     "elapsed_frames = elapsed * fps; "
     f"tick = {boundary('elapsed_frames', 'floor')}; "
     "tick - frames * floor(tick / frames) if looped > 0 and frames > 0 else min(tick, frames - 1)",
     "Zero based texture frame for nonnegative playback rate in frames per second. Empty strip "
     "returns -1.",
     "Disable looping for impact decals.",
     [(1, 6, 4, 1, 2), (1, 6, 4, 0, 3), (0, 6, 0, 1, -1),
      (0.58, 50, 30, 0, 29), (0.58, 50, 29, 1, 0)]),
    ("textures", "uv-seam", "first second",
     "delta = second - first; delta - floor(delta + 0.5)",
     "Shortest signed delta between repeat UV fractions, choosing negative on half tile ties.",
     "Unwrap a triangle before interpolating across a seam.",
     [(0.875, 0.125, 0.25), (0, 0.5, -0.5), (0.25, 0.25, 0)]),
    ("textures", "uv-distortion", "du_dx dv_dx du_dy dv_dy",
     "du_dx * dv_dy - dv_dx * du_dy",
     "Signed texel area per screen pixel from two texture gradients in texels per pixel. "
     "Negative marks flipped orientation.",
     "Visualize near zero areas to find collapsed islands.",
     [(1, 0, 0, 1, 1), (0, 2, 3, 0, -6), (1, 2, 2, 4, 0)]),
    ("textures", "triplanar-mapping", "nx ny nz sharpness",
     "p = max(1, sharpness); wx = pow(abs(nx), p); total = wx + pow(abs(ny), p) + pow(abs(nz), "
     "p); wx / total if total > 0 else 0",
     "X projection weight from unit normal or zero vector and sharpness from 1 to 32. Zero "
     "normal returns zero.",
     "Raise sharpness to reduce blurry transitions.",
     [(1, 0, 0, 4, 1), (0.6, 0.8, 0, 2, 0.36), (0, 0, 0, 1, 0)]),
    ("textures", "parallax-mapping", "uv height pivot view_x view_z scale",
     "uv - (height - pivot) * scale * view_x / max(0.1, view_z)",
     "Offset UV from height and pivot fractions, nonnegative UV scale and front facing tangent "
     "space unit view components. Grazing divisor floors at 0.1.",
     "Keep scale small near silhouettes.",
     [(0.5, 1, 0.5, 0.6, 0.8, 0.2, 0.425), (0.5, 0, 0, 1, 0, 1, 0.5), (0, 1, 0, -1, 0, 0.1, 1)]),
    ("textures", "normal-map", "red green",
     "x = 2 * red - 1; y = 2 * green - 1; sqrt(max(0, 1 - x * x - y * y))",
     "Positive tangent normal Z reconstructed from unsigned channel fractions. Out of disk "
     "samples give zero.",
     "Renormalize the full vector after texture compression.",
     [(0.5, 0.5, 1), (0.8, 0.5, 0.8), (1, 1, 0)]),
    ("textures", "virtual-texturing", "x y width height page",
     "columns = ceil(width / page) if page > 0 else 0; floor(y / page) * columns + floor(x / "
     "page) if page > 0 and x < width and y < height else -1",
     "Row major virtual page index for nonnegative integer texel coordinates and sizes. Invalid "
     "lookup returns -1.",
     "Increase page side to reduce page table entries.",
     [(0, 0, 10, 10, 4, 0), (9, 5, 10, 10, 4, 5), (10, 0, 10, 10, 4, -1), (1, 1, 5, 5, 0, -1)]),
    ("textures", "lightmap-resolution", "area density fill block",
     "side = sqrt(area / fill) * density if fill > 0 else 0; "
     "unit_size = max(1, block); "
     "units = side / unit_size; "
     f"{boundary('units', 'ceil')} * unit_size",
     "Estimated square map side for nonnegative surface area and texels per unit with packing "
     "fill fraction. Zero fill returns zero and zero block rounds to texels.",
     "Reserve space for chart padding by reducing fill.",
     [(4, 10, 1, 8, 24), (9, 4, 0.25, 0, 24), (4, 10, 0, 4, 0), (1, 4, 1, 4, 4),
      (10000, 0.07, 1, 1, 7), (10000, 0.07, 1, 0, 7), (10000, 0.07001, 1, 1, 8)]),
    # Shading
    ("shading", "fresnel-effect", "normal_reflectance view_cos",
     "normal_reflectance + (1 - normal_reflectance) * pow(1 - max(0, view_cos), 5)",
     "Schlick reflectance fraction for fractional normal reflectance and signed unit view "
     "cosine.",
     "Lower normal reflectance for less reflective plastic.",
     [(0.04, 1, 0.04), (0.04, 0, 1), (0.2, 0.5, 0.225)]),
    ("shading", "refraction", "incident_cos from_ior to_ior",
     "ratio = from_ior / to_ior if to_ior > 0 else 0; disc = 1 - ratio * ratio * (1 - "
     "incident_cos * incident_cos); sqrt(max(0, disc)) if disc >= 0 and from_ior > 0 and to_ior "
     "> 0 else -1",
     "Transmitted cosine magnitude from incident cosine fraction. Invalid refractive indices or "
     "total internal reflection return -1.",
     "Switch to reflection for a negative result.",
     [(1, 1, 1.5, 1), (0, 2, 1, -1), (0.6, 1, 1, 0.6), (1, 1, 0, -1)]),
    ("shading", "metallic-map", "base dielectric metal",
     "dielectric + (base - dielectric) * metal",
     "Normal specular color channel for fractional linear base color, dielectric reflectance "
     "and metallic mask.",
     "Use intermediate masks at boundaries between exposed metal and paint.",
     [(0.8, 0.04, 0, 0.04), (0.8, 0.04, 1, 0.8), (0.6, 0.2, 0.5, 0.4)]),
    ("shading", "roughness-map", "roughness variance",
     "alpha = roughness * roughness; sqrt(min(1, alpha * alpha + variance))",
     "Effective microfacet width from perceptual roughness fraction and nonnegative slope "
     "variance, capped at one.",
     "Increase variance on distant normal maps to soften sparkle.",
     [(0.5, 0, 0.25), (0, 0.25, 0.5), (1, 1, 1)]),
    ("shading", "ggx-distribution", "half_cos alpha",
     "a2 = max(0.001, alpha) * max(0.001, alpha); c2 = half_cos * half_cos; denom = (1 - c2) + "
     "c2 * a2; a2 / (3.141592653589793 * denom * denom) if half_cos > 0 else 0",
     "Isotropic GGX normal distribution for signed unit half vector cosine and fractional width "
     "floored at 0.001.",
     "Increase width to broaden the specular lobe.",
     [(1, 1, 0.318309886), (1, 0.5, 1.273239545), (0, 1, 0)]),
    ("shading", "anisotropic-shading", "tangent_dot bitangent_dot width_x width_y",
     "u = tangent_dot / max(0.01, width_x); v = bitangent_dot / max(0.01, width_y); exp(-(u * u "
     "+ v * v))",
     "Stylized Gaussian highlight weight for tangent frame half vector projections and "
     "fractional widths floored at 0.01.",
     "Stretch one width along brushed metal grain.",
     [(0, 0, 0, 0, 1), (0.5, 0, 0.5, 1, 0.367879441), (0, 1, 1, 0.5, 0.018315639)]),
    ("shading", "clear-coat", "base coat reflectance",
     "through = 1 - reflectance; coat * reflectance + base * through * through",
     "Linear radiance channel with fractional coat reflectance and approximate double "
     "transmission of nonnegative base light. Coat input is unweighted radiance.",
     "Raise reflectance to darken the substrate beneath highlights.",
     [(4, 2, 0, 4), (4, 2, 1, 2), (8, 2, 0.5, 3)]),
    ("shading", "thin-film-interference", "thickness_nm wavelength_nm ior transmitted_cos",
     "cycles = 2 * thickness_nm * ior * transmitted_cos / wavelength_nm if wavelength_nm > 0 "
     "else 0; 0.5 - 0.5 * cos(6.283185307179586 * cycles)",
     "Two ray interference weight for nonnegative thickness, positive index and transmitted "
     "cosine fraction with one phase inversion. Invalid wavelength gives zero.",
     "Sample several visible wavelengths for iridescent tints.",
     [(0, 500, 1, 1, 0), (125, 500, 1, 1, 1), (125, 500, 1, 0.5, 0.5), (125, 0, 1, 1, 0)]),
    ("shading", "toon-shading", "light_cos bands ambient",
     "n = max(1, bands - 1); shade = floor(max(0, light_cos) * n + 0.5) / n; ambient + (1 - "
     "ambient) * shade",
     "Brightness fraction quantized to at least two bands from signed unit light cosine and "
     "ambient floor fraction.",
     "Reduce band count for larger flat shapes.",
     [(-1, 3, 0.2, 0.2), (0.3, 3, 0.2, 0.6), (1, 1, 0, 1)]),
    ("shading", "wrapped-diffuse", "light_cos wrap",
     "positive = max(0, light_cos + wrap); positive / (1 + wrap)",
     "Diffuse weight with signed unit light cosine and fractional wrap around the terminator.",
     "Add wrap to soften shading on foliage.",
     [(-1, 1, 0), (0, 1, 0.5), (1, 0.5, 1)]),
    ("shading", "alpha-clipping", "alpha mask cutoff",
     "1 if alpha * mask >= cutoff else 0",
     "1 to keep a fragment at or above cutoff, 0 to discard. All inputs are fractions.",
     "Raise cutoff to trim leaf fringes.",
     [(0.5, 0.5, 0.25, 1), (1, 0.25, 0.5, 0), (0, 0, 0, 1)]),
    ("shading", "premultiplied-alpha", "front back front_alpha",
     "front + back * (1 - front_alpha)",
     "Source over channel for two premultiplied linear colors and fractional front opacity.",
     "Premultiply before filtering to keep color out of transparent edges.",
     [(0, 0.8, 0, 0.8), (0.2, 0.6, 0.5, 0.5), (0.7, 1, 1, 0.7)]),
    ("shading", "weighted-transparency", "weighted_sum weight_sum revealage background",
     "average = weighted_sum / weight_sum if weight_sum > 0 else background; average * (1 - "
     "revealage) + background * revealage",
     "Approximate transparent resolve channel for a weighted color sum, nonnegative combined "
     "weight and remaining visibility fraction. Empty layers show background.",
     "Bias weights toward close fragments for stronger depth separation.",
     [(4, 2, 0.25, 0, 1.5), (0, 0, 0, 3, 3), (2, 1, 1, 4, 4)]),
    ("shading", "screen-blend", "base overlay opacity",
     "1 - (1 - base) * (1 - overlay * opacity)",
     "Screen blended channel for display color and opacity fractions.",
     "Use low opacity for soft glows over bright backgrounds.",
     [(0, 1, 1, 1), (0.5, 0.5, 0.5, 0.625), (0.25, 1, 0, 0.25)]),
    ("shading", "signed-distance-outline", "distance_px width_px feather_px",
     "gap = width_px - abs(distance_px); min(1, max(0, 0.5 + gap / feather_px)) if feather_px > "
     "0 else (1 if gap >= 0 else 0)",
     "Stroke coverage for signed edge distance and nonnegative half width and feather in "
     "pixels. Zero feather includes the hard edge.",
     "Use a one pixel feather to smooth diagonal strokes.",
     [(-2, 2, 1, 0.5), (4, 2, 0, 0), (0, 1, 1, 1)]),
    # Lighting
    ("lighting", "inverse-square-falloff", "intensity distance radius",
     "r = max(distance, radius); intensity / (r * r) if r > 0 else 0",
     "Incident light proxy for nonnegative intensity, distance and source radius. Coincident "
     "point sources of zero size return zero.",
     "Set a positive radius to cap nearby brightness.",
     [(100, 5, 1, 4), (100, 1, 2, 25), (10, 0, 0, 0)]),
    ("lighting", "spotlight", "axis_cos inner_cos outer_cos",
     "width = inner_cos - outer_cos; t = max(0, min(1, (axis_cos - outer_cos) / width)) if "
     "width > 0 else (1 if axis_cos >= inner_cos else 0); t * t * (3 - 2 * t)",
     "Smooth cone weight from signed unit cosines. Equal or reversed bounds use a hard inner "
     "cutoff.",
     "Reduce outer cosine to widen the penumbra.",
     [(1, 0.8, 0.4, 1), (0.6, 0.8, 0.4, 0.5), (0.4, 0.5, 0.5, 0)]),
    ("lighting", "area-light", "radius distance facing_cos",
     "r2 = radius * radius; denom = r2 + distance * distance; max(0, facing_cos) * r2 / denom "
     "if denom > 0 else 0",
     "Disk irradiance fraction for on axis receiver with signed facing cosine and nonnegative "
     "lengths. Approximate tilt by center direction and return zero for a degenerate disk.",
     "Increase radius to spread near field light.",
     [(2, 2, 1, 0.5), (3, 4, 0.5, 0.18), (0, 0, 1, 0)]),
    ("lighting", "light-linking", "group include_group exclude_group",
     "1 if group != exclude_group and (include_group < 0 or group == include_group) else 0",
     "1 when a nonnegative integer receiver group gets light, else 0. Use -1 for either unset "
     "selector, exclusion wins.",
     "Exclude the hero group from background fill lights.",
     [(2, -1, -1, 1), (3, 3, 3, 0), (1, 2, -1, 0)]),
    ("lighting", "light-absorption", "incident absorption path",
     "incident * exp(-absorption * path)",
     "Transmitted channel for nonnegative incident light, absorption per world unit and path "
     "length in a uniform medium.",
     "Raise red absorption to tint deep water blue.",
     [(4, 0, 8, 4), (2, 1, 1, 0.735758882), (3, 0.5, 0, 3)]),
    ("lighting", "height-fog", "density altitude base half_height",
     "rise = max(0, altitude - base); density * pow(0.5, rise / half_height) if half_height > 0 "
     "else (density if rise == 0 else 0)",
     "Local nonnegative extinction per unit for nonnegative base density and signed heights in "
     "world units. Nonpositive half height cuts off above base.",
     "Lower half height to confine fog to valleys.",
     [(2, -3, 0, 4, 2), (2, 8, 0, 4, 0.5), (2, 2, 1, 0, 0)]),
    ("lighting", "distance-fog", "distance start extinction",
     "tau = max(0, distance - start) * extinction; 1 - exp(-tau * tau)",
     "Squared exponential fog blend fraction for nonnegative distance, clear range and "
     "extinction per unit.",
     "Lengthen clear range to preserve nearby contrast.",
     [(5, 5, 1, 0), (7, 5, 0.5, 0.632120559), (9, 5, 0.5, 0.981684361)]),
    ("lighting", "local-fog-volume", "entry exit_depth scene_depth density",
     "span = max(0, min(exit_depth, scene_depth) - max(0, entry)); span * density",
     "Optical depth inside a constant density volume. Use signed ray distances for "
     "intersections and nonnegative scene distance and density per unit.",
     "Clip against the opaque surface to prevent fog behind walls.",
     [(-2, 4, 3, 0.5, 1.5), (2, 6, 8, 1, 4), (4, 7, 2, 3, 0)]),
    ("lighting", "volume-ray-marching", "accumulated throughput source extinction step_length",
     "trans = exp(-extinction * step_length); integral = (1 - trans) / extinction if extinction "
     "* step_length > 0.000001 else step_length; accumulated + throughput * source * integral",
     "Next radiance channel for fractional throughput and nonnegative light per unit, "
     "extinction per unit and step length. Uses a thin step approximation near zero.",
     "Shorten steps near sharp density changes.",
     [(1, 1, 2, 0, 3, 7), (0, 0.5, 2, 1, 1, 0.632120559), (3, 0, 8, 1, 2, 3)]),
    ("lighting", "forward-scattering", "scatter_cos asymmetry",
     "g = max(-0.99, min(0.99, asymmetry)); denom = 1 + g * g - 2 * g * scatter_cos; (1 - g * "
     "g) / (denom * sqrt(denom))",
     "Henyey Greenstein phase relative to isotropic for unit direction cosine and signed "
     "asymmetry clamped to +/-0.99. Cosine one is forward.",
     "Increase positive asymmetry for bright shafts facing the light.",
     [(1, 0, 1), (1, 0.5, 6), (-1, 0.5, 0.222222222)]),
    ("lighting", "rayleigh-scattering", "wavelength_nm reference_nm scatter_cos",
     "ratio = reference_nm / wavelength_nm if wavelength_nm > 0 else 0; 0.75 * (1 + scatter_cos "
     "* scatter_cos) * pow(ratio, 4)",
     "Relative molecular scattering for visible wavelengths and signed unit cosine. Nonpositive "
     "sampled wavelength returns zero.",
     "Choose a green reference wavelength for balanced scaling.",
     [(500, 500, 0, 0.75), (500, 500, 1, 1.5), (600, 450, 0, 0.237304688), (0, 500, 1, 0)]),
    ("lighting", "contact-hardening-shadows", "receiver blocker radius",
     "separation = max(0, receiver - blocker); radius * separation / blocker if blocker > 0 "
     "else 0",
     "Estimated penumbra radius in world units for nonnegative light space depths and emitter "
     "radius. Zero blocker depth means no blocker.",
     "Widen the emitter for softer distant shadows.",
     [(5, 5, 2, 0), (8, 2, 1, 3), (10, 0, 3, 0)]),
    ("lighting", "shadow-bias", "normal_cos constant slope cap",
     "c = abs(normal_cos); tangent = sqrt(max(0, 1 - c * c)) / max(0.001, c); min(cap, constant "
     "+ slope * tangent)",
     "Depth bias from signed unit light cosine and nonnegative constant, slope scale and cap in "
     "shadow depth units.",
     "Lower cap if shadows detach at grazing angles.",
     [(1, 1, 2, 8, 1), (0.6, 1, 3, 10, 5), (0, 1, 3, 8, 8)]),
    ("lighting", "shadow-cascade", "near_z far_z fraction blend",
     "linear = near_z + (far_z - near_z) * fraction; geometric = near_z * pow(far_z / near_z, "
     "fraction) if near_z > 0 and far_z >= near_z else linear; linear + (geometric - linear) * "
     "blend",
     "Split distance between linear and logarithmic placement for fractional split position and "
     "blend. Invalid positive ordered depths use linear only.",
     "Favor logarithmic placement for detailed nearby shadows.",
     [(1, 9, 0.5, 1, 3), (1, 9, 0.5, 0.5, 4), (0, 10, 0.5, 1, 5)]),
    ("lighting", "reflection-probe-blending", "distance_a distance_b radius_a radius_b",
     "a = max(0, 1 - distance_a / radius_a) if radius_a > 0 else 0; b = max(0, 1 - distance_b / "
     "radius_b) if radius_b > 0 else 0; a / (a + b) if a + b > 0 else 0",
     "First probe weight from nonnegative distances and influence radii. Zero radius disables a "
     "probe and no coverage gives zero.",
     "Use the sky as fallback when both weights vanish.",
     [(0, 0, 2, 2, 0.5), (1, 5, 2, 3, 1), (0, 0, 0, 0, 0)]),
    # Color
    ("color", "srgb-decode", "encoded",
     "encoded / 12.92 if encoded <= 0.04045 else pow((encoded + 0.055) / 1.055, 2.4)",
     "Linear channel fraction from an sRGB code fraction.",
     "Decode before lighting and interpolation.",
     [(0, 0), (0.5, 0.21404114), (1, 1), (0.01292, 0.001)]),
    ("color", "srgb-encode", "linear",
     "12.92 * linear if linear <= 0.0031308 else 1.055 * pow(linear, 1 / 2.4) - 0.055",
     "sRGB code fraction from a linear channel fraction.",
     "Apply once after tone mapping when writing to an unencoded target.",
     [(0.001, 0.01292), (0.5, 0.735356983), (1, 1)]),
    ("color", "relative-luminance", "red green blue",
     "0.2126 * red + 0.7152 * green + 0.0722 * blue",
     "Relative luminance for linear sRGB channel fractions.",
     "Check HUD contrast against the area directly behind text.",
     [(1, 0, 0, 0.2126), (0, 1, 0, 0.7152), (1, 1, 1, 1)]),
    ("color", "contrast-ratio", "foreground background",
     "(max(foreground, background) + 0.05) / (min(foreground, background) + 0.05)",
     "Contrast ratio between two relative luminance fractions.",
     "Add a backing plate when the worst scene background reduces contrast.",
     [(0, 1, 21), (0.2, 0.2, 1), (0.45, 0.05, 5)]),
    ("color", "auto-exposure", "luminance key min_ev max_ev",
     "goal = log(key / luminance) / log(2) if luminance > 0 and key > 0 else max_ev; "
     "max(min_ev, min(max_ev, goal))",
     "Target exposure stops for nonnegative metered luminance, positive gray key and ordered EV "
     "limits. Darkness uses maximum EV.",
     "Lower maximum gain to keep caves dark.",
     [(0.25, 0.5, -3, 3, 1), (0, 0.2, -2, 2, 2), (8, 0.25, -2, 2, -2)]),
    ("color", "exposure-compensation", "radiance stops saturation",
     "scaled = radiance * pow(2, stops); min(saturation, scaled)",
     "Exposed channel for nonnegative radiance and saturation point with signed compensation "
     "within 32 stops.",
     "Reserve a high ceiling for bloom extraction.",
     [(2, -1, 4, 1), (3, 2, 8, 8), (0, 0, 1, 0)]),
    ("color", "exposure-histogram", "luminance low_ev high_ev bins",
     "ev = log(luminance) / log(2) if luminance > 0 else low_ev; "
     "nearest = floor(ev + 0.5); "
     "stable = nearest if abs(ev - nearest) <= 4.440892098500626e-16 * abs(ev) else ev; "
     "span = high_ev - low_ev; "
     "position = (stable - low_ev) * bins / span if span > 0 else 0; "
     f"bucket = {boundary('position', 'floor')}; "
     "min(bins - 1, max(0, bucket))",
     "Log luminance bin index for nonnegative light and EV bounds. Invalid span uses first bin "
     "and zero bins return -1.",
     "Exclude extreme bins to reduce sensitivity to flashes.",
     [(0, -2, 2, 8, 0), (1, -2, 2, 8, 4), (8, -2, 2, 8, 7), (1, 0, 0, 0, -1),
      (1.862645149230957e-09, -30, -28, 2, 1), (1.860782504081726e-09, -30, -28, 2, 0), (536870912, 28, 30, 2, 1)]),
    ("color", "white-balance", "channel neutral_sample target gain_cap",
     "gain = min(gain_cap, target / neutral_sample) if neutral_sample > 0 else 1; channel * gain",
     "Corrected linear channel from nonnegative sampled and desired neutral levels and gain cap "
     "at least one. Black reference bypasses correction.",
     "Limit gain to avoid amplifying noise in weak channels.",
     [(2, 0.25, 0.5, 4, 4), (1, 0.1, 1, 3, 3), (2, 0, 1, 2, 2)]),
    ("color", "tone-mapping", "luminance white",
     "shoulder = luminance / (white * white) if white > 0 else 0; min(1, (luminance / (1 + "
     "luminance)) * (1 + shoulder))",
     "Extended Reinhard display fraction for nonnegative scene luminance. Nonpositive white "
     "selects the basic curve.",
     "Raise white to retain brighter details.",
     [(0, 1, 0), (1, 2, 0.625), (4, 4, 1), (3, 0, 0.75)]),
    ("color", "bloom-threshold", "brightness threshold knee",
     "delta = brightness - threshold; ramp = min(2 * knee, max(0, delta + knee)); soft = ramp * "
     "ramp / (4 * knee) if knee > 0 else 0; max(soft, delta)",
     "Light above a soft bloom threshold with nonnegative brightness and knee from zero to "
     "threshold in linear units.",
     "Widen the knee for a gentler glow onset.",
     [(2, 2, 1, 0.25), (0, 2, 1, 0), (5, 2, 0, 3)]),
    ("color", "color-lookup-table", "red blue side",
     "slice_index = floor(blue * max(0, side - 1) + 0.5); (slice_index * side + red * (side - "
     "1) + 0.5) / (side * side) if side > 0 else 0",
     "Horizontal UV for a cubic LUT flattened into adjacent blue slices using red and blue "
     "fractions and nearest slice. Zero side returns zero.",
     "Increase cube side to reduce steps along blue.",
     [(0, 0, 2, 0.125), (1, 1, 2, 0.875), (0.5, 0, 1, 0.5), (0, 0, 0, 0)]),
    ("color", "dithering", "channel levels threshold",
     "n = max(1, levels - 1); scaled = channel * n; lo = floor(scaled); (lo + 1) / n if scaled "
     "- lo > threshold else lo / n",
     "Quantized display fraction for a channel fraction and threshold in [0,1), using at least "
     "two levels.",
     "Vary threshold across pixels to break up banding.",
     [(0, 2, 0, 0), (0.25, 3, 0.4, 0.5), (0.25, 3, 0.5, 0), (1, 2, 0, 1)]),
    ("color", "color-saturation", "channel luma amount",
     "adjusted = luma + (channel - luma) * amount; min(1, max(0, adjusted))",
     "Display channel fraction for channel and luminance fractions and nonnegative saturation "
     "multiplier.",
     "Set amount to zero for a grayscale readability check.",
     [(0.8, 0.4, 0, 0.4), (0.8, 0.4, 2, 1), (0.1, 0.5, 1, 0.1)]),
    ("color", "gamut-compression", "peak trough neutral",
     "upper = (1 - neutral) / (peak - neutral) if peak > 1 else 1; lower = neutral / (neutral - "
     "trough) if trough < 0 else 1; min(upper, lower)",
     "Largest chroma multiplier toward a neutral fraction keeping all channels in range. Supply "
     "maximum and minimum channel values before clipping.",
     "Scale all channel deviations by the same factor to retain hue direction.",
     [(1, 0, 0.5, 1), (1.5, 0, 0.5, 0.5), (2, -2, 0.5, 0.2)]),
    ("color", "highlight-clipping", "red green blue ceiling",
     "r = 1 if red >= ceiling else 0; g = 2 if green >= ceiling else 0; b = 4 if blue >= "
     "ceiling else 0; r + g + b",
     "Clipped channel mask with red 1, green 2 and blue 4 for a positive linear ceiling.",
     "Lower ceiling slightly to flag near clipping in a debug overlay.",
     [(1, 0, 1, 1, 5), (0, 0, 0, 1, 0), (2, 2, 2, 1, 7)]),
    # Reconstruction
    ("reconstruction", "temporal-reprojection", "uv motion_px previous_jitter current_jitter span",
     "shift = previous_jitter - current_jitter - motion_px; uv + shift / span if span > 0 else "
     "uv",
     "Previous frame UV along one axis from current UV, unjittered current minus previous "
     "motion and signed jitter in pixels. Empty axis preserves UV.",
     "Reject samples beyond the viewport before reading history.",
     [(0.5, 10, 0, 0, 100, 0.4), (0, -2, 0.5, -0.5, 10, 0.3), (1, 2, 0, 0, 0, 1)]),
    ("reconstruction", "history-rejection", "current_z prior_z tolerance relative cut",
     "error = abs(current_z - prior_z); 0 if cut > 0 or error > tolerance + relative * "
     "current_z else 1",
     "1 to reuse history for nonnegative comparable depths within absolute distance plus "
     "fractional tolerance. Camera cuts force zero.",
     "Reduce relative tolerance if distant outlines leave trails.",
     [(10, 11, 0, 0.1, 0, 1), (10, 12, 0, 0.1, 0, 0), (2, 2, 1, 0, 1, 0)]),
    ("reconstruction", "variance-clipping", "history mean mean_square sigma",
     "spread = sigma * sqrt(max(0, mean_square - mean * mean)); min(mean + spread, max(mean - "
     "spread, history))",
     "History channel clamped to a neighborhood interval using first and second raw moments and "
     "nonnegative deviation count.",
     "Increase sigma to preserve highlights during motion.",
     [(8, 2, 5, 2, 4), (-1, 2, 4, 3, 2), (2, 2, 8, 1, 2)]),
    ("reconstruction", "temporal-accumulation", "current history age cap reactive",
     "count = min(age, cap); weight = (1 - reactive) * count / (count + 1); current + (history "
     "- current) * weight",
     "Resolved channel from prior sample count, count cap and reactive fraction. Full "
     "reactivity uses current only.",
     "Increase reactivity for animated emissive surfaces.",
     [(2, 6, 0, 10, 0, 2), (2, 6, 5, 3, 0, 5), (2, 6, 3, 3, 1, 2)]),
    ("reconstruction", "denoising", "distance_px depth_delta normal_cos spatial_scale depth_scale",
     "a = distance_px / spatial_scale if spatial_scale > 0 else 0; b = depth_delta / "
     "depth_scale if depth_scale > 0 else 0; max(0, normal_cos) * exp(-0.5 * (a * a + b * b))",
     "Bilateral tap weight for signed unit normal cosine, pixel offset and depth difference. "
     "Nonpositive Gaussian scales disable their respective tests.",
     "Normalize by the sum of weights and reduce depth scale at silhouettes.",
     [(0, 0, 1, 1, 1, 1), (1, 1, 1, 1, 1, 0.367879441), (0, 2, -1, 0, 0, 0)]),
    ("reconstruction", "unsharp-mask", "center blur strength threshold",
     "detail = center - blur; center + strength * detail if abs(detail) > threshold else center",
     "Sharpened channel before clipping using nonnegative strength and contrast threshold.",
     "Raise threshold to avoid sharpening low level noise.",
     [(0.5, 0.25, 1, 0.25, 0.5), (0.8, 0.4, 0.5, 0.1, 1), (0.2, 0.6, 1, 0, -0.2)]),
    ("reconstruction", "sobel-edge", "nw n ne w e sw s se",
     "gx = ne + 2 * e + se - nw - 2 * w - sw; gy = sw + 2 * s + se - nw - 2 * n - ne; sqrt(gx * "
     "gx + gy * gy) / 4",
     "Sobel gradient magnitude for eight neighboring luminance fractions, scaled to one for a "
     "straight full step.",
     "Threshold the magnitude for ink outlines.",
     [(1, 1, 1, 1, 1, 1, 1, 1, 0), (0, 0, 1, 0, 1, 0, 0, 1, 1), (0, 0, 0, 0, 0, 0, 0, 1, 0.353553391)]),
    ("reconstruction", "median-filter", "a b c",
     "low = min(a, b); high = max(a, b); max(low, min(high, c))",
     "Middle channel among three samples along a scanline.",
     "Use on isolated bright specks before bloom extraction.",
     [(0, 10, 1, 1), (5, 2, 0, 2), (4, 4, 8, 4)]),
    ("reconstruction", "depth-fade", "scene_z fragment_z softness",
     "gap = scene_z - fragment_z; min(1, max(0, gap / softness)) if softness > 0 else (1 if gap "
     "> 0 else 0)",
     "Soft particle opacity factor for linear depths and nonnegative fade distance. Zero "
     "softness gives a strict depth test.",
     "Increase softness to hide smoke intersections.",
     [(4, 5, 1, 0), (5, 4, 2, 0.5), (5, 4, 0, 1)]),
    ("reconstruction", "backface-culling", "ax ay bx by cx cy clockwise",
     "area = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax); signed = -area if clockwise > 0 "
     "else area; 1 if signed > 0 else 0",
     "1 to keep a front triangle in screen coordinates with Y up, 0 for back or degenerate. "
     "Flag selects clockwise front faces.",
     "Flip winding for mirrored transforms.",
     [(0, 0, 1, 0, 0, 1, 0, 1), (0, 0, 1, 0, 0, 1, 1, 0), (0, 0, 1, 1, 2, 2, 1, 0)]),
    ("reconstruction", "perspective-interpolation", "a b inv_w_a inv_w_b fraction",
     "left = (1 - fraction) * inv_w_a; right = fraction * inv_w_b; total = left + right; (left "
     "* a + right * b) / total if total > 0 else a",
     "Perspective correct edge attribute at a screen fraction with nonnegative reciprocal clip "
     "weights. Zero total uses first attribute.",
     "Clip edges behind the camera before interpolation.",
     [(0, 9, 2, 1, 0.5, 3), (2, 4, 1, 1, 1, 4), (3, 8, 0, 0, 0.5, 3)]),
    ("reconstruction", "hierarchical-level-of-detail", "projected_error threshold hysteresis coarse",
     "limit = threshold * (1 + hysteresis if coarse > 0 else 1 - hysteresis); 1 if "
     "projected_error <= limit else 0",
     "1 for coarse cluster, 0 for children from nonnegative projected error and threshold in "
     "pixels, fractional hysteresis and prior coarse flag.",
     "Increase hysteresis if clusters switch repeatedly.",
     [(5, 4, 0.25, 1, 1), (5, 4, 0.25, 0, 0), (3, 4, 0.25, 0, 1)]),
    ("reconstruction", "texture-streaming-budget", "resident pending request budget pinned",
     "excess = max(0, resident + pending + request - budget); excess if excess <= resident - "
     "pinned else -1",
     "Bytes to evict for a new request including pending loads, or -1 to defer. Pinned bytes "
     "are part of resident bytes.",
     "Reserve headroom for uploads by lowering budget.",
     [(50, 10, 10, 100, 20, 0), (80, 10, 30, 100, 60, 20), (80, 10, 30, 100, 70, -1)]),
    ("reconstruction", "shadow-caching", "dirty moved age max_age visible",
     "1 if visible > 0 and (dirty > 0 or moved > 0 or age >= max_age) else 0",
     "1 to refresh a visible shadow after caster changes, light motion or expiry, else 0. Ages "
     "count frames.",
     "Shorten maximum age for slowly changing foliage.",
     [(1, 0, 0, 5, 0, 0), (0, 0, 5, 5, 1, 1), (0, 1, 1, 5, 1, 1), (0, 0, 4, 5, 1, 0)]),
    ("reconstruction", "overdraw", "fragments width height coverage",
     "pixels = width * height * coverage; fragments / pixels if pixels > 0 else 0",
     "Average shaded fragments per covered pixel for pixel dimensions and coverage fraction. No "
     "coverage returns zero.",
     "Compare the same view before and after sorting opaque draws.",
     [(200, 10, 10, 1, 2), (30, 10, 6, 0.25, 2), (0, 10, 10, 0, 0), (45, 5, 3, 1, 3)]),
]
