# Optional blockchain verification

The backend exposes two explicit operations. Saving an alert to SQL does not submit a transaction.

| Method and path | Access | Action |
| --- | --- | --- |
| POST /api/blockchain/log/{alert_id} | Operator or admin | Read the stored alert and submit its digest to the contract |
| GET /api/blockchain/verify/{alert_id} | Signed-in user | Recompute the digest and query the contract |

Use [API authentication](backend-auth.md). Leave `BLOCKCHAIN_ENABLED=false` for the standard demo. For a configured test network, the backend needs Web3, `WEB3_RPC_URL`, `SMART_CONTRACT_ADDRESS` and a server-only `SIGNER_PRIVATE_KEY`. Check the deployed ABI against [the client](../backend/app/blockchain/web3_client.py) before submitting a transaction, which can incur fees.

## Digest and contract interface

The [route](../backend/app/api/routes/blockchain.py) passes seven fields to [hash_alert](../backend/app/blockchain/hasher.py): `alert_id`, `title`, `severity`, `attack_type`, `source_ip`, `target_ip` and `confidence_score`. The helper converts confidence to a float, serializes sorted keys with compact Python JSON separators, encodes UTF-8 and returns the SHA-256 digest as 0x-prefixed hex.

The client sends the digest as the single bytes32 argument to `logAlert(bytes32)`. It expects `verifyAlert(bytes32)` to return a presence flag, timestamp and sender. A contract requiring additional severity or timestamp arguments is incompatible with this client.

## Interpreting verification

Read `on_chain_verified` in the successful response alongside `alert_hash`, `timestamp` and `sender`. A match confirms that the contract recognizes the current digest. It says nothing about excluded fields such as workflow status or the accuracy of the original classification. A missing SQL alert returns 404. A disabled or failed contract query can return 500, which leaves verification unresolved.
