import {Client} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import {StdioClientTransport} from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
const client=new Client({name:'fly-bootstrap',version:'1'});
const transport=new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:process.env.FLY_MGBA_PORT||'8766'},stderr:'pipe'});
try {
 await client.connect(transport);
 const actions=JSON.parse(process.argv[2]||'[]');
 for(const action of actions){
  if(action.wait){await new Promise(resolve=>setTimeout(resolve,action.wait));continue;}
  console.log(JSON.stringify(await client.callTool({name:action.tool||'mgba_press_buttons',arguments:action.args||{buttons:[action.button||'A'],frames:4,release_frames:action.release||90}})));
 }
}finally{await client.close();}
