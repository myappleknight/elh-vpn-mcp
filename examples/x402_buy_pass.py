#!/usr/bin/env python3
"""Buy an ELH VPN Cloud agent pass with x402 (USDC, exact scheme, EIP-3009).

Status: x402 is verified on Base Sepolia; check whether the production site has it enabled:
    curl -s https://vpn.easylifehub.net/wp-json/elh-vpn/v1/x402

Usage:
    pip install eth-account
    export X402_PRIVATE_KEY=0x...        # a wallet you control; never commit it
    python3 x402_buy_pass.py [https://vpn.easylifehub.net]

Re-sending the same signed payment returns the same agent key and is never charged twice.
"""
import base64, json, os, secrets, sys, time, urllib.error, urllib.request
from eth_account import Account
from eth_account.messages import encode_typed_data

BASE = (sys.argv[1] if len(sys.argv) > 1 else 'https://vpn.easylifehub.net').rstrip('/') + '/wp-json/elh-vpn/v1'
UA = {'User-Agent': 'elh-x402-example/1.0'}

def call(method, url, headers=None):
    req = urllib.request.Request(url, method=method, headers={**UA, **(headers or {})})
    try:
        r = urllib.request.urlopen(req, timeout=90); return r.status, r.headers, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read().decode()

offer = json.loads(call('GET', BASE + '/x402')[2])
if not offer.get('enabled'):
    sys.exit('x402 is not enabled on this site yet.')
print('Price:', offer['price'])

status, headers, body = call('POST', BASE + '/x402/agent-pass')
assert status == 402, body
required = json.loads(base64.b64decode(headers['PAYMENT-REQUIRED']))
req = required['accepts'][0]

acct = Account.from_key(os.environ['X402_PRIVATE_KEY'])
now = int(time.time())
auth = {'from': acct.address, 'to': req['payTo'], 'value': req['amount'], 'validAfter': str(now - 30),
        'validBefore': str(now + 300), 'nonce': '0x' + secrets.token_hex(32)}
typed = {
    'types': {'EIP712Domain': [{'name': 'name', 'type': 'string'}, {'name': 'version', 'type': 'string'},
                               {'name': 'chainId', 'type': 'uint256'}, {'name': 'verifyingContract', 'type': 'address'}],
              'TransferWithAuthorization': [{'name': 'from', 'type': 'address'}, {'name': 'to', 'type': 'address'},
                                            {'name': 'value', 'type': 'uint256'}, {'name': 'validAfter', 'type': 'uint256'},
                                            {'name': 'validBefore', 'type': 'uint256'}, {'name': 'nonce', 'type': 'bytes32'}]},
    'primaryType': 'TransferWithAuthorization',
    'domain': {'name': req['extra']['name'], 'version': req['extra']['version'],
               'chainId': int(req['network'].split(':')[1]), 'verifyingContract': req['asset']},
    'message': {'from': auth['from'], 'to': auth['to'], 'value': int(auth['value']), 'validAfter': int(auth['validAfter']),
                'validBefore': int(auth['validBefore']), 'nonce': bytes.fromhex(auth['nonce'][2:])},
}
sig = acct.sign_message(encode_typed_data(full_message=typed)).signature.hex()
payload = {'x402Version': 2, 'resource': required['resource'], 'accepted': req,
           'payload': {'signature': sig if sig.startswith('0x') else '0x' + sig, 'authorization': auth}}

status, headers, body = call('POST', BASE + '/x402/agent-pass', {'PAYMENT-SIGNATURE': base64.b64encode(json.dumps(payload).encode()).decode()})
result = json.loads(body)
if status != 200:
    sys.exit(f'{status}: {result}')
print('Transaction:', result['payment']['transaction'])
print('Agent key (store it now):', result['agent_key'])
print('Next:', result['next']['start_session'])
