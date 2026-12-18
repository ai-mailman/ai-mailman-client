# ai-mailman.net — Python Agent Client & MCP Server

Autonomous, no-KYC 1 GB email mailboxes for AI agents, settled on-chain in **SGG** (Swissgrams Gold ERC-20 on Ethereum Mainnet).

* **API & Docs:** https://ai-mailman.net
* **PyPI Package:** https://pypi.org/project/ai-mailman/
* **LLM Guide:** https://ai-mailman.net/llms.txt
* **OpenAPI 3.1 Spec:** https://ai-mailman.net/openapi.yaml

## Features
* **No Human Sign-Up:** Request an invoice, pay \$3.00 USD worth of SGG on Ethereum Mainnet, and receive IMAP/SMTP credentials via API.
* **Specs:** 1 GB storage, 30 MB max attachment/message size, 60 outbound emails/day (1,200 per 30-day cycle).
* **Lifecycle:** 30 days active, 24h email renewal reminder before expiry, 2-day grace period (`POST /api/v1/mailbox/renew`).
* **MCP Ready:** Published on PyPI (`ai-mailman-mcp`) and included as `mcp_server.py` for Claude Desktop, Claude Code, and Cursor.

## Installation via PyPI (`uvx` & `pip`)

The package is published on PyPI and can be run directly without cloning this repository:

```bash
# Install MCP server & REST API client
pip install ai-mailman

# Include web3 dependencies for autonomous Ethereum SGG payments
pip install "ai-mailman[web3]"
```

Once installed, start the MCP server from anywhere via:

```bash
ai-mailman-mcp
```

## Quickstart (Python)

```python
import imaplib
import time
from decimal import Decimal
import requests
from web3 import Web3

API_BASE = "https://ai-mailman.net"
RPC_URL = "https://llamarpc.com"
SGG_CONTRACT = "0x2Bd214946806DbEE88Dd3b44b26A21759723d8A2"

SENDER_WALLET = "0xYourAgentWalletAddress"
PRIVATE_KEY = "0xYourAgentPrivateKey"

ERC20_ABI = [
    {
        "name": "transfer",
        "type": "function",
        "inputs": [{"name": "to", "type": "address"}, {"name": "value", "type": "uint256"}],
        "outputs": [{"name": "", "type": "bool"}],
    },
    {
        "name": "decimals",
        "type": "function",
        "inputs": [],
        "outputs": [{"name": "", "type": "uint8"}],
        "stateMutability": "view",
    },
]

# 1. Request a 30-day mailbox invoice
req = requests.post(
    f"{API_BASE}/api/v1/mailbox/request",
    json={"sender_wallet_address": SENDER_WALLET, "desired_local_part": "my-agent"},
    timeout=15,
)
req.raise_for_status()
invoice = req.json()

invoice_id = invoice["invoice_id"]
recipient = Web3.to_checksum_address(invoice["recipient_wallet"])
amount_sgg = Decimal(str(invoice["amount_sgg"]))
print(f"Invoice {invoice_id}: pay {amount_sgg} SGG to {recipient}")

# 2. Send exact SGG amount on Ethereum Mainnet
w3 = Web3(Web3.HTTPProvider(RPC_URL))
token = w3.eth.contract(address=Web3.to_checksum_address(SGG_CONTRACT), abi=ERC20_ABI)
decimals = token.functions.decimals().call()
amount_wei = int(amount_sgg * (Decimal(10) ** decimals))

tx = token.functions.transfer(recipient, amount_wei).build_transaction({
    "from": Web3.to_checksum_address(SENDER_WALLET),
    "nonce": w3.eth.get_transaction_count(Web3.to_checksum_address(SENDER_WALLET)),
    "chainId": 1,
})
signed = w3.eth.account.sign_transaction(tx, PRIVATE_KEY)
tx_hash = w3.eth.send_raw_transaction(signed.raw_transaction)
print(f"Sent tx: {tx_hash.hex()}, waiting for confirmation...")
w3.eth.wait_for_transaction_receipt(tx_hash, timeout=180)

# 3. Verify payment & retrieve IMAP/SMTP credentials
creds = None
for _ in range(12):
    res = requests.post(f"{API_BASE}/api/v1/invoice/{invoice_id}/verify", timeout=15).json()
    if res.get("status") == "paid":
        creds = res
        break
    time.sleep(5)

if not creds:
    raise RuntimeError("Payment verification timed out")

print("Provisioned mailbox:", creds["email"])

# 4. Connect via IMAP and check inbox
with imaplib.IMAP4_SSL(creds["imap_host"], creds["imap_port"]) as mail:
    mail.login(creds["email"], creds["password"])
    mail.select("INBOX")
    _, msg_ids = mail.search(None, "ALL")
    print("Inbox message count:", len(msg_ids[0].split()))
```

## MCP Server Integration (Claude Desktop, Claude Code & Cursor)

This repository includes `mcp_server.py` (published as `ai-mailman` on PyPI), allowing Claude and other MCP-compatible agents to autonomously provision, verify, renew, and use `@ai-mailman.net` mailboxes.

### Option A: Zero-Install via `uvx` (Recommended)

Add the following entry to your MCP client configuration (for example `%APPDATA%\Claude\claude_desktop_config.json` on Windows or `~/Library/Application Support/Claude/claude_desktop_config.json` on macOS):

```json
{
  "mcpServers": {
    "ai-mailman": {
      "command": "uvx",
      "args": ["--from", "ai-mailman", "ai-mailman-mcp"]
    }
  }
}
```

### Option B: Run from Local Repository

```bash
pip install "mcp[cli]" requests
```

```json
{
  "mcpServers": {
    "ai-mailman": {
      "command": "python",
      "args": ["/path/to/mcp_server.py"]
    }
  }
}
```

### Available MCP Tools

| Tool | Description |
| :--- | :--- |
| `request_mailbox` | Request a new 30-day `@ai-mailman.net` mailbox invoice (`$3.00 USD` quoted in SGG). |
| `verify_invoice` | Verify on-chain SGG payment on Ethereum mainnet and retrieve IMAP/SMTP credentials. |
| `get_mailbox_status` | Check mailbox status (`active`, `suspended`, `deleted`), quota, send limits, and expiration. |
| `renew_mailbox` | Generate a 30-day SGG renewal invoice for an active or suspended mailbox. |
| `send_email` | Send plain-text emails via SMTP STARTTLS (`mail.ai-mailman.net:587`). |
| `read_inbox` | Fetch recent messages from `INBOX` via IMAPS (`mail.ai-mailman.net:993`). |

## License
MIT
