import uuid
import traceback
import os

from fastapi import FastAPI, UploadFile, File, Form
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from database import SessionLocal, ChatSession, ChatMessage, init_db
from rag.loader import load_pdf
from rag.vector_store import add_document

from llm import HCLChatModel
from tools import calculator, document_search, web_search  
from agent_graph import build_graph

from langchain_core.messages import HumanMessage, AIMessage, SystemMessage


# =========================
# APP SETUP
# =========================

app = FastAPI()
init_db()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================
# LLM CONFIG
# =========================

API_KEY  = "b652b5bd-7098-4fb8-b2bd-5ff6b9f536c2"
BASE_URL = (
    "https://aicafe.hcl.com/AICafeService/api/v1/subscription/openai/"
    "deployments/gpt-4.1/chat/completions?api-version=2024-12-01-preview"
)

llm = HCLChatModel(
    api_key=API_KEY,
    base_url=BASE_URL,
    temperature=0.0,
    max_tokens=2000,          
)


llm_fast = HCLChatModel(
    api_key=API_KEY,
    base_url=BASE_URL,
    temperature=0.3,
    max_tokens=20,            
)


# =========================
# TOOLS
# =========================

tools = {
    "calculator": calculator,
    "document":   document_search,
    "search":     web_search,       
}

graph = build_graph(llm, tools)


# =========================
# REQUEST MODELS
# =========================

class ChatRequest(BaseModel):
    message: str
    thread_id: str


# =========================
# CREATE SESSION
# =========================

@app.post("/create-session")
def create_session():
    db = SessionLocal()
    session_id = str(uuid.uuid4())
    session = ChatSession(id=session_id, title="New Chat")
    db.add(session)
    db.commit()
    db.close()
    return {"session_id": session_id}


# =========================
# GET SESSIONS
# =========================

@app.get("/sessions")
def get_sessions():
    db = SessionLocal()
    sessions = (
        db.query(ChatSession)
        .order_by(ChatSession.created_at.desc())   # newest first
        .all()
    )
    db.close()
    return [{"session_id": s.id, "title": s.title} for s in sessions]


# =========================
# AUTO-NAME SESSION  
# =========================

@app.post("/auto-name/{session_id}")
def auto_name_session(session_id: str, message: str = Form(...)):
    db = SessionLocal()

    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()

    if not session:
        db.close()
        return {"status": "Session not found"}

    # Only auto-name sessions that are still "New Chat"
    if session.title != "New Chat":
        db.close()
        return {"status": "Already named", "title": session.title}

    try:
        prompt = (
            f"Generate a short chat title (4-6 words max, no punctuation, no quotes) "
            f"that captures the topic of this message:\n\n{message}"
        )

        result = llm_fast.invoke([HumanMessage(content=prompt)])
        title  = result.content.strip().strip('"').strip("'")

        # Fallback: truncate the message if LLM gives something too long
        if len(title) > 50 or not title:
            title = message[:28].strip() + "..."

        session.title = title
        db.commit()

    except Exception as e:
        print("AUTO-NAME ERROR:", e)
        # Graceful fallback — truncate message
        title = message[:28].strip() + "..."
        session.title = title
        db.commit()

    db.close()
    return {"status": "Named", "title": title}


# =========================
# RENAME SESSION (manual)
# =========================

@app.put("/sessions/{session_id}")
def rename_session(session_id: str, title: str = Form(...)):
    db = SessionLocal()
    session = db.query(ChatSession).filter(ChatSession.id == session_id).first()

    if not session:
        db.close()
        return {"status": "Session not found"}

    session.title = title
    db.commit()
    db.close()
    return {"status": "Renamed successfully"}


# =========================
# DELETE SESSION
# =========================

@app.delete("/sessions/{session_id}")
def delete_session(session_id: str):
    db = SessionLocal()
    db.query(ChatMessage).filter(ChatMessage.session_id == session_id).delete()
    db.query(ChatSession).filter(ChatSession.id == session_id).delete()
    db.commit()
    db.close()
    return {"status": "Deleted successfully"}


# =========================
# DOCUMENT UPLOAD
# =========================

@app.post("/upload")
async def upload(session_id: str = Form(...), file: UploadFile = File(...)):
    content  = await file.read()
    filename = f"temp_{uuid.uuid4()}.pdf"

    with open(filename, "wb") as f:
        f.write(content)

    text = load_pdf(filename)
    os.remove(filename)

    if not text.strip():
        return {"status": "No text found in document."}

    add_document(session_id, text)

    db = SessionLocal()
    db.add(ChatMessage(session_id=session_id, role="user", content=f"FILE::{file.filename}"))
    db.commit()
    db.close()

    return {"status": "Document indexed successfully."}


# =========================
# CHAT 
# =========================

@app.post("/chat")
def chat(data: ChatRequest):

    def generate():
        db = SessionLocal()

        try:
            session_id   = data.thread_id
            user_message = data.message.strip()

            # Save user message
            db.add(ChatMessage(session_id=session_id, role="user", content=user_message))
            db.commit()

            # Load history + context for agent
            history = (
                db.query(ChatMessage)
                .filter(ChatMessage.session_id == session_id)
                .order_by(ChatMessage.id)
                .all()
            )

            messages = []
            for m in history:
                if m.content.startswith("FILE::"):
                    continue
                if not m.content or not m.content.strip():
                    continue

                if m.role == "user":
                    messages.append(HumanMessage(content=m.content))
                elif m.role == "assistant":                    
                    messages.append(AIMessage(content=m.content))

            # Run agent
            result = graph.invoke({
                "messages": messages,
                "session_id": session_id
            })

            if not result or "messages" not in result:
                reply = "No response generated."
            else:
                reply = result["messages"][-1].content or "Empty response."

            # Stream character by character
            for char in reply:
                yield char

            # Save assistant reply
            if reply and reply.strip():
                db.add(ChatMessage(session_id=session_id, role="assistant", content=reply))
                db.commit()

        except Exception as e:
            traceback.print_exc()
            yield f" Error: {str(e)}"

        finally:
            db.close()

    return StreamingResponse(generate(), media_type="text/plain")


# =========================
# HISTORY 
# =========================

@app.get("/history/{session_id}")
def get_history(session_id: str):
    db = SessionLocal()

    messages = (
        db.query(ChatMessage)
        .filter(ChatMessage.session_id == session_id)
        .order_by(ChatMessage.id)
        .all()
    )

    db.close()

    formatted = []

    for m in messages:

        if m.content.startswith("FILE::"):
            filename = m.content.replace("FILE::", "")
            formatted.append({
                "sender":   "user",
                "fileName": filename,
                "fileType": filename.split(".")[-1]
            })

        else:
            # For regular messages, determine sender based on role
            sender = "bot" if m.role == "assistant" else "user"
            formatted.append({
                "sender": sender,
                "text":   m.content
            })

    return {"messages": formatted}