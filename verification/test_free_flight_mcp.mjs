// Actual party-menu entry + free controls through the dedicated mGBA MCP.
// Runtime reads/input only; load a normally-created fixture state, never edit saves.
import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
const port=process.env.FLY_MGBA_PORT||'8781';
const agentRoot='C:/Users/liru55/Documents/agents/fly-reloaded';
const caseName=process.env.FLY_CASE||'free-menu';
if(!/^[a-zA-Z0-9_-]+$/.test(caseName))throw Error('Invalid case directory');
const romPath=path.join(agentRoot,'roms',`mcp-${port}`,'fly-reloaded-test.gba');
const logRoot=path.join(agentRoot,'logs',`mcp-${port}`,caseName);
const screenRoot=path.join(agentRoot,'screenshots',`mcp-${port}`,caseName);
fs.mkdirSync(logRoot,{recursive:true});fs.mkdirSync(screenRoot,{recursive:true});
const rpc=[],report={port,romPath,sha256:crypto.createHash('sha256').update(fs.readFileSync(romPath)).digest('hex'),samples:[]};
const client=new Client({name:'fly-free-menu-verification',version:'1.0.0'});
const transport=new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:port},stderr:'pipe'});
async function call(name,args={}){const r=await client.callTool({name,arguments:args});rpc.push({name,args,result:r});if(r.isError)throw Error(JSON.stringify(r));return r.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');}
async function read32(address){const t=await call('mgba_read32',{address});const m=t.match(/:\s*(\d+)/);if(!m)throw Error(t);return Number(m[1]);}
async function bytes(address,length){const t=await call('mgba_read_range',{address,length});const b=t.slice(t.indexOf(':\n')+2).trim().split(/\s+/).map(x=>parseInt(x,16));if(b.length!==length||b.some(Number.isNaN))throw Error(t);return Buffer.from(b);}
async function frame(){const t=await call('mgba_get_info');const m=t.match(/Frame:\s*(\d+)/);if(!m)throw Error(t);return Number(m[1]);}
async function until(target){const deadline=Date.now()+60000;while(await frame()<target){if(Date.now()>deadline)throw Error('mGBA frame timeout');await new Promise(r=>setTimeout(r,100));}}
async function wait(n){await until(await frame()+n);}
async function press(buttons,frames=4,release_frames=24){const f=await frame();await call('mgba_press_buttons',{buttons,frames,release_frames});await until(f+frames+release_frames+4);}
async function sample(label){const save=await read32(0x03005048),loc=await bytes(save,8),pointer=await read32(0x0203fffc);const s={label,frame:await frame(),pointer,x:loc.readInt16LE(0),y:loc.readInt16LE(2),group:loc[4],map:loc[5]};if(pointer>=0x02000000&&pointer<0x02040000){const b=await bytes(pointer,624);s.magic=b.readUInt32LE(0);if(s.magic===0x464c5937){Object.assign(s,{phase:b[549],speed:b[584],freeMode:b[589],direction:b[559],holdA:b[585]});}}report.samples.push(s);await call('mgba_screenshot',{path:path.join(screenRoot,`${label}.png`)});return s;}
function check(ok,message){if(!ok)throw Error(message);}
try{
 await client.connect(transport);
 const rom=fs.readFileSync(romPath);
 check(await read32(0x08083ed0)===rom.readUInt32LE(0x83ed0),'Wrong ROM instance');
 const baseline=process.env.FLY_BASE_STATE||path.join(process.env.TMP||process.env.TEMP,'fly-reloaded-mcp-8770','debug-baseline.ss0');
 await call('mgba_load_state',{path:baseline});await wait(12);
 if(process.env.FLY_GENDER!==undefined){const save2=await read32(0x0300504c);await call('mgba_write8',{address:save2+8,value:Number(process.env.FLY_GENDER)});report.gender=Number(process.env.FLY_GENDER);}
 await sample('01-field');
 await press(['Start']);await press(['A']);await wait(90);await press(['A']);await wait(30);
 await sample('02-party-actions');
 if(process.env.FLY_MENU_ONLY!=='1'){
  for(let i=0;i<Number(process.env.FLY_FREE_MENU_DOWN||2);i++)await press(['Down']);
  await sample('03-yuran-selected');await press(['A']);await wait(70);
  const begin=await sample('04-free-start');check(begin.freeMode===1&&begin.phase===1,'Menu did not start free cruise');
  await press(['Right'],12,4);const normal=await sample('05-right');
  check(normal.group===begin.group&&normal.map===begin.map&&normal.x>begin.x,'Right input did not move');
  const boostedFrame=await frame();await call('mgba_press_buttons',{buttons:['A','Up'],frames:48,release_frames:4});await until(boostedFrame+12);
  const boost=await sample('06-boost');check(boost.freeMode===1&&boost.speed===8,'A boost was not applied');await until(boostedFrame+58);
  await press(['Left','Down'],8,4);await sample('07-diagonal');
  await press(['B']);await wait(180);
  const landing=await sample('08-landed');check(landing.pointer===0,'B did not safely finish landing');
  const before=landing;await press(['Right'],16,4);const walk=await sample('09-walk');
  check(walk.x!==before.x||walk.y!==before.y,'Controls did not resume after landing');
  report.passed=true;
 }
}catch(e){report.passed=false;report.error=String(e.stack||e);throw e;}
finally{fs.writeFileSync(path.join(logRoot,'free-summary.json'),JSON.stringify(report,null,2));fs.writeFileSync(path.join(logRoot,'mcp-calls.json'),JSON.stringify(rpc,null,2));console.log(JSON.stringify(report));await client.close();}
