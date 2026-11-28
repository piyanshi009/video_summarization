import json, requests, sys
url = 'http://127.0.0.1:8001/highlights/generate'
payload = {"video_id": "15a7db82d33f4db79a44c9641243d599", "force": False}
try:
    r = requests.post(url, json=payload, timeout=10)
    print('Status:', r.status_code)
    print('Response:', r.text[:500])
except Exception as e:
    print('Error:', e)
