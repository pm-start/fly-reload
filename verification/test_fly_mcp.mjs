// Runtime-only flight bootstrap, using actual mGBA MCP calls; never edits saves.
import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
import fs from 'node:fs';
import path from 'node:path';
const port=process.env.FLY_MGBA_PORT||'8767';
const root=path.join(process.env.TMP||process.env.TEMP,`fly-reloaded-mcp-${port}`);
const agentRoot='C:/Users/liru55/Documents/agents/fly-reloaded';
const romRoot=path.join(agentRoot,'roms',`mcp-${port}`);
const screenRoot=path.join(agentRoot,'screenshots',`mcp-${port}`);
const logRoot=path.join(agentRoot,'logs',`mcp-${port}`);
fs.mkdirSync(screenRoot,{recursive:true});fs.mkdirSync(logRoot,{recursive:true});
const client=new Client({name:'fly-route-runtime-test',version:'1.0.0'});
const transport=new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:port},stderr:'pipe'});
const log=[];
async function call(name,args={}){const result=await client.callTool({name,arguments:args});log.push({name,args,result});if(result.isError)throw Error(JSON.stringify(result));return result;}
async function read32(address){const r=await call('mgba_read32',{address});const t=r.content.filter(x=>x.type==='text').map(x=>x.text).join('');const m=t.match(/:\s*(\d+)/);if(!m)throw Error(t);return Number(m[1]);}
try{
 await client.connect(transport);
 await call('mgba_get_info');
 const rom=fs.readFileSync(path.join(romRoot,'fly-reloaded-test.gba'));
 const entry=rom.readUInt32LE(0x83ed0);
 if(await read32(0x08083ed0)!==entry)throw Error('MCP instance does not match test ROM');
 if(process.env.FLY_BASE_STATE !== 'none') await call('mgba_load_state',{path:process.env.FLY_BASE_STATE || path.join(process.env.TMP||process.env.TEMP,'fly-reloaded-mcp-8766','pallet-baseline.ss0')});
 const main=0x03003134, cb=await read32(main), save=await read32(0x03005048);
 const loc=await read32(save+4);
 const expectedSource=process.env.FLY_SOURCE?JSON.parse(process.env.FLY_SOURCE):[3,0];
 if((loc&0xffff)!==(expectedSource[0]|(expectedSource[1]<<8)))throw Error(`Unexpected source map: ${loc.toString(16)}`);
 if(process.env.FLY_GENDER){const save2=await read32(0x0300504c);await call('mgba_write8',{address:save2+8,value:Number(process.env.FLY_GENDER)});}
 const destination=process.env.FLY_DEST?JSON.parse(process.env.FLY_DEST):[3,1,255,0,20,0,26,0];
 await call('mgba_write_range',{address:0x02031cf0,bytes:destination});
 await call('mgba_write32',{address:0x0203862c,value:0});
 await call('mgba_write32',{address:0x0203fffc,value:0});
 const stub=Buffer.alloc(36);
 [0xb500,0x4805,0x4905,0x6008,0x4b05,0xf000,0xf803,0xbc01,0x4700,0x46c0,0x4718,0x46c0].forEach((x,i)=>stub.writeUInt16LE(x,i*2));
 stub.writeUInt32LE(cb,24);stub.writeUInt32LE(main,28);stub.writeUInt32LE(entry,32);
 await call('mgba_write_range',{address:0x0203ff00,bytes:[...stub]});
 await call('mgba_write32',{address:main,value:0x0203ff01});
 // runFrame invoked recursively from the Lua frame callback deadlocks this
 // emulator build; poll MCP's real frame counter while it runs normally.
 async function currentFrame(){const r=await call('mgba_get_info');const text=r.content.filter(x=>x.type==='text').map(x=>x.text).join('');return Number(text.match(/Frame:\s*(\d+)/)[1]);}
 const firstFrame=await currentFrame();
 const captures=process.env.FLY_CAPTURES?JSON.parse(process.env.FLY_CAPTURES):[4,24,48,80,120,180,260,380,560];
 let previous=0;
 for(const frame of captures){while(await currentFrame()<firstFrame+frame)await new Promise(r=>setTimeout(r,100));previous=frame;await call('mgba_screenshot',{path:path.join(screenRoot,`fly-${frame}.png`)});const pointer=await read32(0x0203fffc);const currentSave=await read32(0x03005048);const current=await read32(currentSave+4);console.log(JSON.stringify({frame,pointer: pointer.toString(16),map:(current&255)+'/'+((current>>>8)&255),callback:(await read32(main)).toString(16)}));}
 const settleFrames=Number(process.env.FLY_SETTLE || 1000);
 while(await currentFrame()<firstFrame+settleFrames)await new Promise(r=>setTimeout(r,100));
 const beforeWalkFrame=await currentFrame();
 const beforeWalk=await read32((await read32(0x03005048)));
 await call('mgba_press_buttons',{buttons:['Right'],frames:16,release_frames:4});
 while(await currentFrame()<beforeWalkFrame+45)await new Promise(r=>setTimeout(r,100));
 await call('mgba_screenshot',{path:path.join(screenRoot,'after-walk.png')});
 console.log(JSON.stringify({beforeWalk,afterWalk:await read32((await read32(0x03005048)))}));
}finally{fs.writeFileSync(path.join(logRoot,'runtime-test-log.json'),JSON.stringify(log,null,2));await client.close();}
