import httpx, os
SMALL_MODEL_ENDPOINT = os.getenv("SMALL_MODEL_ENDPOINT","http://mock_model:9000/classify")

def classify_need_web(text: str):
    try:
        payload = {"text": text}
        r = httpx.post(SMALL_MODEL_ENDPOINT, json=payload, timeout=3.0)
        if r.status_code == 200:
            data = r.json()
            label = data.get("label","STATIC")
            conf = float(data.get("confidence",0.9))
            return label, conf
    except Exception:
        pass
    lowered = text.lower()
    temporal = ["today","yesterday","now","latest","just","recent","currently","who won","who is"]

    if any(t in lowered for t in temporal):
        return "NEED_WEB", 0.7
    return "STATIC", 0.9
