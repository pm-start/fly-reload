// Dedicated v9 unlock/save/authentic-Fly MCP runner. Game input uses queued
// buttons; native FlagSet/FlagClear run inside the game, never in a save file.
import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
import fs from 'node:fs';
import path from 'node:path';
import {createHash} from 'node:crypto';
const port=process.env.FLY_MGBA_PORT||'8790';
const root='C:/Users/liru55/Documents/agents/fly-reloaded';
const romPath=path.join(root,'roms',`mcp-${port}`,'fly-reloaded-test.gba');
const screenRoot=path.join(root,'screenshots',`mcp-${port}`);
const logRoot=path.join(root,'logs',`mcp-${port}`);
const tmpRoot=path.join(process.env.TMP||process.env.TEMP,`fly-reloaded-mcp-${port}`);
fs.mkdirSync(screenRoot,{recursive:true});fs.mkdirSync(logRoot,{recursive:true});
const client=new Client({name:'fly-v9-unlock-verification',version:'1.0.0'});
const transport=new StdioClientTransport({command:process.execPath,
  args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],
  env:{...process.env,MGBA_PORT:port},stderr:'pipe'});
const log=[];
async function call(name,args={}) {
  if(name==='mgba_advance_frames')throw Error('Never invoke recursive frame advance.');
  if(name.startsWith('mgba_write')) {
    const count=args.bytes?.length||(name==='mgba_write32'?4:name==='mgba_write16'?2:1);
    const end=args.address+count;
    if(!((args.address>=0x0203ff00&&end<=0x0203ff2c)||(args.address===0x03003134&&count===4)))
      throw Error('Only the native-call debug stub and main callback may be written.');
  }
  const result=await client.callTool({name,arguments:args});
  log.push({time:new Date().toISOString(),name,args,result});
  if(result.isError)throw Error(JSON.stringify(result));
  return result.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');
}
async function read(address,width=32) {
  const text=await call(`mgba_read${width}`,{address});
  const match=text.match(/:\s*(\d+)/);if(!match)throw Error(text);return Number(match[1]);
}
async function bytes(address,length) {
  const text=await call('mgba_read_range',{address,length});
  return text.split('\n').slice(1).join(' ').trim().split(/\s+/).map(x=>parseInt(x,16));
}
async function frame(){return Number((await call('mgba_get_info')).match(/Frame:\s*(\d+)/)[1]);}
async function waitFrames(count) {
  const first=await frame(),deadline=Date.now()+45000;
  while(await frame()<first+count) {
    if(Date.now()>deadline)throw Error('Frame counter stopped');
    await new Promise(resolve=>setTimeout(resolve,100));
  }
}
async function snapshot(label,expect={}) {
  if(!/^[a-z0-9_-]+$/i.test(label))throw Error('Invalid snapshot label');
  const save=await read(0x03005048),save2=await read(0x0300504c);
  const state={label,frame:await frame(),save,save2,callback:await read(0x03003134),flight:await read(0x0203fffc)};
  if(save>=0x02000000&&save+0x3d68<=0x02040000) {
    const flags=await read(save+0xfff,8),location=await read(save+4);
    state.freeFlightUnlocked=!!(flags&0x40);state.animationEnabled=!(flags&0x80);
    state.flagsByte=flags;state.map={group:location&255,num:(location>>>8)&255};
    state.xy=await read(save);
  }
  if(save2>=0x02000000&&save2<0x02040000)state.playerName=await bytes(save2,8);
  await call('mgba_screenshot',{path:path.join(screenRoot,`${label}.png`)});
  log.push({snapshot:state});console.log(JSON.stringify(state));
  if(expect.unlock!==undefined&&state.freeFlightUnlocked!==expect.unlock)throw Error('Unlock assertion failed');
  if(expect.animation!==undefined&&state.animationEnabled!==expect.animation)throw Error('Animation assertion failed');
  if(expect.field&&state.callback!==0x08055e75)throw Error('Expected ordinary field callback');
  if(expect.idle&&state.flight!==0)throw Error('Flight state still active');
  if(expect.map&&(state.map.group!==expect.map[0]||state.map.num!==expect.map[1]))throw Error('Destination map assertion failed');
}
async function nativeFlag(flag,enabled) {
  if(flag!==0x8fe&&flag!==0x8ff)throw Error('Only the reserved test option flags may be changed.');
  const callback=await read(0x03003134);
  if(callback!==0x08055e75)throw Error('Close game menus and return to ordinary field before native flag call.');
  if(await read(0x0203fffc)!==0)throw Error('Flight state is active.');
  const entry=enabled?0x0806de75:0x0806de9d;
  const stub=Buffer.alloc(44);
  [0xb500,0x4806,0x4906,0x6008,0x4807,0x4b06,0xf000,0xf804,0xbc01,0x4700,0x46c0,0x46c0,0x4718,0x46c0].forEach((word,i)=>stub.writeUInt16LE(word,i*2));
  stub.writeUInt32LE(callback,28);stub.writeUInt32LE(0x03003134,32);
  stub.writeUInt32LE(entry,36);stub.writeUInt32LE(flag,40);
  await call('mgba_write_range',{address:0x0203ff00,bytes:[...stub]});
  await call('mgba_write32',{address:0x03003134,value:0x0203ff01});
  await waitFrames(30);
  if(await read(0x03003134)!==callback)throw Error('Native flag call did not restore callback.');
}
try {
  await client.connect(transport);
  if(!(await call('mgba_get_info')).includes('BPRJ'))throw Error('Wrong game code');
  const rom=fs.readFileSync(romPath),sha256=createHash('sha256').update(rom).digest('hex');
  if(process.env.FLY_ROM_SHA256&&sha256!==process.env.FLY_ROM_SHA256.toLowerCase())throw Error('Wrong test ROM file hash');
  const profile=JSON.parse(fs.readFileSync(new URL('../src/final_profile.json',import.meta.url),'utf8'));
  for(const offset of [...new Set(profile.hooks.map(x=>Number(x.offset)))].filter(x=>!(x&3)))
    if(await read(0x08000000+offset)!==rom.readUInt32LE(offset))throw Error('MCP ROM hook mismatch '+offset.toString(16));
  console.log(JSON.stringify({port,romPath,sha256,identityVerified:true}));
  const mode=process.argv[2];
  const steps=mode==='calls'?JSON.parse(fs.readFileSync(process.argv[3],'utf8')):JSON.parse(process.argv[3]||'[]');
  for(const step of steps) {
    if(step.frames){await waitFrames(step.frames);continue;}
    if(step.wait){await new Promise(resolve=>setTimeout(resolve,step.wait));continue;}
    if(step.snapshot){await snapshot(step.snapshot,step.expect||{});continue;}
    if(step.nativeFlag){await nativeFlag(Number(step.nativeFlag),!!step.enabled);continue;}
    if(step.button||step.buttons) {
      await call('mgba_press_buttons',{buttons:step.buttons||[step.button],frames:step.hold||8,release_frames:step.release||8});
      await waitFrames(step.settle||90);continue;
    }
    if(step.state){await call('mgba_save_state',{path:path.join(tmpRoot,step.state)});continue;}
    const result=await call(step.name,step.args||{});console.log(JSON.stringify({name:step.name,result}));
  }
} finally {
  fs.appendFileSync(path.join(logRoot,'unlock-verification.jsonl'),log.map(x=>JSON.stringify(x)).join('\n')+'\n');
  await client.close();
}
