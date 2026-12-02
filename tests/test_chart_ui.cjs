const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const elements=new Map();
function el(id){if(!elements.has(id))elements.set(id,{addEventListener(){},style:{},hidden:true,value:'',textContent:'',replaceChildren(){},children:[]});return elements.get(id)}
const sandbox=vm.createContext({el,console,Math,Date,Number,Set,JSON,Array,Infinity});
vm.runInContext(fs.readFileSync(path.join(__dirname,'../fxii/static/research.js'),'utf8')+'\nthis.helpers={cursorAt,tooltipPosition,decisionWindow,decisionPoints,nearestDecision,pointerPoint};',sandbox);
const h=sandbox.helpers;
test('cursor snaps to candle but interpolates price, rejects axes and missing bars',()=>{
 const g={bars:[{t:1},{t:2},{t:3}],n:3,w:1100,h:320,lo:.66,hi:.67};
 const p=h.cursorAt({x:592.5,y:162.5},g);
 assert.equal(p.i,1);assert.ok(Math.abs(p.price-.665)<1e-9);assert.equal(p.bar.t,2);
 assert.equal(h.cursorAt({x:50,y:100},g),null);assert.equal(h.cursorAt({x:500,y:10},g),null);
 assert.equal(h.cursorAt({x:500,y:100},{...g,bars:[]}),null);
});
test('cursor tooltip flips near right and bottom edges and clamps',()=>{
 const p=h.tooltipPosition(290,190,300,200,110,50);
 assert.ok(p.left>=4&&p.left+110<=296);assert.ok(p.top>=4&&p.top+50<=196);
 const q=h.tooltipPosition(1,1,300,200,110,50);assert.equal(q.left,13);assert.equal(q.top,13);
});
test('decision windows use real elapsed time and exclude future',()=>{
 const d={as_of:200000,rows:[{at:1},{at:150000},{at:200001}]};
 const w=h.decisionWindow(d,1);assert.equal(w.rows.length,1);assert.equal(w.rows[0].at,150000);
});
test('decision points share real time axis and keep independent lanes',()=>{
 const rows=[{kind:'technical',signal:'BUY',at:0},{kind:'fundamental',signal:'BUY',at:0},{kind:'technical',signal:'CLOSE',at:75}];
 const g=h.decisionPoints(rows,0,100,1100,330);
 assert.equal(g.points[0].x,g.points[1].x);assert.notEqual(g.points[0].y,g.points[1].y);
 assert.equal(g.points[2].x,g.left+.75*(g.right-g.left));
 assert.equal(h.nearestDecision(g.points[2],g.points,1,1).row.signal,'CLOSE');
 assert.equal(h.nearestDecision({x:-100,y:-100},g.points,1,1),null);
});
