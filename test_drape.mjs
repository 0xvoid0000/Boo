import assert from 'node:assert/strict';
import { THREE } from './vendor.js';
import { Drape } from './drape.js';

// The same sphere topology as the desktop ghost, including the wavy hem below the sphere.
const original = new THREE.SphereGeometry(2,40,40);
const attr = original.attributes.position;
for(let i=0;i<attr.count;i++){
  if(attr.getY(i)<-.2){
    const x=attr.getX(i), z=attr.getZ(i);
    attr.setY(i,-2+.35*Math.sin(5*x)+.25*Math.cos(4*z)+.15*Math.sin(3*(x+z)));
  }
}
const cloth = new Drape(THREE,original);
const focal = 110/Math.tan(75*Math.PI/360);
for(const [px,py] of [[0,-10],[12,0],[-18,1],[0,15]]){
  const pet = {mode:'held',vx:0,vy:0,px,py,hangX:-px,hangY:-py,heldFor:0};
  let fixed=0;
  let motion=0;
  for(let frame=0;frame<60;frame++){
    pet.vx = frame<20 ? 0 : frame<35 ? 1600 : -1600;
    pet.heldFor=(frame+1)/60;
    pet.hangX=-px+6*Math.sin(frame*.17);
    pet.hangY=-py+3+2*Math.cos(frame*.13);
    const mesh = cloth.update(1/60,pet,focal);
    assert.notEqual(mesh,original);
    const pos=mesh.attributes.position;
    assert.ok(pos.array.every(Number.isFinite));
    fixed=0;
    for(let vertex=0;vertex<cloth.map.length;vertex++){
      const i=cloth.map[vertex];
      const dx=pos.getX(vertex)-cloth.rest[i];
      const dy=pos.getY(vertex)-cloth.rest[i+1];
      if(cloth.free[i]===0){
        assert.ok(Math.hypot(dx,dy)<.001, "grabbed patch must stay on the cursor");
        fixed++;
      } else {
        motion=Math.max(motion,Math.hypot(dx,dy));
      }
    }
    assert.ok(fixed>0);
  }
  assert.ok(motion>.3 && motion<3);
  pet.mode='fall';
  assert.equal(cloth.update(1/60,pet,focal),cloth.geometry);
  for(let i=0;i<40;i++) cloth.update(1/60,pet,focal);
  assert.equal(cloth.update(1/60,pet,focal),original);
  assert.equal(cloth.face.length(),0);
}
console.log('Drape checks passed for four grip locations.');
