from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn

app = FastAPI()

class ClassifyReq(BaseModel):
    text: str

@app.post("/classify")
def classify(req: ClassifyReq):
    t = req.text.lower()
    if any(w in t for w in ["today","yesterday","now","recent","latest","breaking","who won","where is"]):
        return {"label":"NEED_WEB","confidence":0.9}
    return {"label":"STATIC","confidence":0.95}

class InferReq(BaseModel):
    prompt: str
    max_tokens: int = 256

@app.post("/infer")
def infer(req: InferReq):
    return {"text": "MOCK ANSWER: This is a sample generated response."}

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=9000)
