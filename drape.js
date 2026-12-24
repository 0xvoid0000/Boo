// Simulate the ghost's surface only during grabs and a short release.
// All distances below are in the original mesh's units (diameter 4).
export class Drape {
  constructor(THREE, original) {
    this.original = original;
    const {widthSegments: cols, heightSegments: rows} = original.parameters;
    const src = original.attributes.position;
    // The source has a single long strip from the dome to its wavy hem.
    // Insert rings there so the cloth can bend without changing the idle mesh.
    const extra = 8;
    const last = rows + extra;
    this.geometry = new THREE.SphereGeometry(2, cols, last);
    const attr = this.geometry.attributes.position;
    const rest = [], map = [], links = [];
    const point = (r,c) => map[r*(cols+1) + (c+cols)%cols];
    for (let r=0; r<=last; r++) {
      const v = r<=21 ? r : r<=22+extra ? 21+(r-21)/(extra+1) : r-extra;
      for (let c=0; c<=cols; c++) {
        if (c && (!r || r===last || c===cols)) {
          map.push(point(r,0)); // welded seam and poles
          continue;
        }
        const a = (Math.floor(v)*(cols+1)+c)*3;
        const b = (Math.ceil(v)*(cols+1)+c)*3;
        map.push(rest.length);
        for (let k=0; k<3; k++) {
          rest.push(src.array[a+k]+(src.array[b+k]-src.array[a+k])*(v%1));
        }
      }
    }
    const link = (a,b,stiffness) => {
      if (a===b) return;
      const length = Math.hypot(rest[a]-rest[b],rest[a+1]-rest[b+1],rest[a+2]-rest[b+2]);
      links.push(a,b,length,stiffness);
    };
    for (let r=0;r<=last;r++) {
      for (let c=0;c<cols;c++) {
        const a=point(r,c);
        link(a,point(r,c+1),.8);
        if (r) link(a,point(r-1,c),.82);
        if (r>1 && r<last) {
          link(a,point(r-1,c+1),.28);
          link(a,point(r-1,c-1),.28);
          link(a,point(r-2,c),.09);
        }
      }
    }
    this.map = new Uint16Array(map);
    this.links = new Float32Array(links);
    this.rest = new Float32Array(rest);
    this.xyz = this.rest.slice();
    this.prev = this.rest.slice();
    this.free = new Float32Array(rest.length);
    this.target = this.rest.slice();
    this.centreX = this.centreY = 0;
    this.fold = new Float32Array(rest.length);
    this.remainder = 0;
    this.held = false;
    this.fade = 0;
    this.face = new THREE.Vector3();
    this.faceIndex = point(16,10);
    this.velocity = new THREE.Vector2();
    attr.setUsage(THREE.DynamicDrawUsage);
  }

  pin(pet,focal) {
    const {rest,free,fold}=this;
    let closest=Infinity;
    // Measure distance to the actual click on the projected surface, including
    // an off-centre or low grab. Keep a rounded patch under the fingers.
    for(let i=0;i<rest.length;i+=3) {
      const scale=focal/(20-rest[i+2]);
      const x=rest[i]*scale-pet.px;
      const y=-rest[i+1]*scale-pet.py;
      const distance=Math.hypot(x,y);
      free[i]=distance;
      closest=Math.min(closest,distance);
      fold[i]=Math.sin(.82*x/(1+.035*Math.max(0,y)))*Math.exp(-distance/14);
    }
    const radius=Math.max(2.7,closest+.55);
    for(let i=0;i<rest.length;i+=3){
      const u=Math.min(1,Math.max(0,(free[i]-radius)/12));
      free[i]=u*u*(3-2*u);
    }
    this.xyz.set(rest);
    this.prev.set(rest);
    this.velocity.set(0,0);
    this.remainder=0;
  }

  support(pet,focal) {
    // Solve in the body's frame. The window follows the cursor, and only
    // the loose fabric gets the body's relative displacement. The grip is
    // fixed in screen space even as the body strains sideways.
    const {rest,free,fold,target}=this;
    this.centreX=this.held ? (pet.px+pet.hangX)*20/focal : 0;
    this.centreY=this.held ? -(pet.py+pet.hangY)*20/focal : 0;
    const load=Math.min(1,Math.hypot(this.centreX,this.centreY));
    for(let i=0;i<rest.length;i+=3) {
      const attached=1-free[i];
      const depth=1-rest[i+2]/20;
      target[i]=rest[i]-this.centreX*attached*depth;
      target[i+1]=rest[i+1]-this.centreY*attached*depth;
      target[i+2]=rest[i+2]+.29*load*fold[i]*free[i];
    }
  }

