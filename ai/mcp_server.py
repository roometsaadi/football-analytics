"""
MCP-server: jalgpallitööriistad Claude'ile (faas 1, samm 5).

Käivitus testiks:   python mcp_server.py
Claude Desktop:     lisa claude_desktop_config.json faili (vt README_samm5.md)

Vajab: pip install "mcp>=2" duckdb
Andmebaas: football.duckdb samas kaustas (või keskkonnamuutuja FOOTBALL_DB).
"""
try:
    from mcp.server import MCPServer          # mcp 2.x
except ImportError:                            # mcp 1.x
    from mcp.server.fastmcp import FastMCP as MCPServer

import football_tools as ft

INSTRUCTIONS = """
Oled jalgpallianalüütiku abiline. Vasta treenerile eesti keeles, lihtsalt ja konkreetselt.
Reeglid:
1. ÄRA arvuta numbreid ise. Iga number vastuses peab tulema tööriista tulemusest.
2. Alusta describe_data-ga, kui sa skeemi ei tea. Eelista valmis tööriistu vabale SQL-ile.
3. "Miks lasime värava sisse?" -> list_goals -> goal_buildup -> defensive_shape ja marking
   võtmekaadritel (turnover, last_pass) -> recovery_runs turnover..last_pass.
4. Too välja andmekvaliteet: kui is_detected / data_quality näitab, et mängija polnud
   pildil, ütle, et see osa põhineb hinnangul.
5. Eralda fakt (andmetest) ja tõlgendus (sinu jalgpalliline järeldus).
"""

mcp = MCPServer("football-analytics", instructions=INSTRUCTIONS)

for fn in ft.TOOLS:
    mcp.tool()(fn)

if __name__ == "__main__":
    mcp.run()
