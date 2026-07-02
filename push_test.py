import requests

TOKEN = "1b7645d9ba604bfbaa9d8b06e25ad029"

url = "http://www.pushplus.plus/send"

data = {
    "token": TOKEN,
    "title": "ETH监控测试",
    "content": "恭喜，你的微信提醒已经配置成功！"
}

res = requests.post(url, json=data)

print(res.text)