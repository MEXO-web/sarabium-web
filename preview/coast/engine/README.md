# Engine path

Frames come from three.js in headless Chrome, not from the numpy rasteriser in work/.

    (python3 -m http.server 8123 --bind 127.0.0.1 &) ; sleep 1
    node engine/shoot.mjs "ex=-628&ey=-8&ez=1.62&tx=-700&ty=-14&tz=-0.55&fov=65" /downloads/hero.png 1400 800

viewer.html loads ../work/full_blockout.glb and builds the look in shaders:
- sky: gradient + sun glow + a three-octave cloud layer with a lit edge on the sun side
- sand: MeshStandardMaterial patched in onBeforeCompile; grain and the wet/dry gradient
  come from the world position in the fragment shader, so the mesh carries one tone
- water: custom ShaderMaterial, premultiplied blending, Beer-Lambert absorption over the
  authored bed profile, four wave trains summed as slopes, Fresnel, sun specular, foam
- sun: one DirectionalLight at azimuth 265 / elevation 22 with a 2048 shadow map,
  hemisphere ambient, ACES tone mapping at exposure 1.2

Camera query: ex,ey,ez,tx,ty,tz,fov,w,h (frame coords: x east, y north, z up).
shoot.mjs waits for window.__READY__ (set after 4 rendered frames) before capturing, so a
capture is never a frame that has not been drawn. It reports draw calls and triangles from
renderer.info at the same moment.
