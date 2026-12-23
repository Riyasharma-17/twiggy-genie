# Twiggy Genie

MCP endpoint: `https://twiggy-genie-m7zc.onrender.com/mcp` (Streamable HTTP, bearer token per user)

## Get a test token
    curl -X POST https://twiggy-genie-m7zc.onrender.com/api/eval/token -H "Content-Type: application/json" \
      -d '{"diet":"veg","allergens":["peanut"],"city":"Pune","budget":500}'

## Try it
Run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter the URL above
and add the header `Authorization: Bearer <token>`.

## Assumptions
- Travel time is 4 minutes per km in a straight line.
- Orders use a sped-up clock: delivered after 10 minutes.
- `add_to_cart` adds to the quantity; a negative number removes.
- A test user's location is the average position of that city's restaurants.
