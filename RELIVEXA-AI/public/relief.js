// Photo -> depth map -> relief STL and 3-axis G-code. Runs entirely in the browser.
function reliefSTL(h, nx, ny, s, base) {          // h: heights in mm, row 0 = front (Y=0)
  const t = [], P = (i, j, top) => [i * s, j * s, top ? base + h[j * nx + i] : 0];
  const quad = (a, b, c, d) => t.push([a, b, c], [a, c, d]);
  for (let j = 0; j < ny - 1; j++) for (let i = 0; i < nx - 1; i++) {
    quad(P(i,j,1), P(i+1,j,1), P(i+1,j+1,1), P(i,j+1,1));
    quad(P(i,j,0), P(i,j+1,0), P(i+1,j+1,0), P(i+1,j,0));
  }
  for (let i = 0; i < nx - 1; i++) { quad(P(i,0,0), P(i+1,0,0), P(i+1,0,1), P(i,0,1)); quad(P(i+1,ny-1,0), P(i,ny-1,0), P(i,ny-1,1), P(i+1,ny-1,1)); }
  for (let j = 0; j < ny - 1; j++) { quad(P(0,j+1,0), P(0,j,0), P(0,j,1), P(0,j+1,1)); quad(P(nx-1,j,0), P(nx-1,j+1,0), P(nx-1,j+1,1), P(nx-1,j,1)); }
  const v = new DataView(new ArrayBuffer(84 + t.length * 50)); v.setUint32(80, t.length, true);
  t.forEach((tri, n) => tri.forEach((p, k) => p.forEach((c, a) => v.setFloat32(84 + n * 50 + 12 + k * 12 + a * 4, c, true))));
  return v.buffer;
}
function reliefGcode(h, nx, ny, s, depth, o) {    // ball-nose raster: roughing layers, then finishing
  const r = o.tool / 2, R = Math.floor(r / s), tip = new Float32Array(nx * ny).fill(-depth);
  for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++)
    for (let b = -R; b <= R; b++) for (let a = -R; a <= R; a++) {
      const x = i + a, y = j + b, d2 = (a * a + b * b) * s * s;
      if (x < 0 || y < 0 || x >= nx || y >= ny || d2 > r * r) continue;
      const z = h[y * nx + x] - depth - r + Math.sqrt(r * r - d2);   // keeps the ball from gouging
      if (z > tip[j * nx + i]) tip[j * nx + i] = Math.min(0, z);
    }
  const g = ["(RELIVEXA relief, BALL-NOSE " + o.tool + " mm - SIMULATE AND AIR-CUT FIRST)", "(Zero: lower-left of image, top of flat stock)",
    "G21 G90 G17" + (o.controller == "grbl" ? "" : " G40 G49 G80")];
  if (o.controller != "grbl") g.push("T1 M6");
  g.push("G0 Z" + o.safe, "M3 S" + o.rpm, "G4 P" + (o.controller == "mach3" ? 3000 : 3));
  const k = Math.max(1, Math.floor(o.stepover / s)), rows = [];
  for (let j = 0; j < ny; j += k) rows.push(j);
  if (rows.at(-1) != ny - 1) rows.push(ny - 1);
  const pass = (floor, leave) => rows.forEach((j, n) => {
    for (let c = 0; c < nx; c++) {
      const i = n % 2 ? nx - 1 - c : c, z = Math.max(floor, Math.min(0, tip[j * nx + i] + leave)).toFixed(3);
      if (!c) g.push("G0 X" + (i*s).toFixed(3) + " Y" + (j*s).toFixed(3), "G1 Z" + z + " F" + o.plunge);
      else g.push("G1 X" + (i*s).toFixed(3) + " Z" + z + " F" + o.feed);
    }
    g.push("G0 Z" + o.safe);
  });
  for (let z = o.passdepth; z < depth + o.passdepth; z += o.passdepth) pass(-Math.min(z, depth), 0.5);
  pass(-depth, 0);
  g.push("M5", o.controller == "linuxcnc" ? "M2" : "M30");
  return g.join("\n") + "\n";
}
if (typeof document != "undefined") {
  $("cncbox").insertAdjacentHTML("afterbegin", `<h3>Relief: photo to depth map (AI)</h3><input id="rimg" type="file" accept="image/png,image/jpeg,image/bmp,image/webp">
  <label>Width (mm)<input id="rw" type="number" value="200"></label><label>Relief depth (mm)<input id="rd" type="number" value="8"></label>
  <label>Base thickness (mm)<input id="rb" type="number" value="4"></label><label>Ball-nose diameter (mm)<input id="rt" type="number" value="3"></label>
  <label><input id="rinv" type="checkbox" style="width:auto"> Invert depth</label><button id="rgo">Generate relief</button>
  <div id="rout" hidden><canvas id="rmap" style="width:100%"></canvas><button id="rpng">Depth map PNG</button><button id="rstl">Relief STL</button><button id="rnc">Relief G-code</button></div>
  <p>G-code uses the controller, feed and machine settings below.</p>`);
  let model, R;
  const save = (data, name) => { const a = document.createElement("a"); a.href = URL.createObjectURL(new Blob([data])); a.download = name; a.click(); };
  $("rgo").onclick = run(async () => {
    const f = $("rimg").files[0]; if (!f) throw Error("Choose a photo first");
    const w = +$("rw").value, depth = +$("rd").value, base = +$("rb").value;
    if (!(w >= 20 && w <= 1200 && depth > 0 && depth <= 50 && base >= 1)) throw Error("Width 20-1200, depth up to 50, base at least 1 mm");
    $("msg").textContent = "Loading AI model (first time takes a while)…";
    model ||= await (await import("https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.5.1")).pipeline("depth-estimation", "onnx-community/depth-anything-v2-small", { dtype: "q8" });
    $("msg").textContent = "Reading depth…";
    const url = URL.createObjectURL(f), { depth: map } = await model(url); URL.revokeObjectURL(url);
    const scale = Math.min(1, 320 / Math.max(map.width, map.height)), nx = Math.round(map.width * scale), ny = Math.round(map.height * scale);
    const h = new Float32Array(nx * ny), c = $("rmap"); c.width = nx; c.height = ny;
    const x2 = c.getContext("2d"), img = x2.createImageData(nx, ny);
    for (let y = 0; y < ny; y++) for (let x = 0; x < nx; x++) {
      let v = map.data[Math.floor(y / scale) * map.width + Math.floor(x / scale)]; if ($("rinv").checked) v = 255 - v;
      h[(ny - 1 - y) * nx + x] = v / 255 * depth; img.data.set([v, v, v, 255], (y * nx + x) * 4);
    }
    x2.putImageData(img, 0, 0); R = { h, nx, ny, s: w / (nx - 1), depth, base }; $("rout").hidden = false;
    if (group) {
      const geo = new THREE.PlaneGeometry(w, (ny - 1) * R.s, nx - 1, ny - 1), p = geo.attributes.position;
      for (let j = 0; j < ny; j++) for (let i = 0; i < nx; i++) p.setZ(j * nx + i, h[(ny - 1 - j) * nx + i]);
      geo.computeVertexNormals(); group.clear(); group.rotation.set(-0.4, 0, 0);
      group.add(new THREE.Mesh(geo, new THREE.MeshStandardMaterial({ color: 0xb98550 }))); cam.position.z = Math.max(w, (ny - 1) * R.s) * 1.8; ren.render(scene, cam);
    }
  });
  const need = () => { if (!R) throw Error("Generate a relief first"); return R; };
  $("rpng").onclick = () => $("rmap").toBlob(b => save(b, "depth-map.png"));
  $("rstl").onclick = run(async () => { const m = need(); save(reliefSTL(m.h, m.nx, m.ny, m.s, m.base), "relief.stl"); });
  $("rnc").onclick = run(async () => {
    const m = need(), o = { ...vals(C), tool: +$("rt").value, stepover: 0, controller: $("controller").value };
    o.stepover = o.tool * 0.15;
    if (!(o.tool >= 0.5 && o.tool <= 12 && o.passdepth > 0 && o.feed > 0)) throw Error("Check tool, pass depth and feed");
    if (m.nx * m.s > o.travel_x + m.s || (m.ny - 1) * m.s > o.travel_y) throw Error("Relief is larger than machine travel");
    save(reliefGcode(m.h, m.nx, m.ny, m.s, m.depth, o), "relief-" + o.controller + (o.controller == "linuxcnc" ? ".ngc" : ".nc"));
  });
} else module.exports = { reliefSTL, reliefGcode };
