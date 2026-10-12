// Execute one native Thumb debug function with r0=argument from a field callback.
// The original callback is restored before invocation; save files are never edited.
import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
import fs from 'node:fs';
import path from 'node:path';
const port=process.env.FLY_MGBA_PORT;
if(!port)throw Error('Set the owned FLY_MGBA_PORT');
const romPath=`C:/Users/liru55/Documents/agents/fly-reloaded/roms/mcp-${port}/fly-reloaded-test.gba`;
const entry=Number(process.argv[2]),argument=Number(process.argv[3]||0);
if(!Number.isInteger(entry)||!(entry&1)||entry<0x08000000||entry>=0x0a000000)throw Error('Require a ROM Thumb function address');
const client=new Client({name:'fly-native-debug-call',version:'1.0.0'});
const transport=new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:port},stderr:'pipe'});
const log=[];
async function call(name,args={}){const r=await client.callTool({name,arguments:args});log.push({name,args,result:r});if(r.isError)throw Error(JSON.stringify(r));return r.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');}
async function read32(address){const t=await call('mgba_read32',{address});const m=t.match(/:\s*(\d+)/);if(!m)throw Error(t);return Number(m[1]);}
async function frame(){return Number((await call('mgba_get_info')).match(/Frame:\s*(\d+)/)[1]);}
try{
 await client.connect(transport);
 if(await read32(0x08083ed0)!==fs.readFileSync(romPath).readUInt32LE(0x83ed0))throw Error('Wrong MCP ROM');
 if(await read32(0x0203fffc)!==0)throw Error('Flight is active');
 const callback=await read32(0x03003134);
 if(callback!==0x08055e75)throw Error(`Not walking overworld: ${callback.toString(16)}`);
 const stub=Buffer.alloc(44);
 [0xb500,0x4806,0x4906,0x6008,0x4807,0x4b06,0xf000,0xf804,0xbc01,0x4700,0x46c0,0x46c0,0x4718,0x46c0].forEach((x,i)=>stub.writeUInt16LE(x,i*2));
 stub.writeUInt32LE(callback,28);stub.writeUInt32LE(0x03003134,32);stub.writeUInt32LE(entry,36);stub.writeUInt32LE(argument>>>0,40);
 const first=await frame();
 await call('mgba_write_range',{address:0x0203ff00,bytes:[...stub]});
 await call('mgba_write32',{address:0x03003134,value:0x0203ff01});
 const deadline=Date.now()+30000;
 while(await frame()<first+20){if(Date.now()>deadline)throw Error('Native call timeout');await new Promise(r=>setTimeout(r,100));}
 if(await read32(0x03003134)!==callback)throw Error('Callback did not recover');
 console.log(JSON.stringify({port,romPath,entry:entry.toString(16),argument,callback:callback.toString(16),completed:true}));
}finally{
 const out=`C:/Users/liru55/Documents/agents/fly-reloaded/logs/mcp-${port}`;
 fs.mkdirSync(out,{recursive:true});fs.writeFileSync(path.join(out,`native-call-${Date.now()}.json`),JSON.stringify(log,null,2));await client.close();
}
