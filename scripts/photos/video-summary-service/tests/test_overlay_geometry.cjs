'use strict';
const assert = require('node:assert/strict');
const {mapper,sampleAt} = require('../video_summary_service/highlight_assets/overlay-geometry.js');
const g = {output:[720,960],source:[1440,1080],rotation:-90,
  rotation_convention:'counterclockwise display degrees',oriented_extent:[980,1308],
  output_to_source:[[0,1.3625,66],[-980/720,0,1030],[0,0,1]]};
const close = (a,b) => a.forEach((n,i)=>assert.ok(Math.abs(n-b[i])<1e-8,`${a} != ${b}`));
close(mapper(g,1080,1440)([0,0]),[50,66]);
close(mapper(g,1080,1440)([720,960]),[1030,1374]);
close(mapper(g,980,1308)([720,960]),[980,1308]);
assert.equal(mapper(g,720,960),null); // An arbitrary browser extent is not enough.
assert.equal(mapper({...g,rotation_convention:'unknown'},1080,1440),null);
assert.equal(mapper({...g,sample_aspect_ratio:'4:3'},1080,1440),null);
assert.equal(mapper({...g,output_to_source:[]},1080,1440),null);
const identity = {...g,output:[100,200],source:[100,200],output_to_source:[[1,0,0],[0,1,0],[0,0,1]]};
close(mapper({...identity,rotation:0},100,200)([10,20]),[10,20]);
close(mapper({...identity,rotation:90},200,100)([10,20]),[20,90]);
close(mapper({...identity,rotation:180},100,200)([10,20]),[90,180]);
close(mapper({...identity,rotation:270},200,100)([10,20]),[180,10]);
const frames=[{time:1,sample:'a'},{time:2,sample:'b'}];
assert.equal(sampleAt(frames,0,.5),null); // Never use a future sample.
assert.equal(sampleAt(frames,1.6,.5),null); // Hide gaps, including named faces.
assert.equal(sampleAt(frames,2.5,.5).frame.sample,'b');
assert.equal(sampleAt(frames,1.2,.5).frame.sample,'a'); // Backward seek resets sample.
assert.equal(sampleAt(frames,1.9999,.5).frame.sample,'b'); // Media clock rounding.
assert.equal(sampleAt(frames,1.99,.5),null); // No meaningful lookahead.
console.log('Overlay geometry and timestamp tests passed');
