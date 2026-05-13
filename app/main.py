from fastapi import FastAPI, HTTPException
from app.agent import run_agent
app = FastAPI()
@app.get("/ask")
async def ask(query: str):
    if not query.strip():
        raise HTTPException(status_code=400, detail="Query is required.")
    result = await run_agent(query)
    return result
