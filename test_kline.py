import requests

url = "https://www.okx.com/api/v5/market/candles?instId=ETH-USDT&bar=5m&limit=10"

data = requests.get(url).json()

for k in data["data"]:
    print(k)