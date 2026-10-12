// Optional JP-only debugger helper. All changes occur in emulated RAM.
// The .sav is produced only by the ordinary in-game REPORT menu.
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';
import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';

const sourceRoot=path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const port=process.env.FLY_MGBA_PORT||'8770';
const agentRoot='C:/Users/liru55/Documents/agents/fly-reloaded';
const romPath=process.env.FLY_ROM_PATH||path.join(agentRoot,'roms',`mcp-${port}`,'fly-reloaded-test.gba');
const saveRoot=path.join(process.env.TMP||process.env.TEMP,`fly-reloaded-mcp-${port}`);
const logRoot=path.join(agentRoot,'logs',`mcp-${port}`);
const screenRoot=path.join(agentRoot,'screenshots',`mcp-${port}`);
fs.mkdirSync(logRoot,{recursive:true}); fs.mkdirSync(screenRoot,{recursive:true});
const client=new Client({name:'fly-debug-save-setup',version:'1.0.0'});
const transport=new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:port},stderr:'pipe'});
const calls=[];
const inspect=process.env.FLY_SETUP_INSPECT==='1';
async function call(name,args={}) {
 const result=await client.callTool({name,arguments:args});
 calls.push({name,args,result});
 if(result.isError)throw Error(JSON.stringify(result));
 return result.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');
}
async function read32(address) {const t=await call('mgba_read32',{address});return Number(t.match(/:\s*(\d+)/)[1]);}
async function waitFrames(frames) {
 const first=Number((await call('mgba_get_info')).match(/Frame:\s*(\d+)/)[1]);
 for (;;) {
  await new Promise(resolve=>setTimeout(resolve,100));
  const now=Number((await call('mgba_get_info')).match(/Frame:\s*(\d+)/)[1]);
  if(now>=first+frames)return;
 }
}
async function press(button,frames=4,release=24) {
 await call('mgba_press_buttons',{buttons:[button],frames,release_frames:release});
 await waitFrames(frames+release+4);
}
try {
 await client.connect(transport);
 await call('mgba_ping');
 const info=await call('mgba_get_info');
 if(!/Code:\s*BPRJ/.test(info))throw Error('Expected JP FireRed BPRJ');
 const expected=fs.readFileSync(romPath).readUInt32LE(0x83ED0);
 if((await read32(0x08083ED0))!==expected)throw Error('MCP port does not match expected test ROM hook');
 if(!inspect&&process.env.FLY_SETUP_LOAD_BASELINE!=='0')await call('mgba_load_state',{path:path.join(process.env.TMP||process.env.TEMP,'fly-reloaded-mcp-8766','pallet-baseline.ss0')});
 const callback=await read32(0x03003134);
 if(callback!==0x08055E75)throw Error(`Expected overworld callback, got 0x${callback.toString(16)}`);
 const initializer=fs.readFileSync(path.join(sourceRoot,'work','debug-init','debug.bin'));
 await call('mgba_write32',{address:0x0203F9C0,value:callback});
 await call('mgba_write32',{address:0x0203F9C4,value:0});
 await call('mgba_write_range',{address:0x0203FA00,bytes:[...initializer]});
 const symbols=JSON.parse(fs.readFileSync(path.join(sourceRoot,'work','debug-init','symbols.json'),'utf8'));
 await call('mgba_write32',{address:0x03003134,value:inspect?symbols.DebugInspect:symbols.DebugInit});
 await waitFrames(8);
 const completion=await read32(0x0203F9C4);
 if(completion!==0x464C5955)throw Error(`Debug initializer did not finish: 0x${completion.toString(16)}`);
 const species=await read32(0x0203F9C8),fly=await read32(0x0203F9CC),level=await read32(0x0203F9D0),hp=await read32(0x0203F9D4),count=await read32(0x0203F9D8),name=await read32(0x0203F9DC);
 if(species!==25||fly!==19||level!==50||hp===0||count!==1||name!==0xFF0203)throw Error('Pikachu / Fly / protagonist validation failed');
 await call('mgba_screenshot',{path:path.join(screenRoot,'debug-ready-overworld.png')});
 const result={rom:romPath,saveRoot,port,species,move1:fly,level,hp,partyCount:count,playerName:'うい',flags:['0x820..0x828','0x890..0x8A3','0x845','0x846'],saveMethod:'normal in-game REPORT; never direct save editing'};
 if(inspect) {
  result.badges=await read32(0x0203F9E0);
  result.destinations=await read32(0x0203F9E4);
  result.seviiMapUnlocks=await read32(0x0203F9E8);
  if(result.badges!==8||result.destinations!==20||result.seviiMapUnlocks!==2)throw Error('Persisted unlocks verification failed');
 }
 fs.writeFileSync(path.join(logRoot,inspect?'debug-save-reloaded.json':'debug-ready.json'),JSON.stringify(result,null,2));
 console.log(JSON.stringify(result));
 // For manual review or a follow-up MCP command, stop on initialized overworld.
 if(!inspect&&process.env.FLY_SETUP_SAVE==='1') {
  await press('Start');
  await call('mgba_screenshot',{path:path.join(screenRoot,'debug-start-menu.png')});
  // With party enabled and Pokedex disabled the menu is Party / Bag / Player /
  // Report / Options / Exit. The baseline remembers cursor 2 (Player).
  await press('Down'); await press('A');
  await waitFrames(30);
  await call('mgba_screenshot',{path:path.join(screenRoot,'debug-report-prompt.png')});
  await press('A'); await press('A'); await waitFrames(240);
  await call('mgba_screenshot',{path:path.join(screenRoot,'debug-report-result.png')});
 }
} finally {
 fs.writeFileSync(path.join(logRoot,inspect?'debug-inspect-mcp-calls.json':'debug-setup-mcp-calls.json'),JSON.stringify(calls,null,2));
 await client.close();
}
