// Talks to the configured mGBA server using the actual MCP stdio protocol.
import { Client } from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/index.js';
import { StdioClientTransport } from 'file:///C:/Users/liru55/.codex/integrations/mgba/node_modules/@modelcontextprotocol/sdk/dist/esm/client/stdio.js';
const client = new Client({name:'fly-reloaded-verification',version:'1.0.0'});
const transport = new StdioClientTransport({command:process.execPath,args:['C:/Users/liru55/.codex/integrations/mgba/node_modules/mcp-mgba/dist/index.js'],env:{...process.env,MGBA_PORT:process.env.FLY_MGBA_PORT || '8765'},stderr:'pipe'});
try {
  await client.connect(transport);
  const [command, argument] = process.argv.slice(2);
  const result = command === 'list' ? await client.listTools() : await client.callTool({name:command,arguments:JSON.parse(argument || '{}')});
  process.stdout.write(JSON.stringify(result)+'\n');
} finally {await client.close();}
