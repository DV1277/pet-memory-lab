/* Original grid-drawn pixel art. All world coordinates are integer pixels. */
(function(){
  'use strict';
  const canvas=document.getElementById('pet-canvas'),ctx=canvas.getContext('2d');
  ctx.imageSmoothingEnabled=false;
  const colors={ink:'#332e39',outline:'#463a38',wall:'#abc29b',wallLight:'#b7cda7',wallShade:'#9fb78d',wood:'#bb946c',woodDark:'#8c7256',woodLight:'#cda77d',cream:'#f6e6be',fur:'#d79b5a',furLight:'#ecc180',furShade:'#b87b48',pink:'#d88779',sage:'#5e8a69'};
  let state='idle',frame=0,reduce=window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const rect=(x,y,w,h,c)=>{ctx.fillStyle=c;ctx.fillRect(x,y,w,h)};
  function cloud(x,y){rect(x+3,y,16,3,'#e9ead6');rect(x,y+3,24,4,'#e9ead6');rect(x+5,y+7,14,2,'#d2dec8')}
  function plant(x,y){rect(x+9,y+9,3,24,'#55754b');rect(x+2,y+13,8,4,'#527848');rect(x,y+9,5,6,'#638b50');rect(x+11,y+7,9,5,'#648a50');rect(x+16,y+2,5,7,'#729857');rect(x+5,y,6,8,'#638b50');rect(x+6,y+7,6,7,'#527848');rect(x+2,y+27,19,4,'#794e40');rect(x+4,y+31,15,14,'#be7f5d');rect(x+6,y+43,11,3,'#845844');rect(x+5,y+32,3,9,'#d6976b')}
  function room(){
    rect(0,0,320,190,colors.wall);rect(0,0,320,4,colors.wallShade);
    // Quiet vertical wallpaper seams, not an overlay on the whole screen.
    for(let x=18;x<320;x+=47){rect(x,4,1,117,'#a4bc95');rect(x+1,4,1,117,'#afc6a0')}
    rect(0,121,320,6,'#718c65');rect(0,127,320,4,'#536d50');
    rect(0,131,320,59,colors.wood);for(let y=143;y<190;y+=16){rect(0,y,320,1,colors.woodDark);rect(0,y+1,320,1,colors.woodLight)}
    for(let y=132;y<190;y+=16){for(let x=(y%32?30:92);x<320;x+=95)rect(x,y,1,11,'#a17c59')}
    rect(14,178,30,1,'#b18a62');rect(274,152,22,1,'#b18a62');
    // Window, square joinery and light blue sky.
    rect(31,19,75,76,'#776e55');rect(34,17,69,76,'#ede0b9');rect(39,22,59,64,'#89bac0');
    rect(40,23,57,13,'#83b0bb');cloud(47,35);cloud(75,55);
    rect(39,74,59,12,'#7da272');rect(39,80,59,6,'#698e67');
    rect(66,22,5,64,'#ede0b9');rect(39,53,59,5,'#ede0b9');rect(32,89,73,5,'#efe1b9');rect(29,94,79,4,'#8c7457');
    // Curtains have stepped hems.
    rect(26,14,85,3,'#675648');rect(28,18,9,53,'#e6c991');rect(28,18,3,56,'#c8a66f');rect(100,18,8,53,'#e6c991');rect(106,18,3,56,'#c8a66f');
    // A little shelf and framed keepsake.
    rect(218,35,62,4,'#715d49');rect(221,39,3,5,'#8e7659');rect(274,39,3,5,'#8e7659');
    rect(223,13,19,22,'#695346');rect(225,15,15,17,'#f3e4bf');rect(230,19,5,5,'#bf8262');rect(228,24,9,5,'#85a16d');
    rect(247,22,5,13,'#68795e');rect(248,24,3,1,'#d4d4aa');rect(253,19,5,16,'#c18362');rect(254,22,3,1,'#ead1a7');rect(259,23,4,12,'#d3b46d');
    rect(268,30,8,5,'#847386');rect(269,25,6,5,'#bc9ca2');rect(270,23,4,3,'#d6b9b3');
    // Plant and stool on the floor.
    rect(258,123,29,4,'#795c48');rect(261,127,4,19,'#765e48');rect(281,127,4,19,'#765e48');plant(261,78);
    // A tiny wall hook with a scarf.
    rect(135,29,6,4,'#80674e');rect(137,33,2,8,'#81664f');rect(133,39,10,6,'#d0a16b');rect(132,45,5,10,'#c78a60');rect(139,45,5,15,'#dfb27a');
    // Rug, woven edge and contact shadow.
    rect(91,154,141,25,'#547b6b');rect(97,150,128,33,'#547b6b');rect(102,153,118,27,'#729482');rect(108,157,106,19,'#829e87');
    for(let x=100;x<228;x+=8){rect(x,148,3,3,'#ded1aa');rect(x,182,3,3,'#ded1aa')}
    rect(123,174,76,3,'#5a7966');rect(132,177,59,2,'#64836e');
    // Bowl is decorative; no fake hunger mechanic.
    rect(38,155,29,4,'#50434a');rect(40,159,25,9,'#ba7860');rect(43,168,19,3,'#805c50');rect(42,156,21,2,'#e6cda5');rect(47,160,3,3,'#e7b991');
  }
  function cat(){
    const x=132,y=77,scale=2;
    const r=(a,b,w,h,c)=>rect(x+a*scale,y+b*scale,w*scale,h*scale,c);
    // The tail curls around the seated silhouette.
    r(26,28,8,4,colors.outline);r(31,20,5,11,colors.outline);r(29,18,6,5,colors.outline);r(29,20,4,3,colors.fur);r(32,23,2,7,colors.fur);r(26,30,7,3,colors.furShade);
    r(7,28,20,18,colors.outline);r(5,35,24,11,colors.outline);r(8,29,17,16,colors.fur);r(6,36,22,8,colors.fur);r(12,31,9,13,colors.cream);
    r(5,43,10,4,colors.outline);r(20,43,10,4,colors.outline);r(6,43,8,3,colors.cream);r(21,43,8,3,colors.cream);r(10,44,1,2,colors.furShade);r(24,44,1,2,colors.furShade);
    // Flat ears with stair-step silhouette and pink interiors.
    r(3,2,5,16,colors.outline);r(8,6,3,10,colors.outline);r(25,2,5,16,colors.outline);r(22,6,3,10,colors.outline);
    r(5,5,3,10,colors.fur);r(7,8,3,7,colors.fur);r(25,5,3,10,colors.fur);r(23,8,3,7,colors.fur);
    r(6,8,2,6,colors.pink);r(25,8,2,6,colors.pink);
    r(7,11,20,3,colors.outline);r(3,14,27,17,colors.outline);r(1,18,31,10,colors.outline);r(5,28,23,6,colors.outline);
    r(7,13,19,3,colors.furLight);r(4,16,25,12,colors.furLight);r(3,19,27,7,colors.fur);r(6,27,21,5,colors.fur);r(8,31,17,1,colors.furShade);
    r(9,14,3,4,colors.furShade);r(15,13,3,5,colors.furShade);r(21,14,3,4,colors.furShade);
    r(10,25,13,6,colors.cream);r(8,26,17,3,colors.cream);
    const blink=!reduce&&state==='idle'&&frame%53>=50;
    if(state==='happy'){
      r(7,21,2,1,colors.ink);r(9,20,3,1,colors.ink);r(12,21,1,1,colors.ink);r(21,20,3,1,colors.ink);r(24,21,2,1,colors.ink);
    }else if(blink){r(7,23,6,1,colors.ink);r(20,23,6,1,colors.ink)}
    else{
      const ey=state==='unsure'?22:20;
      r(7,ey,6,6,colors.cream);r(20,20,6,6,colors.cream);r(9,ey,3,6,'#4d6950');r(21,20,3,6,'#4d6950');r(10,ey+1,2,4,colors.ink);r(21,21,2,4,colors.ink);r(10,ey+1,1,1,'#fff6de');r(21,21,1,1,'#fff6de');
      if(state==='thinking'){r(7,20,6,2,colors.furShade);r(20,20,6,2,colors.furShade)}
    }
    r(15,25,3,2,'#aa675d');r(16,27,1,2,colors.ink);
    if(state==='speaking'&&(reduce||frame%4<2)){r(14,28,5,3,colors.ink);r(15,30,3,1,colors.pink)}else{r(13,29,3,1,colors.ink);r(17,29,3,1,colors.ink)}
    r(3,26,4,1,'#72574e');r(0,29,6,1,'#72574e');r(26,26,5,1,'#72574e');r(27,29,6,1,'#72574e');
    // Tiny green collar with an amber tag.
    r(10,33,14,2,'#507968');r(15,35,4,3,'#dbb252');
    if(state==='happy'){heart(119,83);heart(206,105)}
    if(state==='thinking')for(let n=0;n<3;n++)rect(193+n*8,65,4,4,(reduce||frame%9===n*3)?'#f6e6be':'#718567');
    if(state==='unsure'){const q=['1110','0011','0110','0100','0000','0100'];q.forEach((line,j)=>[...line].forEach((v,i)=>{if(v==='1')rect(208+i*2,79+j*2,2,2,'#f6e6be')}))}
    if(state==='listening'){rect(115,112,2,12,'#4b6f58');rect(110,115,2,6,'#4b6f58');rect(205,112,2,12,'#4b6f58');rect(210,115,2,6,'#4b6f58')}
  }
  function heart(x,y){['0110110','1111111','1111111','0111110','0011100','0001000'].forEach((line,j)=>[...line].forEach((v,i)=>{if(v==='1')rect(x+i*2,y+j*2,2,2,'#bc6d60')}))}
  function draw(){room();cat()}
  window.PipScene={setState(next){state=next;canvas.setAttribute('aria-label',`Pip, a ginger pixel cat, ${next==='idle'?'resting in a cozy green room':next}`);draw()}};
  const media=window.matchMedia('(prefers-reduced-motion: reduce)');media.addEventListener('change',event=>{reduce=event.matches;draw()});
  const timer=window.setInterval(()=>{frame++;if(!document.hidden&&!reduce)draw()},140);
  window.addEventListener('pagehide',()=>window.clearInterval(timer));draw();
})();
