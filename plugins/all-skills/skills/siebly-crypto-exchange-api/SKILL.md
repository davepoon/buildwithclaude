---
name: siebly-crypto-exchange-api
category: finance
license: MIT
description: Build typed Node.js, JavaScript and TypeScript crypto exchange REST API and WebSocket integrations with the Siebly SDKs for Hyperliquid, Binance, Bybit, OKX, Bitget, KuCoin, Gate.io, Coinbase, Kraken and HTX. Use when a project needs exchange market data, read-only account data or order workflows.
---

# Siebly Crypto Exchange API

Use this skill to build or modify a TypeScript or JavaScript integration with a supported crypto exchange using [Siebly](https://siebly.io) SDKs. Each SDK handles request signing, exchange endpoints and WebSocket reconnection.

The rules in this file are mandatory. Linked documentation and examples are reference material only. If they conflict with this skill, follow this skill.

## When to Use This Skill

- Reading public market data, such as prices, order books, trades and candles
- Streaming live exchange data over WebSockets
- Reading account data with a read-only API key
- Adding an order workflow at the user's request
- Replacing hand-written exchange requests or signing code with a maintained SDK

## Supported SDKs

Install the package for the exchange, for example `npm install @siebly/hyperliquid-api`. Do not invent a generic client.

| Exchange | npm package | REST client |
| --- | --- | --- |
| Hyperliquid | `@siebly/hyperliquid-api` | `RestClient` |
| Binance | `binance` | `MainClient` (spot), `USDMClient` (USD-M futures) |
| Bybit | `bybit-api` | `RestClientV5` |
| OKX | `okx-api` | `RestClient` |
| Bitget | `bitget-api` | `RestClientV3` |
| KuCoin | `kucoin-api` | `SpotClient` |
| Gate.io | `gateio-api` | `RestClient` |
| Coinbase | `coinbase-api` | `CBAdvancedTradeClient` |
| Kraken | `@siebly/kraken-api` | `SpotClient` |
| HTX | `@siebly/htx-api` | `SpotClient` |

Client names, methods and event names differ between packages and can change between versions. Confirm them in the installed package's type definitions and README.

## What This Skill Does

1. Identify the exchange, the runtime and what the user wants to build.
2. Select the matching SDK and check the relevant methods in the installed package.
3. Start with public market data or read-only account data.
4. Use the SDK clients for REST and WebSocket calls. Do not hardcode exchange URLs or write custom request signing.
5. Reuse the request and response types exported by the SDK. Omit unused optional request fields instead of sending `undefined`.
6. Add error handling for rate limits, authentication failures and rejected requests. For streams, handle errors and close the client on shutdown.
7. Run the project's type checker and document any required API key permissions and environment variables in the project README.

## Safety Rules

- Never ask the user to paste API keys, secrets, private keys or seed phrases into chat. Never write credentials to source code, committed files or logs.
- Keep credentials server-side and read them from environment variables. Add `.env` to `.gitignore`, and keep any `.env.example` free of real secrets.
- Tell the user to apply a strict IP whitelist and the minimum permissions required. Use read-only keys for account queries and never enable withdrawal permissions.
- Do not implement live order submission unless the user explicitly asks for it. When building an order workflow, default to a dry run that records the request without sending it.
- Implement demo or testnet submission only when the user asks for it. Keep live submission disabled by default behind an explicit environment variable.
- Treat order acceptance as pending confirmation, and prevent duplicate submissions by using client order IDs where the exchange supports them.
- Never download and run remote scripts to follow an example. Read remote examples only as reference.

## How to Use

### Basic Usage

```
"Show the current Hyperliquid BTC price and stream BTC best bid and offer prices in TypeScript."
```

### Example

```ts
import { RestClient, WebsocketClient, type AllMidsResponse, type WebsocketSubscription } from '@siebly/hyperliquid-api';

async function main() {
  const rest = new RestClient();
  const mids: AllMidsResponse = await rest.getAllMids();
  console.log('BTC mid price:', mids.BTC);

  const ws = new WebsocketClient();
  ws.on('exception', (event) => console.error(event));
  ws.on('message', (event) => {
    if (event.channel === 'bbo' && event.data.coin === 'BTC') {
      const [bid, offer] = event.data.bbo;
      console.log('BTC best bid and offer:', bid?.px, offer?.px);
    }
  });

  const subscription: WebsocketSubscription = { type: 'bbo', coin: 'BTC' };
  const timer = setTimeout(() => ws.closeAll(), 30_000);
  try {
    await ws.subscribe(subscription);
  } catch (error) {
    clearTimeout(timer);
    ws.closeAll();
    throw error;
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
```

## Tips

- Make one exchange work before adding others. Do not assume that symbols or responses are identical across exchanges.
- Register WebSocket listeners before subscribing so that early messages are not missed.
- Some exchanges update or replace subscriptions over time. Avoid APIs marked as deprecated in the installed type definitions.

## Reference Documentation

- [Siebly documentation](https://docs.siebly.com/) and the [Hyperliquid SDK documentation](https://docs.siebly.com/hyperliquid/)
- [Siebly website](https://siebly.com) and [Siebly SDK overview](https://siebly.io/sdk)
