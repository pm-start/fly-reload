// Actual mGBA MCP button verification. Never edits saves or invokes runFrame.
import { Client } from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import { StdioClientTransport } from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
import fs from 'node:fs';
import path from 'node:path';
const port = process.env.FLY_MGBA_PORT || '8769';
const root = 'C:/Users/liru55/Documents/agents/fly-reloaded';
const screens = path.join(root, 'screenshots', `mcp-${port}`);
const logs = path.join(root, 'logs', `mcp-${port}`);
fs.mkdirSync(screens, {recursive:true}); fs.mkdirSync(logs, {recursive:true});
const c = new Client({name:'fly-options-native-test', version:'1.0.0'});
const t = new StdioClientTransport({command:process.execPath,
  args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],
  env:{...process.env, MGBA_PORT:port}, stderr:'pipe'});
const log=[];
async function call(name, args={}) {
  if (name === 'mgba_advance_frames' || name.startsWith('mgba_write'))
    throw Error('Options verification uses buttons and read-only memory.');
  const result=await c.callTool({name, arguments:args});
  log.push({time:new Date().toISOString(), name, args, result});
  if(result.isError) throw Error(JSON.stringify(result));
  return result;
}
function textOf(result) {return result.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');}
async function read32(address) {
  const text=textOf(await call('mgba_read32',{address}));
  const match=text.match(/:\s*(\d+)/); if(!match)throw Error(text); return Number(match[1]);
}
async function frame() {
  const text=textOf(await call('mgba_get_info'));
  const match=text.match(/Frame:\s*(\d+)/); if(!match)throw Error(text); return Number(match[1]);
}
async function waitFrames(count) {
  const end=await frame()+count, deadline=Date.now()+15000;
  while(await frame()<end) {if(Date.now()>deadline)throw Error('Frame polling timed out'); await new Promise(r=>setTimeout(r,100));}
}
async function optionsSnapshot(label, expectations={}) {
  const pointer=await read32(0x0203956c), save=await read32(0x03005048);
  const result={label, optionsPointer:pointer, savePointer:save};
  if(pointer>=0x02000000 && pointer<0x02040000) {
    result.optionsBytes=textOf(await call('mgba_read_range',{address:pointer,length:20}));
    const bytes=result.optionsBytes.split('\n').slice(1).join(' ').trim().split(/\s+/).map(x=>parseInt(x,16));
    result.values=Array.from({length:6},(_,i)=>bytes[2*i]|(bytes[2*i+1]<<8));
    result.cursor=bytes[14]|(bytes[15]<<8);
  }
  result.flagByte=textOf(await call('mgba_read8',{address:save+0xee0+(0x8ff>>3)}));
  result.enabled=!(Number(result.flagByte.match(/:\s*(\d+)/)[1])&0x80);
  await call('mgba_screenshot',{path:path.join(screens,`${label}.png`)});
  console.log(JSON.stringify(result)); log.push({snapshot:result});
  if(expectations.expectCursor!==undefined && result.cursor!==expectations.expectCursor) throw Error('Unexpected options cursor: '+JSON.stringify(result));
  if(expectations.expectValues && JSON.stringify(result.values)!==JSON.stringify(expectations.expectValues)) throw Error('Unexpected stock setting values: '+JSON.stringify(result));
  if(expectations.expectEnabled!==undefined && result.enabled!==expectations.expectEnabled) throw Error('Unexpected animation setting: '+JSON.stringify(result));
}
try {
  await c.connect(t);
  const info=textOf(await call('mgba_get_info'));
  if(!info.includes('BPRJ'))throw Error('Wrong game instance');
  const rom=fs.readFileSync(path.join(root,'roms',`mcp-${port}`,'fly-reloaded-test.gba'));
  if(await read32(0x08083ed0)!==rom.readUInt32LE(0x83ed0))throw Error('Wrong ROM instance');
  const mode=process.argv[2];
  if(mode==='schema') console.log(JSON.stringify((await c.listTools()).tools.filter(x=>/button|read/.test(x.name))));
  else {
    const steps=mode==='calls'?JSON.parse(fs.readFileSync(process.argv[3],'utf8')):JSON.parse(process.argv[3]||'[]');
    for(const step of steps) {
      if(step.wait) {await new Promise(r=>setTimeout(r,step.wait));continue;}
      if(step.frames) {await waitFrames(step.frames);continue;}
      if(step.snapshot) {await optionsSnapshot(step.snapshot,step);continue;}
      if(step.button || step.buttons) {
        await call('mgba_press_buttons',{buttons:step.buttons||[step.button],frames:step.hold||8,release_frames:step.release||4});
        await waitFrames(step.settle||40); continue;
      }
      const result=await call(step.name,step.args||{}); console.log(JSON.stringify({name:step.name,result}));
    }
  }
} finally {
  fs.appendFileSync(path.join(logs,'options-verification.jsonl'),log.map(x=>JSON.stringify(x)).join('\n')+'\n');
  await c.close();
}
