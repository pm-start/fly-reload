// Frame-aware MCP input helper. Never calls runFrame from inside the Lua bridge.
import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
const client=new Client({name:'fly-debug-control',version:'1.0.0'});
const transport=new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:process.env.FLY_MGBA_PORT||'8770'},stderr:'pipe'});
async function call(name,args={}) {const result=await client.callTool({name,arguments:args});if(result.isError)throw Error(JSON.stringify(result));return result.content.filter(x=>x.type==='text').map(x=>x.text).join('\n');}
async function frame() {return Number((await call('mgba_get_info')).match(/Frame:\s*(\d+)/)[1]);}
async function waitFrames(n) {const first=await frame();let end=Date.now()+60000;while(await frame()<first+n){if(Date.now()>end)throw Error('Frame wait timed out');await new Promise(r=>setTimeout(r,150));}}
try {
 await client.connect(transport);
 for(const action of JSON.parse(process.argv[2]||'[]')) {
  if(action.buttons){console.log(await call('mgba_press_buttons',{buttons:action.buttons,frames:action.frames||4,release_frames:action.release_frames||24}));await waitFrames((action.frames||4)+(action.release_frames||24)+4);}
  if(action.wait_frames)await waitFrames(action.wait_frames);
  if(action.tool)console.log(await call(action.tool,action.args||{}));
 }
}finally{await client.close();}
