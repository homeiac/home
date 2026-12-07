/* Pure geometry and sample selection, shared by the player and Node tests. */
(function (root) {
  'use strict';
  function mapper(g, width, height) {
    const pair = a => Array.isArray(a) && a.length === 2 && a.every(v => Number.isFinite(v) && v > 0);
    if (!g || !pair(g.output) || !pair(g.source) || !Number.isFinite(g.rotation)) return null;
    if (g.rotation_convention !== 'counterclockwise display degrees') return null;
    if (g.sample_aspect_ratio && !['1:1', '1/1'].includes(g.sample_aspect_ratio)) return null;
    const rotation = ((g.rotation % 360) + 360) % 360;
    if (![0, 90, 180, 270].includes(rotation)) return null;
    const [sw, sh] = g.source, [ow, oh] = g.output;
    const full = rotation % 180 ? [sh, sw] : [sw, sh];
    const matches = a => pair(a) && width === a[0] && height === a[1];
    // A browser may apply the encoded crop; accept only an exact known extent.
    if (!matches(full)) {
      if (!matches(g.oriented_extent)) return null;
      return ([x, y]) => [x * width / ow, y * height / oh];
    }
    const m = g.output_to_source;
    if (!Array.isArray(m) || m.length !== 3 || !m.every(r => Array.isArray(r) && r.length === 3 && r.every(Number.isFinite))) return null;
    return ([x, y]) => {
      const z = m[2][0] * x + m[2][1] * y + m[2][2];
      const sx = (m[0][0] * x + m[0][1] * y + m[0][2]) / z;
      const sy = (m[1][0] * x + m[1][1] * y + m[1][2]) / z;
      if (rotation === 90) return [sy, sw - sx];
      if (rotation === 180) return [sw - sx, sh - sy];
      if (rotation === 270) return [sh - sy, sx];
      return [sx, sy];
    };
  }
  function sampleAt(frames, time, maxAge) {
    let index = -1;
    // Browser media timestamps can round the saved rational time by <1 ms.
    for (let i = 0; i < frames.length && frames[i].time <= time + 0.001; i++) index = i;
    if (index < 0) return null;
    const age = Math.max(0, time - frames[index].time);
    return age <= maxAge ? {frame: frames[index], index, age} : null;
  }
  root.OverlayGeometry = {mapper, sampleAt};
  if (typeof module !== 'undefined') module.exports = root.OverlayGeometry;
})(globalThis);