  solve(h,ax,ay) {
    const {rest,xyz:p,prev,links,free,held,target} = this;
    const damping = Math.exp(-(held ? 16 : 24)*h);
    for(let i=0;i<p.length;i+=3) {
      const w = held ? free[i] : 1;
      const hem = Math.max(0,Math.min(1,(.65-rest[i+1])/2.65));
      const spring = held ? 600-400*hem : 640;
      const inertia = w*(.12+.88*hem);
      for(let k=0;k<3;k++) {
        const j=i+k;
        const x=p[j];
        const force = k===0 ? ax : k===1 ? ay : 0;
        const gravity = held && k===1 ? -32*hem : 0;
        const acceleration = force*inertia + gravity + spring*(target[j]-x);
        p[j] = target[j] + (x-target[j] + (x-prev[j])*damping + acceleration*h*h)*w;
        prev[j]=x;
      }
    }
    // Structural, diagonal shear and longer bending constraints. Split the
    // correction between the free ends; the grabbed patch has zero inverse mass.
    for(let pass=0;pass<3;pass++) {
      for(let i=0;i<links.length;i+=4) {
        const a=links[i], b=links[i+1];
        const wa=held ? free[a] : 1, wb=held ? free[b] : 1;
        if(wa+wb===0) continue;
        const x=p[b]-p[a], y=p[b+1]-p[a+1], z=p[b+2]-p[a+2];
        const length=Math.sqrt(x*x+y*y+z*z);
        if(length<1e-6) continue;
        const amount=(1-links[i+2]/length)*links[i+3]/(wa+wb);
        p[a]+=x*amount*wa; p[a+1]+=y*amount*wa; p[a+2]+=z*amount*wa;
        p[b]-=x*amount*wb; p[b+1]-=y*amount*wb; p[b+2]-=z*amount*wb;
      }
    }
  }

  update(dt,pet,focal) {
    const held=pet.mode==='held';
    if(held && !this.held) {
      this.pin(pet,focal);
      dt = Math.max(dt,1/120);
    }
    this.held=held;
    this.fade=held ? .45 : Math.max(0,this.fade-dt);
    if(!this.fade) {
      this.face.set(0,0,0);
      return this.original;
    }
    // Respond to acceleration. Steady travel should not continuously pull
    // the head away from the mouse.
    this.support(pet,focal);
    const h=1/120;
    this.remainder = Math.min(.05,this.remainder+dt);
    const n=Math.floor(this.remainder/h);
    if(!n) return this.geometry;
    this.remainder -= n*h;
    dt=n*h;
    const vx=held ? pet.vx : 0, vy=held ? pet.vy : 0;
    const gain=1-Math.exp(-dt*32);
    const dx=(vx-this.velocity.x)*gain, dy=(vy-this.velocity.y)*gain;
    this.velocity.x+=dx;
    this.velocity.y+=dy;
    const scale=held ? Math.min(.014/dt,185/Math.max(1,Math.hypot(dx,dy))) : 0;
    for(let i=0;i<n;i++) this.solve(h,-dx*scale,dy*scale);
    const attr=this.geometry.attributes.position;
    const blend=Math.min(1,this.fade/.16);
    for(let i=0;i<this.map.length;i++){
      const j=this.map[i];
      const z=this.rest[j+2]+(this.xyz[j+2]-this.rest[j+2])*blend;
      const perspective=1-z/20;
      attr.setXYZ(i,
        this.rest[j]+(this.xyz[j]-this.rest[j])*blend+this.centreX*perspective,
        this.rest[j+1]+(this.xyz[j+1]-this.rest[j+1])*blend+this.centreY*perspective,
        z);
    }
    attr.needsUpdate=true;
    this.geometry.computeVertexNormals();
    const j=this.faceIndex;
    this.face.set(this.xyz[j]-this.rest[j],this.xyz[j+1]-this.rest[j+1],
      this.xyz[j+2]-this.rest[j+2]).multiplyScalar(blend);
    // The eyes ride the front panel, with a slight tilt under uneven tension.
    this.face.x+=this.centreX*.895;
    this.face.y+=this.centreY*.895;
    this.face.z=Math.max(-.06,this.face.z);
    return this.geometry;
  }
}

