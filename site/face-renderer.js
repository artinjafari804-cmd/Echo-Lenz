/* Warp the original reference pixels around hand-marked facial landmarks. */
(() => {
  const sources = new Map();
  function source(person) {
    if (!sources.has(person)) {
      const img = new Image();
      img.src = '/assets/portrait-'+person+'-hd.jpg';
      sources.set(person, img.decode().then(() => {
        const canvas = document.createElement('canvas');
        canvas.width=img.naturalWidth;
        canvas.height=img.naturalHeight;
        const ctx = canvas.getContext('2d');
        ctx.drawImage(img,0,0);
        return ctx.getImageData(0, 0, canvas.width, canvas.height);
      }).catch(error => { sources.delete(person); throw error; }));
    }
    return sources.get(person);
  }

  window.echoDrawPortrait = async function(canvas, f) {
    const original = await source(f.gender);
    if (!canvas.isConnected) return;
    const {width:w,height:h,data:pixels} = original;
    canvas.width=w; canvas.height=h;
    const ctx=canvas.getContext('2d'), frame=ctx.createImageData(w,h);
    const man=f.gender==='man';
    const cx=.50, eyeY=man?.465:.35;
    const eyeGap=man?.12:.085, noseY=man?.62:.465, mouthY=man?.75:.55;
    const chin=man?.92:.66;
    const fields=[];
    function field(x,y,rx,ry,sx,sy,lift=0) {
      if(sx||sy||lift)fields.push({x,y,rx,ry,sx,sy,lift});
    }
    field(cx,(mouthY+chin)/2,.32,.17,f.face==='square'?.32:f.face==='round'?.20:0,f.face==='round'?-.14:0);
    for(const sign of [-1,1]) {
      const ex=cx+sign*eyeGap;
      field(ex,eyeY,.093,.045,0,f.eyes==='round'?.53:f.eyes==='narrow'?-.43:0);
      field(ex,eyeY-(man?.062:.049),.095,.039,0,f.brows==='bold'?.58:0,f.brows==='arched'?-.022:0);
      if(f.mouth==='smile') field(cx+sign*.079,mouthY,.059,.051,.10,0,-.023);
    }
    field(cx,noseY,.103,.083,f.nose==='wide'?.42:f.nose==='straight'?.12:0,f.nose==='straight'?.22:0);
    field(cx,mouthY,.136,.049,f.mouth==='full'?.14:0,f.mouth==='full'?.65:0);
    const tone={'#f3c4a4':[1,1,1],'#d99c79':[1.02,.91,.80],'#a96645':[.80,.65,.55],'#684337':[.58,.46,.41]}[f.skin];
    if(!fields.length&&f.skin==='#f3c4a4'){
      ctx.putImageData(original,0,0);
      return;
    }
    for(let y=0;y<h;y++) {
      if(y%64===0){
        await new Promise(resolve=>setTimeout(resolve,0));
        if(!canvas.isConnected)return;
      }
      for(let x=0;x<w;x++) {
      const nx=x/w, ny=y/h;
      let u=nx,v=ny;
      for(const t of fields) {
        const dx=nx-t.x,dy=ny-t.y;
        const d=(dx/t.rx)**2+(dy/t.ry)**2;
        if(d>=1) continue;
        const weight=(1-d)**2;
        u-=weight*dx*t.sx; v-=weight*(dy*t.sy+t.lift);
      }
      const px=Math.min(w-1,Math.max(0,u*w)),py=Math.min(h-1,Math.max(0,v*h));
      const ix=Math.floor(px),iy=Math.floor(py),fx=px-ix,fy=py-iy;
      const i=(iy*w+ix)*4,j=i+(ix<w-1?4:0),step=iy<h-1?w*4:0,out=(y*w+x)*4;
      const ellipse=((nx-cx)/(man?.32:.235))**2+((ny-(eyeY+chin)/2+.05)/(man?.39:.29))**2;
      const skin=Math.min(1,Math.max(0,(1-ellipse)*6))*Math.min(1,Math.max(0,(pixels[i]-pixels[i+2]-5)/28));
      for(let c=0;c<3;c++) {
        const top=pixels[i+c]*(1-fx)+pixels[j+c]*fx,bot=pixels[i+step+c]*(1-fx)+pixels[j+step+c]*fx;
        frame.data[out+c]=(top*(1-fy)+bot*fy)*(1+skin*(tone[c]-1));
      }
      frame.data[out+3]=255;
    }
    }
    ctx.putImageData(frame,0,0);
  };
})();
