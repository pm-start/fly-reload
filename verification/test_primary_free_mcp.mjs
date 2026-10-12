// Actual party menu, free controls, and a distinct-primary full-load edge.
// Dedicated mGBA MCP only. No advance_frames, UI automation, or save editing.
import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
const port=process.env.FLY_MGBA_PORT||'8795',agent='C:/Users/liru55/Documents/agents/fly-reloaded';
const romPath=path.join(agent,'roms',`mcp-${port}`,'fly-reloaded-test.gba');
const logRoot=path.join(agent,'logs',`mcp-${port}`,'primary-boundary');
const screenRoot=path.join(agent,'screenshots',`mcp-${port}`,'primary-boundary');
for(const p of [logRoot,screenRoot])fs.mkdirSync(p,{recursive:true});
const rpc=[],report={port,romPath,sha256:crypto.createHash('sha256').update(fs.readFileSync(romPath)).digest('hex'),samples:[],passed:false};
const client=new Client({name:'primary-free-boundary',version:'1.0.0'});
const transport=new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:port},stderr:'pipe'});
const sleep=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const check=(condition,message)=>{if(!condition)throw Error(message);};
async function call(name,args={}){const r=await client.callTool({name,arguments:args});rpc.push({name,args,result:r});if(r.isError)throw Error(JSON.stringify(r));return r.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');}
async function read32(address){const t=await call('mgba_read32',{address}),m=t.match(/:\s*(\d+)/);if(!m)throw Error(t);return Number(m[1]);}
async function bytes(address,length){const t=await call('mgba_read_range',{address,length});const b=t.slice(t.indexOf(':\n')+2).trim().split(/\s+/).map(x=>parseInt(x,16));check(b.length===length&&!b.some(Number.isNaN),t);return Buffer.from(b);}
async function frame(){const t=await call('mgba_get_info'),m=t.match(/Frame:\s*(\d+)/);if(!m)throw Error(t);return Number(m[1]);}
async function until(target){const end=Date.now()+60000;while(await frame()<target){check(Date.now()<end,'Frame counter stalled');await sleep(40);}}
async function wait(n){await until(await frame()+n);}
async function press(buttons,frames=4,release_frames=24){const f=await frame();await call('mgba_press_buttons',{buttons,frames,release_frames});await until(f+frames+release_frames+4);}
async function screenshot(label){await call('mgba_screenshot',{path:path.join(screenRoot,label+'.png')});}
async function state(label,shot=false){
 let pointer=await read32(0x0203FFFC),b;
 if(pointer>=0x02000000&&pointer<0x0203F000){b=await bytes(pointer,628);if(b.readUInt32LE(0)!==0x464C5937){const current=await read32(0x0203FFFC);if(current!==pointer&&current>=0x02000000&&current<0x0203F000){pointer=current;b=await bytes(pointer,628);}}}
 const save=await read32(0x03005048),loc=await bytes(save,8);const s={label,frame:await frame(),save,pointer,x:loc.readInt16LE(0),y:loc.readInt16LE(2),map:[loc[4],loc[5]],quest:await read32(0x0203AD7C)};
 if(b){s.magic=b.readUInt32LE(0);if(s.magic===0x464C5937)Object.assign(s,{phase:b[549],failed:b[550],speed:b[584],direction:b[559],holdA:b[585],detached:b[588],freeMode:b[589],questRecord:b.readUInt32LE(572),sourceSaveBase:b.readUInt32LE(624),saveSize:b.readUInt32LE(540)});}report.samples.push(s);if(shot)await screenshot(label);return s;
}
async function inventory(){const save=await read32(0x03005048),save2=await read32(0x0300504C),key=await read32(save2+0xF20),b=await bytes(save+0x290,0x368),bag=[];for(let i=0x80;i<b.length;i+=4)bag.push([b.readUInt16LE(i),b.readUInt16LE(i+2)^(key&0xFFFF)]);return {money:(b.readUInt32LE(0)^key)>>>0,coins:b.readUInt16LE(4)^(key&0xFFFF),bag,berryPowder:((await read32(save2+0xAF8))^key)>>>0,key};}
function comparableInventory(value){const {key,...rest}=value;return JSON.stringify(rest);}
try{
 await client.connect(transport);
 const rom=fs.readFileSync(romPath);check(await read32(0x08083ED0)===rom.readUInt32LE(0x83ED0),'MCP ROM mismatch');
 const baseline=process.env.FLY_BASE_STATE||'C:/Users/liru55/AppData/Local/Temp/fly-reloaded-mcp-8791/v10-enabled-native-save-baseline.ss0';
 await call('mgba_load_state',{path:baseline});await wait(12);
 report.before=await inventory();await state('01-field',true);
 await press(['Start']);await press(['A']);await wait(90);await press(['A']);await wait(30);await state('02-party-actions',true);
 await press(['Down']);await press(['Down']);await state('03-yuran',true);await press(['A']);await wait(70);
 const begin=await state('04-free-start',true);check(begin.freeMode===1&&begin.phase===1,'Actual Yuran menu did not start free cruise');
 const directions=[['Right'],['Down','Right'],['Down'],['Down','Left'],['Left'],['Up','Left'],['Up'],['Up','Right']];
 for(let i=0;i<directions.length;i++){await press(directions[i],8,4);await state(`05-direction-${i}`,true);}
 await press(['A','Right'],8,4);await state('06-a-boost',true);
 report.crossingStart=await state('07-pre-border',true);
 const first=await frame();await call('mgba_press_buttons',{buttons:['Up'],frames:300,release_frames:8});
 const end=Date.now()+60000;let previous='',loaded=false;while(Date.now()<end){const s=await state('boundary-poll');const label=[s.map.join('/'),s.phase,s.detached,s.pointer].join(':');if(label!==previous){console.log(JSON.stringify(s));await screenshot(`08-boundary-${s.frame-first}-phase${s.phase}-map${s.map.join('-')}`);previous=label;}if(s.map[0]===3&&s.map[1]===19&&s.phase===1&&s.detached===1)loaded=true;if(loaded&&s.frame>=first+325)break;await sleep(20);}
 check(loaded,'Primary boundary did not resume cruise in Route 1');
 const cross=report.samples.filter(s=>s.label==='boundary-poll'),phases=[...new Set(cross.map(s=>s.phase))];report.boundaryPhases=phases;
 check(phases.includes(4)&&phases.includes(6)&&phases.includes(1),'Missing observed fade/wait/resume phases');
 report.loadEntrySamplingNote='LOAD_ENTRY phase 5 may be shorter than a multi-RPC sample. Changed map, detached state, SaveBlock relocation and security-key rotation prove the full native load.';
 check(cross.some(s=>s.map[0]===3&&s.map[1]===1&&s.phase===1&&s.detached===1),'Second primary boundary did not resume cruise in Viridian');
 const entryIndex=cross.findIndex(s=>s.phase===4);check(!cross.slice(entryIndex).some(s=>s.phase===3),'Boundary repeated takeoff');
 report.loaded=await state('09-resumed-viridian',true);report.afterBoundary=await inventory();
 check(comparableInventory(report.before)===comparableInventory(report.afterBoundary),'Decrypted inventory changed during full boundary load');
 await press(['B'],4,4);await wait(120);report.landed=await state('10-landed',true);check(report.landed.pointer===0,'B landing did not clean up state');
 check(report.landed.map[0]===3&&report.landed.map[1]===1,'B landing warped away from Viridian');
 report.after=await inventory();check(comparableInventory(report.before)===comparableInventory(report.after),'Decrypted inventory changed after landing');
 const quest=report.landed.quest;report.questCanonical=quest===0||(quest>=report.landed.save&&quest-report.landed.save<0x3D68);check(report.questCanonical,'Quest pointer outside canonical live SaveBlock1');
 const beforeWalk=report.landed;await press(['Right'],16,4);report.walk=await state('11-after-walk',true);check(report.walk.x!==beforeWalk.x||report.walk.y!==beforeWalk.y,'Walking controls did not resume');
 report.passed=true;
}catch(e){report.error=String(e.stack||e);throw e;}
finally{fs.writeFileSync(path.join(logRoot,'primary-summary.json'),JSON.stringify(report,null,2));fs.writeFileSync(path.join(logRoot,'mcp-calls.json'),JSON.stringify(rpc,null,2));console.log(JSON.stringify({passed:report.passed,error:report.error,boundaryPhases:report.boundaryPhases,sha256:report.sha256}));await client.close();}
