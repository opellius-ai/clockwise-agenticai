# Python MCP Client that checks the MCP Server before connecting it to an AI host
# REF DOC : FastMCP_for_Starters_Python

## IMPORTS ##
import asyncio
import os
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from fastmcp import Client
from fastmcp.client.transports.stdio import PythonStdioTransport
from app.models.address import ShippingAddress
SERVER_PATH = PROJECT_ROOT / "app" / "mcp" / "server" / "mcp_server.py"

def build_clean_subprocess_env() -> dict[str, str]:
    env = os.environ.copy()
    env.pop("PYTHONPATH", None)
    env["PYTHONNOUSERSITE"] = "1"
    return env

async def main():
    transport = PythonStdioTransport(
        script_path=SERVER_PATH,
        cwd=str(PROJECT_ROOT),
        env=build_clean_subprocess_env(),
        python_cmd=sys.executable,
    )

    async with Client(transport) as clockwise_client:
        await clockwise_client.ping()

        tools = await clockwise_client.list_tools()
        print("Tools: ",[tool.name for tool in tools])

        result_product_details = await clockwise_client.call_tool("get_product_details",{"product_id": 1})
        print("get_product_details result: ",result_product_details)

        result_search = await clockwise_client.call_tool("search_product_by_brand_model", {"brand": "Château Solane", "model": "Riviera"})
        print("search_product_by_brand_model result:", result_search)

        result_price_range = await clockwise_client.call_tool("search_product_by_price_range", {"min_price": 20000, "max_price": 50000})
        print("search_product_by_price_range result:", result_price_range)

        result_order_status = await clockwise_client.call_tool("check_order_status",{"email":"camille.moreau1@example-clockwise.eu","order_number":"CW-EU-2025-000121"})
        print("check_order_status results: ",result_order_status)

        shipping_address = ShippingAddress(
            fullName="Camille Moreau",
            addressLine1="15 Rue de Rivoli",
            addressLine2="Appartement 4B",
            city="Paris",
            country="France",
            postalCode="75001",
            phone="+33 6 12 34 56 78",
        )
        items = [{"productId":"1","quantity":1},{"productId":"2","quantity":1}]
        result_place_order = await clockwise_client.call_tool("place_order", {"email": "camille.moreau1@example-clockwise.eu", "shipping_address":shipping_address,"items":items, "notes":"Test"})
        print("result_place_order results: ",result_place_order)

if __name__ == "__main__":
    asyncio.run(main())
